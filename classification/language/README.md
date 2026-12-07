# Language classification (Deliverable 1)

Labels the language of each Community Note. Three detectors vote, and a fixed rule picks the answer. No person needs to check the labels. Human review is a stretch goal.

## Run it

```bash
.venv/bin/pip install -r classification/language/requirements.txt
.venv/bin/python -m unittest discover -s classification/language/tests

# The week (default input: exports/week_2026-07-14_2026-07-20/note_text.parquet)
.venv/bin/python classification/language/classify.py

# The full corpus
.venv/bin/python classification/language/classify.py \
    --input exports/corpus_2026-11-04/notes_corpus.parquet
```

The first run downloads the fastText model `lid.176.bin` (131 MB) into `models/`, which git ignores. The week takes about 20 seconds.

The input is any Parquet file with `note_id`, `summary_md5` and `summary`. Each distinct text is classified once. The output goes next to the input:

- `note_language.parquet`: one row per (`note_id`, `summary_md5`).
- `note_language_manifest.json`: thresholds, detector versions, detector agreement, the reason mix, the language mix overall and by `creator_type`, and the review results.

A rerun reuses the detector answers from the last `note_language.parquet` when the versions match, so it only redoes the combine step.

## How a label is picked

1. **Clean.** Decode HTML entities, remove URLs and @mentions, collapse whitespace (`clean.py`). URL slugs are mostly English, so they would pull every note toward English.
2. **Detect.**
   - **lingua-py** in high-accuracy mode, with all 75 languages.
   - **fastText `lid.176`**, through `fasttext-predict`. The `fasttext` and `fasttext-numpy2` packages have no build for Python 3.13 on Apple silicon.
   - **langdetect**, seeded so results repeat.
3. **Normalize codes.** Use ISO 639-1 where one exists, otherwise ISO 639-3. Croatian, Serbian and Bosnian become one code, `hbs`, because the detectors split the same text three ways. Brazilian and European Portuguese are not split either.
4. **Combine** (`combine.py`). The rules run in order:

| `reason` | Rule | `lang` | `is_reliable` |
| --- | --- | --- | --- |
| `too_short` | Clean text under 10 characters | `und` | FALSE |
| `agree` | lingua and fastText give the same answer | that language | TRUE |
| `majority` | langdetect sides with fastText or with lingua | the language with two votes | TRUE |
| `no_majority` | anything else | `und` | FALSE |

Every label that is not `und` has two votes behind it. There are no confidence cutoffs.

Until 2026-11-30 the rule also let fastText win alone when it was at least 70% confident, or when it named a language lingua lacks. The user dropped those fallbacks because the plain vote is easier to explain. On the corpus the change cost 4,732 more `und` notes, switched 1,977 notes to another language (mostly short English notes that lingua and langdetect both misread), and lowered estimated accuracy from 99.3% to 99.15%. The old rule is in git history.

## Validation without people

Agreement checks need no labels: the manifest reports how often each pair of detectors agrees.

To measure accuracy, Claude Code reviewed a sample of notes. It read only the clean text and never saw the detectors' answers.

1. Write a review sheet: `classify.py --review-sample <csv>`. The sheet covers:
   - every note where lingua and fastText disagree (or a sample of 300 if there are more than 400);
   - 100 notes where they agree, as a control;
   - 50 short notes;
   - 50 notes from pairs that are easy to confuse.
2. Fill in `lang_review` and `sure` for each note.
3. Run `classify.py --labels <csv>`. It reports accuracy by `reason`, by detector and by language.

The week's review (`language_review.csv`, 490 notes) tuned the first rule's cutoff. The current rule has nothing tuned. Under it the week scores 98.4% (98.6% under the first rule). RAs can label the same sheet later to confirm the figures.

## Corpus run (2026-11-20)

The full corpus is in `exports/corpus_2026-11-04/note_language.parquet`. It has 3,288,947 notes and 3,008,441 distinct texts. The first run took 49 minutes, 41 of them in langdetect, which runs on one core. On 2026-11-30 it was rerun with the plain vote in 60 seconds, from cached detector answers.

- 63 languages. 1.03% `und` (0.88% under the first rule).
- A fresh blind Claude Code review of 530 corpus texts (`language_review_fresh.csv`) found 99.15% weighted accuracy under the current rule (`language_review_fresh_rescored.json`) and 99.3% under the first (`language_review_fresh_results.json`). Labeled notes (not `und`) were 99.87% precise under both.

Known weak spots. None are fixed yet; each one needs a decision from the user.

- 24 languages that only fastText knows, such as Galician, Egyptian Arabic, Pashto and Kurdish, can never get two votes. Their 224 notes became `und` or a neighboring language (Spanish, Portuguese, Arabic, Persian).
- The 10-character `too_short` rule sends short Japanese notes to `und` (about 4,000 CJK notes).
- Most `no_majority` notes are short English. The first rule's fastText fallback recovered most of them.

A change in `combine.py` alone reuses the cached detector answers and reruns the corpus in about a minute. A change to the detectors or to code aliases forces a full rerun of about 50 minutes.

## Output columns

| Column | Meaning |
| --- | --- |
| `note_id`, `summary_md5` | Keys. Join to other tables on both. |
| `lang` | Final language code. `und` means undetermined. |
| `lang_confidence` | The winning detector's score, from 0 to 1 |
| `is_reliable` | TRUE when at least two detectors agree |
| `reason` | Which rule decided (see the table above) |
| `lang_lingua`, `conf_lingua`, `lang_fasttext`, `conf_fasttext`, `lang_langdetect`, `conf_langdetect` | Each detector's own answer |
| `text_len_clean`, `n_urls` | Length after cleaning, and the number of URLs removed |
| `detector_versions`, `run_id`, `classified_at` | Provenance |

## Caveats

- Language describes the note text only. The data has no location fields, so "notes in Portuguese" does not mean "notes from Brazil".
- AI writers may be limited to certain languages, so any comparison of language by `creator_type` is confounded.
- Bilingual notes get one label: the language with more text.
