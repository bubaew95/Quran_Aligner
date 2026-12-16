"""Map model labels back to graphemes in the original, unmodified verse."""

from dataclasses import dataclass
import unicodedata
from urllib.parse import urlsplit

import regex


def integer(value):
    return type(value) is int


def http_url(value):
    if not isinstance(value, str) or any(c.isspace() for c in value):
        return False
    parts = urlsplit(value)
    try:
        _ = parts.port
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def check_header(surah):
    if not isinstance(surah, dict) or not integer(surah.get("id")) or not 1 <= surah["id"] <= 114:
        raise ValueError("id должен быть целым числом от 1 до 114")
    for field in ("name", "nameArabic", "reciter"):
        if not isinstance(surah.get(field), str) or not surah[field].strip():
            raise ValueError(f"Требуется непустое поле {field}")
    verses = surah.get("verses")
    if not isinstance(verses, list) or not verses or not integer(surah.get("verseCount")) or surah["verseCount"] != len(verses):
        raise ValueError("verseCount должен совпадать с числом аятов в verses")
    rec = surah.get("recording")
    if not isinstance(rec, dict) or rec.get("kind") != "audio" or not http_url(rec.get("url")) or not integer(rec.get("offsetMs")):
        raise ValueError("Проверьте recording.kind, recording.url и recording.offsetMs")
    dataset = surah.get("dataset")
    if not isinstance(dataset, dict):
        raise ValueError("Отсутствует dataset")
    for field in ("slug", "script", "scriptSha256", "license"):
        if not isinstance(dataset.get(field), str) or not dataset[field].strip():
            raise ValueError(f"Требуется dataset.{field}")
    if not integer(dataset.get("schemaVersion")) or dataset["schemaVersion"] < 1 or not http_url(dataset.get("sourceUrl")):
        raise ValueError("Проверьте dataset.schemaVersion и dataset.sourceUrl")
    for number, verse in enumerate(verses, 1):
        key = f"{surah['id']}:{number}"
        if not isinstance(verse, dict) or verse.get("key") != key or not integer(verse.get("number")) or verse["number"] != number:
            raise ValueError(f"Ожидался аят {key} с number={number}")
        if not isinstance(verse.get("text"), str) or not verse["text"].strip():
            raise ValueError(f"{key}: требуется исходный text")


@dataclass(frozen=True)
class Glyph:
    start: int
    end: int
    labels: str
    attach: str | None = None


@dataclass(frozen=True)
class Word:
    index: int
    paint: tuple[int, int]
    glyphs: tuple[Glyph, ...]


# These signs are separate scalars in the display script. Vowel and pause
# marks on a base letter stay inside its paint range.
BASE_FOR_MODEL = {"ٱ": "ا", "ۥ": "", "ۦ": "", "ـ": ""}
# Collapse spelling variants on both sides of the CTC alignment.
EQUIVALENT = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
                            "ؤ": "ء", "ئ": "ء", "ى": "ي", "ة": "ه"})
SUN_LETTERS = frozenset("تثدذرزسشصضطظلن")
OPENINGS = {
    **dict.fromkeys((2, 3, 29, 30, 31, 32), "الم"), 7: "المص",
    **dict.fromkeys((10, 11, 12, 14, 15), "الر"), 13: "المر",
    19: "كهيعص", 20: "طه", 26: "طسم", 27: "طس", 28: "طسم", 36: "يس", 38: "ص",
    **dict.fromkeys(range(40, 47), "حم"), 50: "ق", 68: "ن",
}
LETTER_NAMES = dict(zip("المصركهيعطسحقن", (
    "ألف", "لام", "ميم", "صاد", "را", "كاف", "ها", "يا", "عين", "طا", "سين", "حا", "قاف", "نون",
), strict=True))


def model_letters(cluster):
    letters = []
    for char in unicodedata.normalize("NFKC", cluster):
        if char in BASE_FOR_MODEL:
            letters.append(BASE_FOR_MODEL[char])
        elif "\u0621" <= char <= "\u064a" and char.isalpha():
            letters.append(char)
        elif char in ("\u0654", "\u0655") and not any(letters):
            # A hamza can sit on a tatweel or occur without a carrier.
            letters.append("ء")
        elif char.isalpha():
            raise ValueError(f"Неизвестная буква {char!r} (U+{ord(char):04X})")
    return "".join(letters)


def word_glyphs(text, start, end, opening):
    matches = list(regex.finditer(r"\X", text, pos=start, endpos=end))
    bases = [model_letters(m[0]) for m in matches]
    spell_out = opening is not None and "".join(bases) == opening
    result = []
    for i, (m, base) in enumerate(zip(matches, bases)):
        cluster = m[0]
        labels, attach = base, None
        if spell_out and base:
            labels = "".join(LETTER_NAMES[c] for c in base)
        elif "\u06df" in cluster or (base == "ا" and "ْ" in cluster and i > 0 and bases[i - 1] == "و"):
            attach = "previous"
        elif "ٱ" in cluster and i > 0:
            attach = "next"
        elif (base == "ل" and i > 0 and bases[i - 1] == "ا" and i + 1 < len(bases)
              and bases[i + 1] in SUN_LETTERS and "ّ" in matches[i + 1][0]):
            attach = "next"  # The recognizer can spell an assimilated lām.
        elif not base:
            attach = "previous"
        elif "ٰ" in cluster and base[-1] not in "اأإآى":
            # A superscript alif is often a full alif in ASR orthography.
            labels += "ا"
        result.append(Glyph(m.start(), m.end(), labels.translate(EQUIVALENT), attach))
    if not any(g.labels and g.attach is None for g in result):
        raise ValueError(f"У слова {text[start:end]!r} нет букв для выравнивания")
    return tuple(result)


def valid_paint(paint, boundaries):
    return (isinstance(paint, (list, tuple)) and len(paint) == 2
            and all(integer(i) and i in boundaries for i in paint) and paint[0] < paint[1])


def verse_words(verse, chapter):
    text = verse["text"]
    boundaries = {0, *(m.end() for m in regex.finditer(r"\X", text))}
    ranges = {}
    rows = verse.get("words")
    if rows is None:
        for m in regex.finditer(r"\S+", text):
            if model_letters(m[0]):
                ranges[len(ranges) + 1] = m.span()
    else:
        if not isinstance(rows, list):
            raise ValueError("words должен быть массивом")
        for row in rows:
            if not isinstance(row, dict) or not integer(row.get("index")) or row["index"] < 1:
                raise ValueError("Недопустимый words[].index")
            index, paint = row["index"], row.get("paint")
            if not valid_paint(paint, boundaries) or ranges.setdefault(index, tuple(paint)) != tuple(paint):
                raise ValueError(f"Недопустимый или неоднозначный paint у слова {index}")
    if not ranges or sorted(ranges) != list(range(1, len(ranges) + 1)):
        raise ValueError("Ожидалась нумерация слов с единицы без пропусков")
    words = {}
    cursor = 0
    opening = OPENINGS.get(chapter) if verse["number"] == 1 else None
    if chapter == 42 and verse["number"] == 2:
        opening = "عسق"
    for i, (start, end) in sorted(ranges.items()):
        if start < cursor or model_letters(text[cursor:start]):
            raise ValueError(f"Перед словом {i} есть перекрытие или пропущены буквы")
        words[i] = Word(i, (start, end), word_glyphs(text, start, end, opening if i == 1 else None))
        cursor = end
    if model_letters(text[cursor:]):
        raise ValueError("Последние слова аята отсутствуют в words")
    # A template may contain repetitions by a different reciter. Only an
    # explicit sequence for the new recording introduces repetitions.
    order = verse.get("occurrences", list(words))
    if not isinstance(order, list) or not all(integer(i) for i in order) or set(order) != set(words):
        raise ValueError("occurrences должен перечислять индексы всех произнесённых слов")
    return [words[i] for i in order]


def prepare(surah):
    check_header(surah)
    result = []
    for verse in surah["verses"]:
        try:
            result.append(verse_words(verse, surah["id"]))
        except ValueError as exc:
            raise ValueError(f"{verse['key']}: {exc}") from exc
    return result
