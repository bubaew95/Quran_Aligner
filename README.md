# Quran Aligner

[English](README.md) · [Русский](README.ru.md) · [العربية](README.ar.md)

Generate **word-by-word Quran timestamps** from a recitation. Quran Aligner matches audio to the Arabic text of any of the 114 surahs and exports ayah, word and letter boundaries in milliseconds. Use the JSON in a website, mobile app or player to highlight words, jump to an ayah or repeat a passage. Only generation requires Python.

[![Support the project](docs/donate.png)](https://pay.cloudtips.ru/p/bf41e0ba)

## Quick start

Use Python 3.11 and FFmpeg on your `PATH`. On macOS, run `brew install python@3.11 ffmpeg`. Run the following in Bash or Zsh from the repository root.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
ffmpeg -version
mkdir -p input/audio
```

Place a complete recitation of surah 78 in `input/audio/78.mp3`. The [text templates](input/quran) are included. The first run downloads about 1.26 GB of model weights into `models/`.

```sh
.venv/bin/python align.py align --chapter 78 --audio input/audio/78.mp3
.venv/bin/python align.py validate output/surah_78.json
```

- `output/surah_78.json` contains the timeline. Open it in [Quran Timeline Editor](https://github.com/bubaew95/Quran_timeline_editor) to listen and adjust word boundaries.
- `output/surah_78_review.json` lists words worth checking by ear. `validate` checks structure and timing without loading the model.

**Rerunning replaces both files.** Back up manual edits or choose another `--out` path. Git ignores working audio, model weights and output files.

## Timeline JSON

Pair the [complete timeline](examples/surah_78.json) with the exact recording used to generate it. Even the same reciter may pause differently. This excerpt retains the original `verseCount` but shows only the first of 40 ayahs. Use the full file for validation.

```json
{
  "id": 78,
  "name": "Ан-Наба",
  "nameArabic": "النبأ",
  "verseCount": 40,
  "reciter": "Не указан",
  "recording": {
    "kind": "audio",
    "url": "https://s3server.ru/quran/islam/78.mp3",
    "offsetMs": 0
  },
  "dataset": {
    "slug": "qpc_hafs",
    "schemaVersion": 3,
    "script": "text_qpc_hafs",
    "scriptSha256": "480cbb45578110862a55de91a341e32033adcb02c263175e10b852dd8b1b4ad6",
    "sourceUrl": "https://github.com/QUD-Technologies/quranic-universal-audio",
    "license": "CC BY 4.0"
  },
  "verses": [
    {
      "key": "78:1",
      "number": 1,
      "startMs": 18882,
      "endMs": 25962,
      "text": "عَمَّ يَتَسَآءَلُونَ",
      "words": [
        {"index": 1, "startMs": 18882, "endMs": 20762, "paint": [0, 5]},
        {"index": 2, "startMs": 20762, "endMs": 25962, "paint": [6, 21]}
      ],
      "letters": [
        {"wordOccurrence": 0, "startMs": 18882, "endMs": 20522, "ownsSound": true, "paint": [[0, 2]]},
        {"wordOccurrence": 0, "startMs": 20522, "endMs": 20762, "ownsSound": true, "paint": [[2, 5]]},
        {"wordOccurrence": 1, "startMs": 20762, "endMs": 21162, "ownsSound": true, "paint": [[6, 8]]},
        {"wordOccurrence": 1, "startMs": 21162, "endMs": 21502, "ownsSound": true, "paint": [[8, 10]]},
        {"wordOccurrence": 1, "startMs": 21502, "endMs": 21682, "ownsSound": true, "paint": [[10, 12]]},
        {"wordOccurrence": 1, "startMs": 21682, "endMs": 23862, "ownsSound": true, "paint": [[12, 14]]},
        {"wordOccurrence": 1, "startMs": 23862, "endMs": 24122, "ownsSound": true, "paint": [[14, 16]]},
        {"wordOccurrence": 1, "startMs": 24122, "endMs": 24282, "ownsSound": true, "paint": [[16, 18]]},
        {"wordOccurrence": 1, "startMs": 24282, "endMs": 25702, "ownsSound": true, "paint": [[18, 19]]},
        {"wordOccurrence": 1, "startMs": 25702, "endMs": 25962, "ownsSound": true, "paint": [[19, 21]]}
      ]
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `id`, `name`, `nameArabic`, `verseCount`, `reciter` | Surah number, localized and Arabic names, ayah count and reciter. |
| `recording` | `kind` is `audio`. `url` points to the recording. Generated timelines start at `offsetMs: 0`. |
| `dataset` | Text source, script, schema version, checksum and license from the template. |
| `verses[]` | Each ayah has a `key` such as `78:1`, a one-based `number` and the original `text`. |
| `startMs`, `endMs` | Times on the same timeline for ayahs, words and letters. Include the start and exclude the end. Pauses can have no active word. |
| `words[]` | Spoken occurrences in order. `index` is the one-based word number in the text and can repeat. `paint` is a pair of zero-based Unicode code point offsets in the ayah, end excluded. |
| `letters[]` | `wordOccurrence` indexes `words` from zero. `paint` is an array of ranges in the ayah. With `ownsSound: false`, a letter shares its interval with a neighbor. |

## Use the timeline on a website

The first word starts at 18.882 seconds and the second at 20.762. Convert the browser's playback time to milliseconds and subtract the offset.

```js
function currentWord(surah, audio) {
  const ms = audio.currentTime * 1000 - surah.recording.offsetMs;
  const active = item => item.startMs <= ms && ms < item.endMs;
  const verse = surah.verses.find(active);
  const word = verse?.words.find(active);
  if (!word) return null;

  const [from, to] = word.paint;
  const text = Array.from(verse.text).slice(from, to).join("");
  return { verseKey: verse.key, index: word.index, text };
}
```

Keep the original spaces and vowel marks so `Array.from` matches the stored ranges. Seek with `audio.currentTime = (verse.startMs + surah.recording.offsetMs) / 1000`.

Run the [example player](examples/index.html) from the project root.

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory examples
```

Open [localhost](http://127.0.0.1:8000/) and press play. For your own timeline, put the JSON in `examples/` and update `fetch`. Make sure `recording.url` is accessible to your visitors. Replace any loopback URL before publishing.

## Review report

The player only needs the timeline. This [review report](examples/surah_78_review.json) excerpt shows one flagged word.

```json
{
  "chapter": 78,
  "audioFile": "78.mp3",
  "audioSha256": null,
  "durationMs": 461520,
  "searchStartMs": 0,
  "searchEndMs": 461520,
  "model": "jonatasgrosman/wav2vec2-large-xlsr-53-arabic",
  "device": "mps",
  "frameStepMs": 20.0,
  "tokens": 801,
  "greedyTokens": 741,
  "reviewWords": [
    {
      "key": "78:1",
      "wordOccurrence": 1,
      "index": 2,
      "text": "يَتَسَآءَلُونَ",
      "startMs": 20762,
      "endMs": 25962,
      "greedyTokens": 7,
      "tokens": 8,
      "minPeakProbability": 9e-05
    }
  ]
}
```

- `chapter`, `audioFile` and `audioSha256` identify the input. The hash is `null` for streamed audio. `durationMs` covers the recording while `searchStartMs` and `searchEndMs` delimit the search.
- `model`, `device` and `frameStepMs` describe the run. `tokens` counts targets and `greedyTokens` counts those ranked first in at least one aligned frame, overall or per word.
- Locate each `reviewWords` entry using `key` and `words[wordOccurrence]`. A word is flagged if fewer than 60% of its tokens ranked first or its weakest peak probability (`minPeakProbability`) is below 1%. The list can be empty. After editing, read times from the updated timeline.

## Other recordings and templates

After downloading the model, try `.venv/bin/python align.py input/audio/78.mp3 --offline`. Without `--chapter` or `--text`, the program tries the filename, then the audio. Specify a number from 1 to 114 if uncertain.

Use a local MP3 or WAV with an optional template and playback URL. Replace the sample URLs with your own.

```sh
.venv/bin/python align.py align --chapter 78 \
  --audio input/audio/78.wav --text input/quran/078.json \
  --reciter 'Reciter name' --recording-url 'https://example.org/recitations/78.mp3' \
  --out output/surah_78.json --report output/surah_78_review.json
```

With no local source, `--recording-url` supplies both the audio stream and the playback URL. FFmpeg decodes the stream without saving an audio file.

```sh
.venv/bin/python align.py align --chapter 80 \
  --recording-url 'https://example.org/80.mp3'
```

Templates can be existing timelines or [text and metadata](input/quran/079.json). Alignment preserves text and word ranges, splits text if `words` is missing and replaces old timings. For repeats, add `"occurrences": [1, 2, 1, 2, 3]` to an ayah to repeat its first two words. The companion editor currently requires unique word indices.

FFmpeg decodes mono audio at 16 kHz. The [Arabic wav2vec2 model](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-arabic) processes overlapping windows and CTC aligns letters at 20 ms steps. Listen closely around long vowels, connected speech and pauses.

## Command reference

| Option | Use |
| --- | --- |
| `--audio` | Local file or direct HTTP(S) URL. Alternatively pass it as the first argument. Bare filenames are also searched in `input/audio/`. |
| `--chapter`, `--text` | Surah number and template path. The number must match the template `id`. |
| `--reciter`, `--recording-url` | Reciter and playback URL. A local file may default to a loopback URL on port 8000. No server starts automatically. |
| `--start-ms`, `--end-ms` | Restrict the search to a segment containing all supplied text. Times remain relative to the full recording. |
| `--out`, `--report`, `--no-report` | Set the output path and optional report path or skip the report. The default report suffix is `_review.json`. |
| `--device` | `auto` selects MPS where available on Mac, otherwise CPU. You can force `mps` or `cpu`. |
| `--model`, `--cache-dir`, `--offline` | Hugging Face model ID or local path, cache directory and cached weights only. Streaming still requires internet. |
| `--chunk-seconds` | Window length from 1 to 60 seconds, default 16. Try 8 to reduce memory use. |

## Batch processing, editing and tests

Replace the entire list including `...` in [downloader.sh](downloader.sh) with lines like `78|https://example.org/78.mp3`. Run `bash downloader.sh` to process each URL and list failures. The script saves timings only.

Copy the main JSON to the editor's `output/` and the matching audio to `input/audio/`. To share files, point `QURAN_TIMELINE_OUTPUT_DIR` and `QURAN_TIMELINE_AUDIO_DIR` at the generator's folders. Run `validate` after editing.

```sh
.venv/bin/python align.py align --help
.venv/bin/python -m unittest discover -s tests -v
```

## License and text sources

The project's original code uses the [MIT License](LICENSE). Text, recordings and model weights retain their own terms. According to the template metadata, 113 surahs credit [Quranic Universal Audio](https://github.com/QUD-Technologies/quranic-universal-audio) (CC BY 4.0) and [surah 79](input/quran/079.json) credits [Tanzil](https://tanzil.net) (CC BY 3.0). Preserve source attribution when distributing results.
