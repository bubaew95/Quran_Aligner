"""Command-line entry point for Quran Aligner."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile

from quran_aligner.acoustic import AcousticModel, MODEL, RATE, decoded_audio, quiet_frames
from quran_aligner.catalog import filename_chapter, identify_chapter, read_surah, template_path
from quran_aligner.ctc import forced_align
from quran_aligner.renderer import encode, render, validate
from quran_aligner.script import http_url, integer, prepare
from quran_aligner.source import ROOT, bind_recording, open_audio


def save_outputs(files):
    # Finish both serializations before replacing an existing export.
    with ExitStack() as cleanup:
        staged = []
        for path, data in files:
            if path.is_dir():
                raise ValueError(f"Вместо каталога {path} укажите имя файла")
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                cleanup.callback(temporary.unlink, missing_ok=True)
                json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.write("\n")
            staged.append((temporary, path))
        for temporary, path in staged:
            temporary.replace(path)


def output_paths(args, chapter, audio_path, text_path):
    out = args.out or ROOT / "output" / f"surah_{chapter}.json"
    report = None if args.no_report else args.report or out.with_name(out.stem + "_review.json")
    sources = {text_path.resolve()}
    if audio_path is not None:
        sources.add(audio_path.resolve())
    outputs = [path.resolve() for path in (out, report) if path is not None]
    if (sources.intersection(outputs) or len(outputs) != len(set(outputs))
            or any(parent in outputs for path in outputs for parent in path.parents)):
        raise ValueError("Выберите отдельные файлы для результата, отчёта и исходных данных")
    return out, report


def align(args):
    if not 1 <= args.chunk_seconds <= 60:
        raise ValueError("--chunk-seconds должен быть от 1 до 60")
    if args.start_ms < 0 or (args.end_ms is not None and args.end_ms <= args.start_ms):
        raise ValueError("Требуется 0 <= start-ms < end-ms")
    if args.chapter is not None and not 1 <= args.chapter <= 114:
        raise ValueError("Номер --chapter должен быть от 1 до 114")
    if args.recording_url is not None and not http_url(args.recording_url):
        raise ValueError("--recording-url должен быть адресом HTTP(S)")
    if args.source is None and args.audio is None and args.recording_url is None:
        raise ValueError("Укажите аудиофайл, ссылку в АУДИО/--audio или --recording-url")

    template = None
    chapter = args.chapter
    if args.text:
        if not args.text.is_file():
            raise ValueError(f"Шаблон {args.text} не найден. Уберите --text, чтобы использовать текст из комплекта")
        template = read_surah(args.text)
        if not integer(template.get("id")) or not 1 <= template["id"] <= 114:
            raise ValueError("В --text ожидается id суры от 1 до 114")
        if chapter is not None and chapter != template["id"]:
            raise ValueError("Номер --chapter отличается от id в шаблоне")
        chapter = template["id"]

    recording = args.source or args.audio or args.recording_url
    with (
        open_audio(recording) as audio,
        decoded_audio(audio.path or audio.url) as pcm,
    ):
        if chapter is None:
            chapter = filename_chapter(audio.name)
        start = args.start_ms * RATE // 1000
        stop = args.end_ms * RATE // 1000 if args.end_ms is not None else len(pcm)
        if not start < stop <= len(pcm):
            raise ValueError("Выбранный фрагмент выходит за пределы аудиозаписи")
        clip = pcm[start:stop]
        duration_ms = round(len(pcm) * 1000 / RATE)
        model = AcousticModel(args.model, args.device, args.cache_dir, args.offline)
        count = model.grid.count(len(clip))
        if count == 0:
            raise ValueError("Выбранный фрагмент короче одного кадра модели")
        quiet = quiet_frames(clip, model.grid, count)
        emissions = None
        if chapter is None:
            print("Определяю суру по звучанию…", file=sys.stderr, flush=True)
            emissions = model.emissions(clip, args.chunk_seconds)
            chapter = identify_chapter(emissions, model.alphabet, model.delimiter)

        text_path = args.text or template_path(chapter)
        if template is None:
            template = read_surah(text_path)
        if template.get("id") != chapter:
            raise ValueError(f"В {text_path} ожидался текст суры {chapter}")
        out, report_path = output_paths(args, chapter, audio.path, text_path)
        surah = bind_recording(template, audio, args.reciter, args.recording_url, explicit_template=args.text is not None)
        verses = prepare(surah)
        print(f"Сура {chapter} · {surah['name']}", file=sys.stderr, flush=True)
        tokens, positions = encode(surah, verses, model.alphabet.vocab, model.delimiter)
        if count < len(tokens):
            raise ValueError("В выбранном фрагменте слишком мало аудиокадров для текста")
        if emissions is None:
            emissions = model.emissions(clip, args.chunk_seconds)
        print("Вычисляю путь CTC по тексту суры…", file=sys.stderr, flush=True)
        hits = forced_align(emissions, tokens, model.alphabet.blank)
        result, evidence = render(surah, positions, hits, quiet, model.grid, start)
        validate(result, duration_ms)

    files = []
    if report_path:
        report = {"chapter": result["id"], "audioFile": audio.name, "audioSha256": audio.sha256,
                  "durationMs": duration_ms, "searchStartMs": args.start_ms, "searchEndMs": args.end_ms or duration_ms,
                  "model": args.model, "device": model.device, "frameStepMs": model.grid.stride * 1000 / RATE,
                  **evidence}
        files.append((report_path, report))
    files.append((out, result))
    save_outputs(files)
    print(f"{out} · аятов {len(verses)}, слов {sum(map(len, verses))}, "
          f"записей letters {sum(len(v['letters']) for v in result['verses'])}")
    print(f"Слов для проверки на слух: {len(evidence['reviewWords'])}.")
    if report_path:
        print(f"Отчёт: {report_path}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Тайминги арабского текста по записи для Quran Renderer",
                                     usage="%(prog)s АУДИО [параметры] | %(prog)s validate ФАЙЛ",
                                     epilog="Пример: python align.py align --chapter 80 "
                                            "--recording-url 'https://example.org/surah-80.mp3'")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("align", help="Выровнять текст по записи")
    source = run.add_mutually_exclusive_group(required=False)
    source.add_argument("source", metavar="АУДИО", nargs="?", help="Путь к аудиофайлу или прямая ссылка HTTP(S)")
    source.add_argument("--audio", help="Путь к аудиофайлу или прямая ссылка HTTP(S)")
    run.add_argument("--text", type=Path, help="Свой шаблон вместо встроенного текста суры")
    run.add_argument("--out", type=Path, help="Итоговый JSON, по умолчанию output/surah_<номер>.json")
    run.add_argument("--chapter", type=int, help="Задать номер суры вручную")
    run.add_argument("--reciter", help="Имя чтеца этой записи")
    run.add_argument("--recording-url",
                     help="Ссылка на запись: источник аудио, если не задан АУДИО/--audio, "
                          "и адрес воспроизведения в JSON")
    run.add_argument("--model", default=MODEL, help="Модель Hugging Face или каталог с весами")
    run.add_argument("--cache-dir", type=Path, default=ROOT / "models")
    run.add_argument("--device", choices=("auto", "cpu", "mps"), default="auto")
    run.add_argument("--offline", action="store_true", help="Использовать только загруженные веса")
    run.add_argument("--chunk-seconds", type=int, default=16, help="Длина окна модели без контекста")
    run.add_argument("--start-ms", type=int, default=0, help="Начало области поиска в исходной записи")
    run.add_argument("--end-ms", type=int, help="Конец области поиска в исходной записи")
    reports = run.add_mutually_exclusive_group()
    reports.add_argument("--report", type=Path, help="Путь к отчёту, по умолчанию рядом с итоговым JSON")
    reports.add_argument("--no-report", action="store_true", help="Сохранить только JSON для плеера")
    check = commands.add_parser("validate", help="Проверить файл таймингов без загрузки модели")
    check.add_argument("file", type=Path)
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in ("align", "validate", "-h", "--help"):
        argv.insert(0, "align")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            validate(read_surah(args.file))
            print(f"{args.file} · формат и интервалы прошли проверку")
        else:
            align(args)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Ошибка: {exc}\n")


if __name__ == "__main__":
    main()
