"""Select the chapter from its filename or from the acoustic transcript."""

from collections import Counter
import json
from math import log, sqrt
from pathlib import Path
import re

import numpy as np

from .script import EQUIVALENT, model_letters
from .source import ROOT


TEXTS = ROOT / "input" / "quran"


def read_surah(path):
    with path.open(encoding="utf-8-sig") as stream:
        data = json.load(stream)
    if isinstance(data, dict):
        data = data.get("surah", data)
    if not isinstance(data, dict):
        raise ValueError(f"Ожидался JSON-объект с данными суры в {path}")
    return data


def template_path(chapter):
    return TEXTS / f"{chapter:03d}.json"


def filename_chapter(name):
    stem = Path(name).stem
    match = re.search(r"(?:^|[\W_])(?:surah?|chapter|сура)[\W_]*(\d{1,3})(?=$|[\W_])", stem, re.I)
    if match is None:
        match = re.fullmatch(r"(\d{1,3})(?:[\W_]+[^\d]+)?", stem)
    if match and 1 <= (number := int(match[1])) <= 114:
        return number
    return None


def fourgrams(letters):
    return {letters[i:i + 4] for i in range(len(letters) - 3)}


def identify_chapter(emissions, alphabet, delimiter):
    """Match the greedy CTC reading to the same 114 scripts used for alignment."""
    ids = emissions.argmax(axis=1)
    collapsed = ids[np.r_[True, ids[1:] != ids[:-1]]] if len(ids) else []
    by_id = {i: token for token, i in alphabet.vocab.items() if token != delimiter and token.isalpha()}
    observed = fourgrams("".join(by_id.get(i, "") for i in collapsed))
    unsure = "По звучанию не удалось однозначно определить суру. Укажите её номер через --chapter"
    if len(observed) < 6:
        raise ValueError(unsure)

    candidates = {}
    frequencies = Counter()
    for number in range(1, 115):
        verses = read_surah(template_path(number))["verses"]
        letters = "".join(model_letters(v["text"]) for v in verses).translate(EQUIVALENT)
        grams = fourgrams(letters)
        candidates[number] = grams
        frequencies.update(grams)

    # A distinctive passage carries more evidence than a common invocation.
    weight = {g: 1 + log(115 / (1 + freq)) for g, freq in frequencies.items()}
    observed_weight = sum(weight.get(g, 1 + log(115)) for g in observed)
    ranking = []
    for number, grams in candidates.items():
        shared = observed & grams
        overlap = sum(weight[g] for g in shared)
        score = overlap / sqrt(observed_weight * sum(weight[g] for g in grams))
        ranking.append((score, len(shared), number))
    ranking.sort(reverse=True)
    score, matches, chapter = ranking[0]
    if matches < 6 or score < 0.22 or score - ranking[1][0] < 0.05:
        raise ValueError(unsure)
    return chapter
