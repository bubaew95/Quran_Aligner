import unittest

import numpy as np

from quran_aligner.acoustic import Alphabet, FrameGrid, windows
from quran_aligner.ctc import forced_align
from quran_aligner.renderer import encode, render, validate
from quran_aligner.script import prepare


def surah(text):
    return {
        "id": 79, "name": "Ан-Назиат", "nameArabic": "النازعات", "reciter": "Test", "verseCount": 1,
        "recording": {"kind": "audio", "url": "https://example.org/audio", "offsetMs": 0},
        "dataset": {"slug": "test", "schemaVersion": 3, "script": "test", "scriptSha256": "test",
                    "sourceUrl": "https://example.org/text", "license": "test"},
        "verses": [{"number": 1, "key": "79:1", "text": text}],
    }


def log_probabilities(ids, size):
    p = np.full((len(ids), size), 0.001, dtype=np.float32)
    p[np.arange(len(ids)), ids] = 1 - 0.001 * (size - 1)
    return np.log(p)


class AlignmentTests(unittest.TestCase):
    def test_repeated_label_needs_a_blank_and_intro_stays_outside(self):
        raw = log_probabilities([3, 3, 0, 1, 1, 0, 1, 0, 2, 3, 3], 4)
        self.assertEqual([(h.first, h.stop) for h in forced_align(raw, [1, 1, 2], 0)],
                         [(3, 5), (6, 7), (8, 9)])
        with self.assertRaisesRegex(ValueError, "короткая"):
            forced_align(raw[:2], [1, 1], 0)

    def test_diacritics_and_variant_alifs_keep_acoustic_probability(self):
        raw = {"<pad>": 0, "|": 1, "ا": 2, "أ": 3, "ِ": 4, "و": 5, "ل": 6, "ن": 7}
        alphabet = Alphabet(raw, 0, "|", len(raw))
        # An unrelated invocation, followed by a sustained vocalised opening.
        frames = [6] * 8 + [0] * 8 + [5, 4, 4, 3, 6, 4, 4, 7, 0]
        p = alphabet.pool(log_probabilities(frames, len(raw)))
        np.testing.assert_allclose(np.exp(p).sum(axis=1), 1, atol=1e-6)
        target = [alphabet.vocab[t] for t in "والن"]
        hits = forced_align(p, target, alphabet.blank)
        self.assertEqual([h.first for h in hits], [16, 19, 20, 23])

    def test_context_windows_cover_every_frame_exactly_once(self):
        grid = FrameGrid(320, 400)
        count = grid.count(98765)
        positions = []
        for samples, keep, dest in windows(count, grid, 57, 11):
            actual = np.arange(grid.count(samples.stop - samples.start))[keep] + samples.start // grid.stride
            np.testing.assert_array_equal(actual, np.arange(dest.start, dest.stop))
            positions.extend(actual)
        self.assertEqual(positions, list(range(count)))

    def test_original_graphemes_repeats_and_audio_offset(self):
        data = surah("۞ وَٱلشَّمْسِ قَالُواْ")
        verse = data["verses"][0]
        sep = verse["text"].index(" ", 2)
        verse["words"] = [{"index": 1, "paint": [2, sep], "startMs": 99999},
                          {"index": 1, "paint": [2, sep]}, {"index": 2, "paint": [sep + 1, len(verse["text"])]}]
        self.assertEqual([w.index for w in prepare(data)[0]], [1, 2])
        verse["occurrences"] = [1, 1, 2]
        rows = prepare(data)
        vocab = {t: i for i, t in enumerate(("", "|", "و", "ا", "ل", "ش", "م", "س", "ق"))}
        tokens, pos = encode(data, rows, vocab, "|")
        ids, quiet = [0] * 12, [True] * 12
        for token in tokens:
            ids.extend([token, 0])
            quiet.extend([False, False])
            if token == vocab["|"]:
                ids.extend([0] * 12)
                quiet.extend([True] * 12)
        hits = forced_align(log_probabilities(ids, len(vocab)), tokens, 0)
        result, report = render(data, pos, hits, np.array(quiet), FrameGrid(320, 400), 16000)
        validate(result)
        v = result["verses"][0]
        self.assertEqual(v["text"], verse["text"])
        self.assertEqual([w["index"] for w in v["words"]], [1, 1, 2])
        self.assertEqual(v["words"][0]["paint"], v["words"][1]["paint"])
        self.assertGreater(v["words"][1]["startMs"] - v["words"][0]["endMs"], 200)
        self.assertGreaterEqual(v["startMs"], 1000)
        self.assertLess(v["endMs"], 99999)
        self.assertEqual(report["reviewWords"], [])
        for occurrence, w in enumerate(v["words"]):
            group = [l for l in v["letters"] if l["wordOccurrence"] == occurrence]
            visible = "".join(v["text"][a:b] for l in group for a, b in l["paint"])
            self.assertEqual(visible, v["text"][slice(*w["paint"])])
            owned = {(l["startMs"], l["endMs"]) for l in group if l["ownsSound"]}
            self.assertTrue(all((l["startMs"], l["endMs"]) in owned for l in group))
            self.assertTrue(all(w["startMs"] <= a < b <= w["endMs"] for a, b in owned))
        self.assertFalse(v["letters"][-1]["ownsSound"])  # Silent alif after plural wāw.
        v["letters"][0]["paint"] = [[2, 3]]  # Splits the first vowel from wāw.
        with self.assertRaisesRegex(ValueError, "paint"):
            validate(result)

    def test_templates_with_omitted_words_or_out_of_vocab_letters_fail(self):
        data = surah("بَ سَ")
        data["verses"][0]["words"] = [{"index": 1, "paint": [0, 2]}]
        with self.assertRaisesRegex(ValueError, "79:1"):
            prepare(data)
        del data["verses"][0]["words"]
        with self.assertRaisesRegex(ValueError, "79:1"):
            encode(data, prepare(data), {"|": 0, "ب": 1}, "|")


if __name__ == "__main__":
    unittest.main()
