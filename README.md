Dictionaries
============

Per-language word data for Indic Keyboard. From one curated word-frequency list per language,
the pipeline produces **both** of the keyboard's dictionary formats:

* `main_<code>.dict` — the LatinIME binary dictionary used by the non-transliteration layouts.
* `<code>.vst` + `<code>-*.vlf` — the govarnam scheme + learnings packs used by the Varnam
  transliteration layouts

Both are published as a per-language `<code>.zip` plus an `index.json` manifest on GitHub
Releases, which the keyboard downloads on demand.

Layout
------
```
languages/<code>/
  meta.json         # name, wiki code, has_varnam, script ranges, min_freq, max_words, packs
  wordfreq.txt      # canonical, curated "word count" list (the single source of truth)
  bigramfreq.txt    # optional "word1 word2 count" list -> next-word prediction bigrams
  lexicon.txt       # optional bare-word list appended at a floor frequency (valid +
                    # completable, never outranks corpus words); seeded by tools/lexicon.py
  scheme/<code>.vst # varnam languages only — fetched from varnamproject/schemes, not committed
build.py            # per-stage build orchestrator
Makefile            # per-language entry points (see `make help`)
tools/              # dwn.sh (dump), extract.py (parser), dicttool_aosp.jar
```

Building
--------
```
make varnamcli                 # download the govarnam CLI (once)
make schemes                   # fetch varnam .vst files from varnamproject/schemes (once)
make download LANG=ml          # fetch the Wikipedia dump
make extract  LANG=ml          # dump -> languages/ml/wordfreq.candidate.txt (review, then commit)
make lexicon  LANG=ml          # open dictionary data -> languages/ml/lexicon.txt (review, then commit)
make lang     LANG=ml          # wordfreq.txt -> combined -> dict -> varnam -> dist/ml.zip
make all                       # build every language + dist/index.json
```
Scheme tables (`.vst`) and the govarnam CLI are upstream artifacts fetched on demand (pinned via
`SCHEMES_TAG` / `GOVARNAM_VER`).
The Wikipedia crawl: `extract.py` writes `wordfreq.candidate.txt` and
`bigramfreq.candidate.txt`, to diff against the committed `wordfreq.txt` / `bigramfreq.txt` and
merge by hand.
Words are script-limited to the language's Unicode `ranges`, pruned below `min_freq`, and
single-grapheme fragments (a lone chillu, a dead consonant, a consonant+matra) are dropped — the
same cleaning is re-applied at build time to whatever feeds the `.combined`/`.vlf`.

Next-word prediction bigrams
--------
When `languages/<code>/bigramfreq.txt` exists, each dictionary word gets `bigram=` entries (its
most likely next words), which is what the keyboard's suggestion strip predicts after a word is
committed. The extractor counts only pairs separated by pure whitespace (markup, punctuation and
sentence boundaries break adjacency), pruned by `bigram_min_freq` (defaults to `min_freq`) and
capped at `max_bigrams` (default 200000). At build time each head word keeps its top
`bigrams_per_word` (default 5) successors whose targets survived word curation.

One selection rule needs explaining: the binary format stores a bigram's probability relative to
the *target* word's unigram weight, flooring it there — so an ultra-frequent successor listed
anywhere in a head's list would always outrank content successors in the strip. A successor with
unigram weight ≥ `bigram_unigram_cutoff` (default 240) is therefore kept only when it is the
head's #1 next word.

Languages
--------
Dictionary (all): Assamese, Bengali, Gujarati, Hindi, Kannada, Konkani, Kashmiri, Maithili,
Malayalam, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santali, Sindhi, Tamil, Telugu, Tulu, Urdu.

Varnam (`.vst` + `.vlf`): Assamese, Bengali, Gujarati, Hindi, Kannada, Malayalam, Marathi,
Nepali, Odia, Punjabi, Sanskrit, Tamil, Telugu.

Data attribution
----------------
`languages/ml/lexicon.txt` is derived from the [Olam open datasets](https://olam.in/p/open):
the Datuk corpus (Open Data Commons Open Database License v1.0) and the E.K. Kurup corpus
(CC BY-SA 4.0). `languages/kn/lexicon.txt` is derived from the
[Alar dictionary data](https://github.com/alar-dict/data) (ODbL v1.0, © V. Krishna).
The keyboard app surfaces these licenses on its About page.

License
--------
GPLv2

Offline voice typing
--------------------

A GitHub release contains one manifest at
`https://github.com/jishnu7/dictionaries/releases/latest/download/index.json`.
The existing `schemes` array lists dictionary packs. The optional `voices` array
lists independent voice packs. Read both from the same response and treat a missing
`voices` field as an empty list on older releases. Match voice packs by `id` and `format`
even when the keyboard uses several scripts or layouts. English has a voice pack
even though its dictionary ships with the app.

* [TinyASR](https://github.com/dkaraush/tinyasr) uses Apache-2.0 models and MIT-licensed Silero VAD.
  The five `voice-tiny-*` packs cover English (en), Hindi/Marathi/Urdu (hi),
  Bengali (bn), Gujarati/Punjabi/Odia/Assamese (gu) and Tamil (ta).
  Each group uses one download identified by the code in parentheses.
  Source hashes and sizes in `files` verify the gzip downloads before extraction.
  Each ZIP includes `model.tzf`, `vad.onnx` and license notices.
* For beta 1 compatibility, keep the original English and Hindi packs with their own IDs.
  English uses Moonshine Small Streaming (MIT), quantized ORT files from the
  [Moonshine AI catalogue](https://github.com/moonshine-ai/moonshine/blob/d8d8fa29d05ca67441a7719e70099f9f48917a93/core/moonshine-model-file-metadata.generated.cpp).
* Hindi, Kannada, Malayalam and Telugu use [Adalat AI Koyal 120M](https://huggingface.co/collections/adalat-ai/koyal-onnx)
  INT8 ONNX exports ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
  Each archive contains the encoder, joint decoder, vocabulary and config.
  The keyboard supplies shared processing components such as the NeMo 80-band frontend.

Each voice entry carries a stable `id` (e.g. `voice-ml`), `lang`, `name`, `model`,
`format`, independent `version`, `file`, release `url`, byte `size`, ZIP `sha256`,
per-file hashes in `files`, and attribution. Check the voice version by ID on
every index refresh, even if the dictionary version is unchanged. Verify the ZIP
before installation. Model files sit at the archive root alongside `NOTICE.txt`.
The upstream files are unchanged and retain their own licenses.

Use Python 3.11+ and curl. Release builds enable voice packs explicitly. For example,
substitute the intended release tag for `vN` below.

```sh
make all VOICES=1 BASE_URL=https://github.com/jishnu7/dictionaries/releases/download/vN
# Or rebuild the shared index from existing dist/<code>.json dictionary sidecars
make index VOICES=1 BASE_URL=https://github.com/jishnu7/dictionaries/releases/download/vN
python3 -m unittest voice.test_packs
```

The initial download is about 1.13 GB. The builder verifies each file against
`voice/models.json` and caches it by SHA-256 in `build/voice/`. The ten
`dist/voice-*.zip` files are release assets only. Local builds without
`VOICES=1` remain dictionary-only. When updating a model, verify source and
license, update its pinned URLs, sizes and hashes, then increment its own version.
