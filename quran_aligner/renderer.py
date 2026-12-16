"""Construct Renderer intervals from aligned labels and validate the export."""

from dataclasses import dataclass

import numpy as np
import regex

from .acoustic import RATE
from .script import Word, check_header, integer, valid_paint


@dataclass
class PositionedWord:
    word: Word
    owners: list[int]
    # For each sound-owning grapheme, its half-open slice of CTC targets.
    slices: dict[int, tuple[int, int]]


def encode(surah, verses, vocab, delimiter):
    tokens, positions = [], []
    for verse, words in zip(surah["verses"], verses, strict=True):
        row = []
        for word in words:
            if tokens:
                tokens.append(vocab[delimiter])
            sounding = [i for i, g in enumerate(word.glyphs) if g.attach is None]
            owners, slices = [], {}
            for i, glyph in enumerate(word.glyphs):
                owner = i
                if glyph.attach == "next":
                    owner = next((j for j in sounding if j > i), sounding[-1])
                elif glyph.attach == "previous":
                    owner = next((j for j in reversed(sounding) if j < i), sounding[0])
                owners.append(owner)
                first = len(tokens)
                for label in glyph.labels:
                    if label not in vocab:
                        raise ValueError(f"{verse['key']}, слово {word.index}: в словаре модели нет {label!r}")
                    tokens.append(vocab[label])
                if glyph.labels:
                    start = slices[owner][0] if owner in slices else first
                    slices[owner] = (start, len(tokens))
            row.append(PositionedWord(word, owners, slices))
        positions.append(row)
    return tokens, positions


def pause_runs(quiet, a, b, minimum):
    if b - a < minimum:
        return []
    changes = np.diff(quiet[a:b].astype(np.int8), prepend=0, append=0)
    return [(a + int(i), a + int(j)) for i, j in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1))
            if j - i >= minimum]


def sound_intervals(positions, hits, quiet, grid):
    """Keep vowel/blank frames highlighted, releasing the paint across pauses."""
    slices = [span for row in positions for item in row for span in item.slices.values()]
    intervals = [[hits[a].first, hits[b - 1].stop] for a, b in slices]
    minimum = max(1, round(0.14 * RATE / grid.stride))
    # Only extend edge tokens to nearby acoustic onsets/offsets. Unrelated
    # speech before/after the known text can otherwise join the first/last word.
    edge = max(1, round(1.5 * RATE / grid.stride))
    start, end = intervals[0][0], intervals[-1][1]
    leading = pause_runs(quiet, max(0, start - edge), start, minimum)
    trailing = pause_runs(quiet, end, min(len(quiet), end + edge), minimum)
    if leading:
        intervals[0][0] = leading[-1][1]
    if trailing:
        intervals[-1][1] = trailing[0][0]
    for i in range(len(slices) - 1):
        left, right = intervals[i], intervals[i + 1]
        pauses = pause_runs(quiet, left[1], right[0], minimum)
        if pauses:
            left[1], right[0] = pauses[0][0], pauses[-1][1]
        else:
            # Between words the model emits a delimiter. Within a word the
            # next label onset takes over the highlight.
            next_token = slices[i][1]
            cut = hits[next_token].first if next_token < slices[i + 1][0] else right[0]
            left[1] = right[0] = cut
    return dict(zip(slices, intervals, strict=True))


def render(surah, positions, hits, quiet, grid, start_sample):
    spans = sound_intervals(positions, hits, quiet, grid)

    def millis(frame):
        return round((start_sample + grid.sample_at(frame)) * 1000 / RATE)

    result = {k: surah[k] for k in ("id", "name", "nameArabic", "verseCount", "reciter", "recording", "dataset")}
    result["verses"] = []
    review = []
    total_tokens = supported = 0
    for source, items in zip(surah["verses"], positions, strict=True):
        words, letters = [], []
        text = source["text"]
        for occurrence, item in enumerate(items):
            word = item.word
            first, last = next(iter(item.slices.values())), next(reversed(item.slices.values()))
            start, end = millis(spans[first][0]), millis(spans[last][1])
            words.append({"index": word.index, "startMs": start, "endMs": end, "paint": list(word.paint)})
            for i, (glyph, owner) in enumerate(zip(word.glyphs, item.owners, strict=True)):
                a, b = spans[item.slices[owner]]
                letters.append({"wordOccurrence": occurrence, "startMs": millis(a), "endMs": millis(b),
                                "ownsSound": i == owner, "paint": [[glyph.start, glyph.end]]})
            evidence = hits[first[0]:last[1]]
            greedy = sum(h.greedy for h in evidence)
            total_tokens += len(evidence)
            supported += greedy
            weakest = min(h.probability for h in evidence)
            if greedy / len(evidence) < 0.6 or weakest < 0.01:
                review.append({"key": source["key"], "wordOccurrence": occurrence, "index": word.index,
                               "text": text[slice(*word.paint)], "startMs": start, "endMs": end,
                               "greedyTokens": greedy, "tokens": len(evidence), "minPeakProbability": round(weakest, 5)})
        result["verses"].append({"key": source["key"], "number": source["number"], "startMs": words[0]["startMs"],
                                 "endMs": words[-1]["endMs"], "text": text, "words": words, "letters": letters})
    if supported == 0:
        raise ValueError("Ни один токен текста не подтверждён акустическим максимумом модели")
    report = {"tokens": total_tokens, "greedyTokens": supported, "reviewWords": review}
    return result, report


def validate(surah, duration_ms=None):
    check_header(surah)
    previous_end = 0
    for verse in surah["verses"]:
        key = verse["key"]
        start, end = verse.get("startMs"), verse.get("endMs")
        if (not integer(start) or not integer(end) or not previous_end <= start < end
                or start + surah["recording"]["offsetMs"] < 0):
            raise ValueError(f"{key}: недопустимые границы аята")
        if duration_ms is not None and end + surah["recording"]["offsetMs"] > duration_ms:
            raise ValueError(f"{key}: конец за пределами записи")
        boundaries = {0, *(m.end() for m in regex.finditer(r"\X", verse["text"]))}
        words, letters = verse.get("words"), verse.get("letters")
        if not isinstance(words, list) or not words or not isinstance(letters, list):
            raise ValueError(f"{key}: требуются массивы words и letters")
        for w in words:
            if (not isinstance(w, dict) or not integer(w.get("index")) or w["index"] < 1
                    or not valid_paint(w.get("paint"), boundaries) or not _inside(w, start, end)):
                raise ValueError(f"{key}: некорректный индекс, paint или интервал слова")
        for ltr in letters:
            if not isinstance(ltr, dict) or not integer(ltr.get("wordOccurrence")) or not 0 <= ltr["wordOccurrence"] < len(words):
                raise ValueError(f"{key}: некорректный wordOccurrence")
            w = words[ltr["wordOccurrence"]]
            paint = ltr.get("paint")
            # The Renderer allows a linked sound to extend past its word, for
            # example in existing teaching recordings. It must stay in the verse.
            if (not isinstance(ltr.get("ownsSound"), bool) or not _inside(ltr, start, end)
                    or not isinstance(paint, list) or not all(valid_paint(p, boundaries)
                    and w["paint"][0] <= p[0] < p[1] <= w["paint"][1] for p in paint)):
                raise ValueError(f"{key}: некорректный paint или интервал буквы в слове {w['index']}")
        previous_end = end


def _inside(item, start, end):
    return (integer(item.get("startMs")) and integer(item.get("endMs"))
            and start <= item["startMs"] <= item["endMs"] <= end)
