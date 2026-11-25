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
| `fasttext_only` | fastText names a language lingua cannot detect, with confidence of at least 0.5 | fastText's answer | FALSE |
| `majority` | langdetect sides with fastText. Or it sides with lingua, and either the text has at least 50 characters or fastText's confidence is below the cutoff. | the language with two votes | TRUE |
| `fasttext_conf` | fastText's confidence is at least the cutoff (0.7) | fastText's answer | FALSE |
| `disagree_low_conf` | anything else | `und` | FALSE |

fastText is the fallback because the review showed it is the most accurate on hard notes. Lingua with all 75 languages turned on labels short English notes as Tswana, Shona or Latin.

## Validation without people

Agreement checks need no labels: the manifest reports how often each pair of detectors agrees.

To set the cutoff, Claude Code reviewed a sample of notes. It read only the clean text and never saw the detectors' answers.

1. Write a review sheet: `classify.py --review-sample <csv>`. The sheet covers:
   - every note where lingua and fastText disagree (or a sample of 300 if there are more than 400);
   - 100 notes where they agree, as a control;
   - 50 short notes;
   - 50 notes from pairs that are easy to confuse.
2. Fill in `lang_review` and `sure` for each note.
3. Run `classify.py --labels <csv>`. It picks the lowest fastText cutoff at which `fasttext_conf` labels are at least 95% correct, then reports accuracy by `reason`, by detector and by language.

The cutoff and the 50-character rule were tuned on the same week they are measured on, so the week's accuracy figures are optimistic. RAs can label the same sheet later to confirm them.

## Corpus run (2026-11-20)

The full corpus ran with the cutoff fixed at 0.7 and no retuning: `exports/corpus_2026-11-04/note_language.parquet`. It has 3,288,947 notes and 3,008,441 distinct texts. It took 49 minutes, 41 of them in langdetect, which runs on one core.

- 87 languages. 0.88% `und`. 98.9% reliable.
- A fresh blind Claude Code review of 530 corpus texts (`language_review_fresh.csv`, results in `language_review_fresh_results.json`) found 99.3% weighted accuracy. Labeled notes (not `und`) were 99.87% precise.

Known weak spots. None are fixed yet; each one needs a decision from the user.

- fastText labels some Arabic as Egyptian Arabic (`arz`). An alias to `ar` would fix it, but alias changes invalidate the detector cache and force a full rerun of about 50 minutes.
- The 10-character `too_short` rule sends short Japanese notes to `und` (about 4,000 CJK notes).
- Most `disagree_low_conf` notes are short English and could be recovered.

A change in `combine.py` alone reuses the cached detector answers and reruns in minutes.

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
