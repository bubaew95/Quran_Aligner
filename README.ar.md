<div dir="rtl" lang="ar">

# محاذاة تلاوة القرآن · Quran Aligner

[English](README.md) · [Русский](README.ru.md) · [العربية](README.ar.md)

أنشئ **توقيتات تلاوة القرآن كلمة بكلمة** من تسجيل صوتي. يطابق البرنامج التلاوة مع النص العربي لأي سورة من سور القرآن الـ١١٤، ويُصدّر أوقات بداية كل آية وكلمة وحرف ونهايتها بالملّي ثانية. يمكنك استخدام ملف JSON في موقعك أو تطبيقك لتظليل الكلمات أو الانتقال إلى آية أو تكرار مقطع. تحتاج إلى Python عند توليد التوقيتات فقط.

[![دعم المشروع](docs/donate.png)](https://pay.cloudtips.ru/p/bf41e0ba)

## البدء السريع

ثبّت Python 3.11 وأضف FFmpeg إلى `PATH`. على macOS يمكنك تشغيل `brew install python@3.11 ffmpeg`. نفّذ الأوامر التالية من المجلد الرئيسي للمشروع باستخدام Bash أو Zsh.

<div dir="ltr">

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
ffmpeg -version
mkdir -p input/audio
```

</div>

ضع تسجيلًا كاملًا لسورة النبأ في `input/audio/78.mp3`. يتضمن المشروع [قوالب النصوص](input/quran). عند التشغيل الأول يحتاج البرنامج إلى الإنترنت لتنزيل نحو 1.26 غيغابايت من أوزان النموذج إلى `models/`.

<div dir="ltr">

```sh
.venv/bin/python align.py align --chapter 78 --audio input/audio/78.mp3
.venv/bin/python align.py validate output/surah_78.json
```

</div>

- يحتوي `output/surah_78.json` على التوقيتات. افتحه في [محرّر التوقيتات](https://github.com/bubaew95/Quran_timeline_editor) للاستماع وضبط حدود الكلمات يدويًا.
- يحدّد `output/surah_78_review.json` الكلمات التي تستحق المراجعة بالسماع. يفحص الأمر `validate` البنية والتوقيتات دون تحميل النموذج.

**إعادة التشغيل تستبدل الملفين.** احتفظ بنسخة من تعديلاتك أو حدّد مسارًا آخر باستخدام `--out`. يستثني Git التسجيلات المحلية وأوزان النموذج وملفات النتائج.

## بنية ملف التوقيتات JSON

استخدم [ملف التوقيتات الكامل](examples/surah_78.json) مع التسجيل نفسه الذي أُنشئ منه، فقد تختلف الوقفات حتى لدى القارئ نفسه. يعرض المقتطف الآية الأولى فقط ويحتفظ بالقيمة الأصلية `verseCount` وهي 40. استخدم الملف الكامل عند التحقق.

<div dir="ltr">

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

</div>

| الحقل | المعنى |
| --- | --- |
| `id` و`name` و`nameArabic` و`verseCount` و`reciter` | رقم السورة واسمها المترجم واسمها العربي وعدد الآيات واسم القارئ. |
| `recording` | نوع التسجيل `kind` هو `audio`، والرابط في `url`. يبدأ الملف الناتج بإزاحة `offsetMs` تساوي صفرًا. |
| `dataset` | مصدر النص والرسم وإصدار البنية والبصمة الرقمية والترخيص كما وردت في القالب. |
| `verses[]` | لكل آية مفتاح `key` مثل `78:1` ورقم `number` يبدأ من واحد ونص أصلي `text`. |
| `startMs` و`endMs` | توقيت الآيات والكلمات والحروف على خط زمني واحد. تشمل الفترة البداية وتستثني النهاية. قد لا توجد كلمة نشطة أثناء الوقف. |
| `words[]` | الكلمات بحسب ترتيب النطق. يبدأ رقم الكلمة `index` من واحد وقد يتكرر. يحدّد `paint` موضعي البداية والنهاية في نص الآية بوحدات نقاط Unicode بدءًا من الصفر، مع استثناء النهاية. |
| `letters[]` | يشير `wordOccurrence` إلى موضع الكلمة في `words` بدءًا من الصفر. يحتوي `paint` على مصفوفة نطاقات في الآية. عند `ownsSound: false` يشترك الحرف مع حرف مجاور في الفترة الصوتية. |

## استخدام التوقيتات في موقعك

تبدأ الكلمة الأولى عند الثانية 18.882 والثانية عند 20.762. حوّل وقت التشغيل في المتصفح إلى ملّي ثانية ثم اطرح الإزاحة.

<div dir="ltr">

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

</div>

حافظ على المسافات والتشكيل كي تتطابق نتائج `Array.from` مع النطاقات. للانتقال إلى آية استخدم `audio.currentTime = (verse.startMs + surah.recording.offsetMs) / 1000`.

شغّل [المثال التفاعلي](examples/index.html) من مجلد المشروع.

<div dir="ltr">

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory examples
```

</div>

افتح [المشغّل المحلي](http://127.0.0.1:8000/) واضغط على التشغيل. لتجربة ملفك ضعه في `examples/` وعدّل المسار في `fetch`. تأكد من أن الزوّار يستطيعون الوصول إلى `recording.url` واستبدل أي رابط محلي قبل النشر.

## تقرير المراجعة

يكفي ملف التوقيتات لتشغيل التلاوة. يعرض هذا المقتطف من [تقرير المراجعة](examples/surah_78_review.json) كلمة واحدة مقترحة للمراجعة.

<div dir="ltr">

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

</div>

- تحدّد `chapter` و`audioFile` و`audioSha256` مصدر التلاوة. تكون البصمة `null` عند البث من رابط. يبيّن `durationMs` مدة التسجيل وتحدّد `searchStartMs` و`searchEndMs` نطاق البحث.
- تصف `model` و`device` و`frameStepMs` النموذج والجهاز والخطوة الزمنية. يحصي `tokens` الرموز المستهدفة، ويحصي `greedyTokens` الرموز التي احتلّت المرتبة الأولى في إطار واحد على الأقل، للسورة أو للكلمة.
- ابحث عن كل كلمة في `reviewWords` باستخدام `key` و`words[wordOccurrence]`. تُقترح المراجعة إذا تصدّر أقل من 60٪ من الرموز أو قلّت أدنى قيمة لاحتمالات الذروة `minPeakProbability` عن 1٪. قد تكون القائمة فارغة. بعد التعديل ارجع إلى ملف التوقيتات المحدّث.

## تسجيلات وقوالب أخرى

بعد تنزيل النموذج جرّب `.venv/bin/python align.py input/audio/78.mp3 --offline`. عند غياب `--chapter` و`--text` يحاول البرنامج تحديد السورة من اسم الملف ثم من الصوت. حدّد رقمًا من 1 إلى 114 عند الالتباس.

استخدم ملف MP3 أو WAV محليًا مع قالب اختياري ورابط للتشغيل. استبدل روابط الأمثلة بروابطك.

<div dir="ltr">

```sh
.venv/bin/python align.py align --chapter 78 \
  --audio input/audio/78.wav --text input/quran/078.json \
  --reciter 'اسم القارئ' --recording-url 'https://example.org/recitations/78.mp3' \
  --out output/surah_78.json --report output/surah_78_review.json
```

</div>

عند غياب الملف المحلي يستخدم البرنامج `--recording-url` مصدرًا للبث ورابطًا للتشغيل. يفكّ FFmpeg ترميز الصوت دون حفظ التسجيل على القرص.

<div dir="ltr">

```sh
.venv/bin/python align.py align --chapter 80 \
  --recording-url 'https://example.org/80.mp3'
```

</div>

يمكن استخدام ملف توقيتات سابق أو [قالب نص وبيانات وصفية](input/quran/079.json). يحافظ البرنامج على النص ونطاقات الكلمات ويستخرج الكلمات عند غياب `words` ويستبدل التوقيتات القديمة. لتكرار أول كلمتين أضف `"occurrences": [1, 2, 1, 2, 3]` إلى الآية. يشترط المحرّر حاليًا عدم تكرار أرقام الكلمات.

يحوّل FFmpeg الصوت إلى قناة واحدة بتردد 16 كيلوهرتز. يعالج [نموذج العربية](https://huggingface.co/jonatasgrosman/wav2vec2-large-xlsr-53-arabic) نوافذ متداخلة وتُحاذى الحروف بخوارزمية CTC بخطوة 20 ملّي ثانية. راجع مواضع المدّ والوصل والوقف بالسماع.

## مرجع الأوامر

| الخيار | الاستخدام |
| --- | --- |
| `--audio` | ملف محلي أو رابط HTTP(S) مباشر. يمكن تمريره أول وسيط. يبحث البرنامج أيضًا في `input/audio/` عند كتابة اسم الملف وحده. |
| `--chapter` و`--text` | رقم السورة ومسار القالب. يجب أن يطابق الرقم قيمة `id` في القالب. |
| `--reciter` و`--recording-url` | القارئ ورابط التشغيل. قد يُسجّل رابط محلي على المنفذ 8000 للملفات المحلية. لا يبدأ خادم تلقائيًا. |
| `--start-ms` و`--end-ms` | حصر البحث في مقطع يشمل النص كاملًا. تظل التوقيتات محسوبة من بداية التسجيل الأصلي. |
| `--out` و`--report` و`--no-report` | تحديد مسار النتيجة والتقرير أو تعطيل التقرير. ينتهي اسم التقرير افتراضيًا بـ `_review.json`. |
| `--device` | يختار `auto` تسريع MPS على أجهزة Mac المتوافقة وإلا يستخدم المعالج. يمكن اختيار `mps` أو `cpu` يدويًا. |
| `--model` و`--cache-dir` و`--offline` | معرّف النموذج أو مساره المحلي ومجلد التخزين وخيار الاقتصار على الأوزان المحفوظة. يحتاج البث إلى الإنترنت. |
| `--chunk-seconds` | طول النافذة من 1 إلى 60 ثانية، والقيمة الافتراضية 16. جرّب 8 لتقليل استهلاك الذاكرة. |

## المعالجة الجماعية والتحرير والاختبار

استبدل القائمة كاملة بما فيها `...` في [downloader.sh](downloader.sh) بأسطر مثل `78|https://example.org/78.mp3`. شغّل `bash downloader.sh` لمعالجة الروابط وعرض السور التي تعذّرت معالجتها. يحفظ السكربت التوقيتات فقط.

انسخ ملف التوقيتات إلى `output/` في المحرّر والتسجيل المطابق إلى `input/audio/`. لمشاركة الملفات عيّن `QURAN_TIMELINE_OUTPUT_DIR` و`QURAN_TIMELINE_AUDIO_DIR` إلى مجلدي المولّد. شغّل `validate` بعد التحرير.

<div dir="ltr">

```sh
.venv/bin/python align.py align --help
.venv/bin/python -m unittest discover -s tests -v
```

</div>

## الترخيص ومصادر النصوص

تخضع الشيفرة الأصلية للمشروع [لرخصة MIT](LICENSE). للنصوص والتسجيلات وأوزان النموذج شروطها الخاصة. وفقًا لبيانات القوالب، تنسب 113 سورة النصّ إلى [Quranic Universal Audio](https://github.com/QUD-Technologies/quranic-universal-audio) ‏(CC BY 4.0)، وينسب [قالب سورة النّازعات](input/quran/079.json) النصّ إلى [تنزيل](https://tanzil.net) ‏(CC BY 3.0). احتفظ ببيانات المصدر عند توزيع النتائج.

</div>
