# Community Notes Research Platform, Phase 2 (Revised)

## Scope and Approach for the Four Deliverables

| Field | Value |
| --- | --- |
| Version | 2.1 |
| Date | 2026-11-07 |
| Status | Draft for review |
| Supersedes | Parts of `PRD-TDD_Phase2_Community_Notes_Platform.md` v1.1 (see Section 9) |

This document scopes the revised Phase 2. Each deliverable gets one section covering:

- the problem
- the recommended approach
- the steps and effort
- the output
- how we validate it
- risks and open questions

Section 2 covers the data foundation all four share. Read it first.

---

## 1. Summary

### 1.1 What changed

We can no longer run pipelines on GCP. The Cloud Functions are gone, and we will not rebuild them. The BigQuery datasets were deleted on 2026-11-03. The raw ZIP snapshots in GCS survive, and we rebuild what we need from them locally (Section 2.1). All new work runs locally, on a laptop or in Google Colab. GCP appears in this document only as a target state for later.

The budget is also limited to existing subscriptions. There is no paid API budget. External APIs are allowed when they cost nothing extra.

### 1.2 The four deliverables

| # | Deliverable | Owner | Approach in one line |
| --- | --- | --- | --- |
| 1 | Language classification (code) | Wild Guevara | Clean the text, detect with lingua-py, cross-check with fastText, keep the professor's langdetect as a baseline |
| 2 | Topic classification (model) | Wild Guevara | 11-topic codebook, one local classifier, trained two ways (keyword weak labels vs Claude-labeled sample) and compared on one gold set |
| 3 | Agent methodology (markdown doc) | Tala Abuzeid | Semantic layer of templated metrics, local DuckDB backend now, BigQuery on Cloud Run later |
| 4 | React app wireframe | Tala Abuzeid | ASCII wireframes for review, then a clickable prototype on exported data with a scripted agent chat panel |

### 1.3 What we dropped

- Pipeline recovery and the daily catch-up (old Milestone 0).
- Reconstruction of 2025 history.
- BigQuery ML and Gemini as the classification engine.
- Any Gold rebuild, including `creator_type_at_authorship`.

### 1.4 Deadline

M4 is the end of November 2026. That leaves about three and a half working weeks, with the Thanksgiving week in the middle. Section 7 shows what fits.

---

## 2. Shared foundations

### 2.1 Step 0: data access (resolved 2026-11-07)

We checked GCP on 2026-11-07. The answer changes Path A.

**What survives and what does not:**

| Asset | State on 2026-11-07 |
| --- | --- |
| BigQuery datasets (`bronze`, `silver`, `gold`, `gold_mock`, `gold_test`) | **Deleted on 2026-11-03** by a project owner. We chose not to restore them. Gold, its SCD2 history and `pipeline_log` are gone. |
| Raw bucket `gs://birdwatch_raw_data` | **Intact.** 2.99 TB of X's daily ZIP snapshots. Data dates 2025-12-29 to 2026-11-04 at the root, plus a `2025/` folder with 160 daily snapshots from 2025-07-11 to 2025-12-28. |
| Gaps in the raw bucket since July | 2026-08-24 to 08-28, 09-07 to 10-11, 10-22, 10-23, 10-25, 11-03 |
| Download function | Running again since 2026-10-21. New snapshots still land daily. |
| Loader function | Gone. No pipeline runs. |

X's files are cumulative. One day's files hold every note, every rating and every status back to 2021. So we rebuild what we need locally from a handful of ZIPs. Both paths below run with DuckDB in the repo's `.venv`. They reuse the loader's rules: column lists from `ingest.py`, Silver dedup from `sql/02_silver.sql` (transpiled with sqlglot), and SCD2 tracked columns from `scd2.py`.

#### Path A: rebuild one week from raw files

```
.venv/bin/python local/build_week.py --start 2026-07-14 --end 2026-07-20
```

**Window:** data dates 2026-07-14 to 2026-07-20, the last week Gold covered. Rerun with another window to add weeks. Any window inside the raw coverage above works.

**Inputs (about 17 GB downloaded once into `data/raw/`):** notes, `noteStatusHistory` and `userEnrollment` for each day plus the day before (the diff baseline). Ratings and `batSignals` for the last day only.

**Outputs in `exports/week_2026-07-14_2026-07-20/`:**

| File | Content | Gold equivalent |
| --- | --- | --- |
| `notes.parquet` | Notes created in the window, as SCD2 versions, no text | `dim_notes` rows for the cohort |
| `note_text.parquet` | `note_id`, `summary_md5`, `summary`, `first_seen` | Text split out of `dim_notes` |
| `note_status.parquet` | Scoring snapshots of cohort notes | `fact_note_status_snapshots` |
| `ratings.parquet` | Every rating created in the window | `fact_ratings` partitions |
| `users_changed.parquet` | Enrollment changes per day, with `from_*` and `to_*` | `dim_users` versions, plus the missing `from_state` |
| `users_cohort.parquet` | Last-day enrollment of cohort authors and window raters | Current `dim_users` rows |
| `note_requests.parquet` | `batSignals` rows that touch the window | `fact_note_requests` |
| `manifest.json` | Sources with MD5s, row counts, caveats | None |

**First run (2026-11-07):**
- 20,797 cohort notes, 60 of them deleted within the week.
- About 40% of the notes come from 22 `apiEarnedIn` accounts.
- 929,575 ratings, about 130,000 a day.
- 73,319 status snapshots.
- 6,751 enrollment changes.
- 216,790 cohort users.

All seven days parsed with zero malformed lines.

**What the rebuild cannot give back:**

- Surrogate keys. Join on natural keys (`note_id`, `participant_id`).
- `pipeline_log`.
- `gold_mock` as a dataset. `sql/06_gold_mock.sql` can regenerate it.
- Versions from before the window for notes and users outside the cohort.

**What one week cannot answer (say this plainly to the team):**

- Trends become daily counts over seven days.
- Before/after comparisons need more weeks. The raw bucket holds them, including the `2025/` folder, so this is now a matter of effort.
- Rater promotions and demotions show only the changes seen that week.

#### Path B: the full note corpus for classification

```
.venv/bin/python local/build_corpus.py --date 2026-11-04
```

The 2026-11-04 snapshot in the bucket is the corpus. No manual download from X is needed.

`exports/corpus_2026-11-04/notes_corpus.parquet` holds:
- 3,288,947 notes, created 2021-01-28 to 2026-11-05.
- 3,008,441 distinct texts.
- No null summaries.

Columns: `note_id`, `tweet_id`, `author_participant_id`, `created_at`, `classification`, `summary`, `summary_md5`, `current_status`, `creator_type`.

`creator_type` uses the author's enrollment on the snapshot date. 360,711 notes come from `apiEarnedIn` authors.

Path B gives current state only. It has no version history.

**Schema drift:** X added a column to `noteStatusHistory` after July (`timestampMillisAbovePcrhThreshold`). The local reader accepts new trailing columns and records them in the manifest. The old loader would have refused the file.

**Recommendation:** use both paths. Path A feeds the app and agent prototypes with Gold-shaped data. Path B feeds the two classifiers.

**Risk:** the bucket is the last copy of this history. If more weeks or the 2025 snapshots matter, download them before anything else is deleted.

### 2.2 Shared keys and gotchas

- **Key every label on `note_id` plus `summary_md5`.** A note's text can change between versions, so `note_id` alone is ambiguous. Python's `hashlib.md5(summary.encode("utf-8")).hexdigest()` equals BigQuery's `TO_HEX(MD5(summary))`.
- **Keep `note_id` as a string or pandas `Int64`.** Note IDs are around 2e18, beyond what a float holds exactly. One `float` cast silently corrupts the join.
- **Never add label columns to `dim_notes`.** That would change its row hash and re-version every note (CLAUDE.md design decision 5). Labels live in their own tables.

### 2.3 Caveats every output must carry

Every chart, table, and agent answer must surface these:

1. **Data ends at 2026-07-20.** It also has gaps: 21 excluded dates earlier in 2026 (CLAUDE.md) and 16 lost dates in August and September.
2. **`creator_type` reflects the author's enrollment today.** It may differ from their enrollment when they wrote the note.
3. **`apiEarnedIn` as an AI marker is unconfirmed.** X has not documented it as such.
4. **AI writers may be limited to certain languages.** X's note-writing API pilot started with selected languages. Any language by `creator_type` comparison is confounded by design.

### 2.4 One metric registry for the agent and the app

The agent (Deliverable 3) and the app (Deliverable 4) answer the same questions. They should share one file, `metrics.yaml`, that defines each metric once: its SQL, typed parameters, chart hints, and caveats. This avoids two definitions of "CRH rate" drifting apart. Tala owns it.

---

## 3. Deliverable 1: Language classification

**Owner:** Wild Guevara. **Output:** Python code plus `note_language.parquet`.

### 3.1 The problem

Label the language of each Community Note. Then answer a second question: can we tell where a note comes from?

### 3.2 What the professor's snippet gets right and wrong

The snippet is a good baseline. It is seeded, so results repeat, and it handles errors. It has seven problems at our scale:

| Problem | Why it matters | Fix |
| --- | --- | --- |
| No confidence score | `detect()` returns only a label. We cannot filter weak guesses. | Use `detect_langs()` and keep the top probability |
| URLs stay in the text | 99.9% of sampled notes contain a URL, averaging 2.2 per note. English words in URL slugs pull results toward English. | Strip URLs and @mentions first |
| HTML entities stay in | 15% of sampled notes contain `&amp;quot;` or similar | `html.unescape()` first |
| Length check runs on raw text | A link-only note passes the 10-character check | Check length after cleaning |
| `"unknown"` label | Not a standard code. It mixes "too short" with "detector failed". | Use `und`, plus a `reason` column |
| Old library | langdetect was last released in 2021. It covers 55 languages and confuses close pairs (pt/es, id/ms, hr/sr/bs). | Keep it as a baseline only |
| Month-by-month DataFrame | One note can appear in several months with different text | Classify each unique (`note_id`, `summary_md5`) once |

### 3.3 Recommended approach

1. **Clean.** Decode entities, remove URLs and @mentions, collapse whitespace.
2. **Main detector: lingua-py**, high-accuracy mode, 75 languages. It is the most accurate library on short text in its own published benchmarks. It returns real confidence scores and installs with `pip`. It processes about 225k texts in 21 seconds multi-threaded. **It needs Python 3.12 or newer.**
3. **Cross-check: fastText `lid.176`.** It covers 176 languages, so it catches languages lingua lacks. The `fasttext` package breaks with numpy 2. Use `fasttext-numpy2` or pin `numpy<2`.
4. **Baseline: the professor's langdetect**, with the cleaning added. We report how often it agrees with the other two.
5. **Combine:**
   - Both main detectors agree: use that label, `is_reliable = TRUE`.
   - They disagree, but lingua's confidence clears a threshold: use lingua, `is_reliable = FALSE`.
   - fastText returns a language lingua does not support: use fastText.
   - Otherwise: `und`.
   - We set the threshold from the gold set (3.5).
6. **Deduplicate texts** before the full run. Then the full corpus takes minutes for lingua and fastText. langdetect takes a few hours.

We considered and rejected the following detectors:

- **CLD3:** no Mac arm64 builds, last release 2020.
- **OpenLID:** GPL license.
- **GlotLID:** a 1.7 GB model aimed at rare languages.
- **LLMs:** cost and rate limits for no accuracy gain on this task.

### 3.4 The location question

**The data has no location fields.** We checked all five source files and X's field documentation. The `modelingGroup` columns are rater clusters for scoring, not geography. The original post is not in the dataset.

What we can measure honestly:

| Signal | What it measures | Effort | Recommendation |
| --- | --- | --- | --- |
| Note language | The language of the text | Included | Report as language only |
| Country codes of cited links (`source_cctlds`) | Where cited sources are published (`.uk`, `.jp`, `.br`) | 0.5 day | Optional, cheap |
| Places named in the text (`mentioned_countries`) | What place the note is about | 2 to 3 days, plus its own validation | Optional, only if the PI needs it |

**Claims researchers must not make:** "notes from Brazil", "authors located in", "usage by country", "Portuguese notes come from Brazil".

**Claims they can make:** "notes written in Portuguese", "notes mentioning Brazil", "notes citing `.br` sources".

We recommend treating location as optional and confirming with the PI.

### 3.5 Validation

1. **Pilot.** Run all three detectors on 50,000 random notes from the full corpus. This shows the real language mix.
2. **Gold set.** Label about 800 notes:
   - 300 random notes, for an unbiased accuracy estimate.
   - 500 targeted notes: at least 20 per top language, 100 where detectors disagree, 50 short texts, and 50 from confusable pairs. Balance AI and Human authors and cover every year.
3. **Labeling.** RAs label in a Google Sheet without seeing the detectors' answers. Columns: `note_id`, `clean_text`, `rater`, `lang_gold`, `is_mixed`, `lang_secondary`, `sure/unsure`, `comment`.
4. **Agreement check.** Both RAs label the same 150 notes first. If Cohen's kappa is below 0.8, fix the guide before continuing.
5. **Metrics.**
   - Precision, recall, and F1 per language, plus macro-F1.
   - Confusion matrices for the close pairs.
   - Agreement between each pair of detectors.
   - The share of notes labeled `und`.

To save RA time, combine this gold set with the topic gold set (4.5). RAs label language and topic on the same sheet in one pass.

### 3.6 Output

`note_language.parquet`, one row per unique (`note_id`, `summary_md5`):

| Column | Content |
| --- | --- |
| `note_id`, `summary_md5` | Keys (2.2) |
| `lang`, `lang_confidence`, `is_reliable`, `reason` | Final answer. `reason` is one of `agree`, `lingua_conf`, `fasttext_only`, `too_short`, `disagree_low_conf` |
| `lang_lingua`, `conf_lingua`, `lang_fasttext`, `conf_fasttext`, `lang_langdetect`, `conf_langdetect` | Each detector's answer |
| `text_len_clean`, `n_urls` | Text features |
| `detector_versions`, `run_id`, `classified_at` | Provenance |
| `source_cctlds`, `mentioned_countries` | Optional location columns |

Language codes are ISO 639-1 where one exists, otherwise ISO 639-3. We do not split pt-BR from pt-PT, since the detectors cannot tell them apart reliably.

The code lives in a new `classification/language/` folder with its own `requirements.txt`. It stays separate from the loader, which keeps its three packages.

### 3.7 Steps and effort

| # | Step | Effort | Depends on |
| --- | --- | --- | --- |
| 1 | Build the corpus Parquet (Path B, `local/build_corpus.py`, done 2026-11-07) | Done | None |
| 2 | Python 3.12 environment, install lingua, fastText, langdetect, pyarrow | 2 to 4 hours | None |
| 3 | Cleaning function with about 30 test cases | 0.5 day | 2 |
| 4 | Detector wrappers, code normalization, combine rule, batch run | 1 day | 3 |
| 5 | Pilot on 50k notes, review the mix | 0.5 day | 1, 4 |
| 6 | Build the combined gold sheet and labeling guide | 0.5 day | 5 |
| 7 | RA labeling and agreement check | about 15 RA hours, 1 week elapsed | 6 |
| 8 | Evaluate, set the threshold | 1 day | 7 |
| 9 | Full run, write Parquet | 0.5 day | 8 |
| 10 | README section and data dictionary | 0.5 day | 9 |
| | **Total** | **about 5 to 6 engineering days, plus 1 week of labeling** | |

### 3.8 Risks and open questions

**Risks:**

- lingua does not run on Python 3.11.
- fastText is unmaintained.
- RAs cannot judge languages they do not read.
- The detectors support different language sets (55, 75, and 176).

**Open questions:**

1. Classify every version of a note's text, or only the current one? We recommend current only, with `summary_md5` stored so later versions can be added.
2. Is location in scope, and are "place mentioned" and "country of cited source" acceptable stand-ins?
3. Which languages can the RAs read?
4. Does the PI want monthly cuts? If so, "month" should mean the note's creation month.

---

## 4. Deliverable 2: Topic classification

**Owner:** Wild Guevara. **Output:** a trained classifier, `note_topics.parquet`, and a `dim_topic` reference table.

### 4.1 The problem

Assign each note to one of a small set of topics, so researchers can compare topic mix across AI and Human notes and over time. X publishes no topic field. X does run an internal topic model in its open-source scorer (`scoring/src/scoring/topic_model.py`), but it covers only five topics and its output is not released.

We classify the note text. The original post is not in the dataset. This is a weaker signal than the post itself, so we also derive a post-level topic per `tweet_id` from all notes on that post.

### 4.2 Proposed taxonomy (v2)

Fewer labels give better agreement between coders. One recent study with 42 categories reached a Fleiss kappa of only 0.43. We propose 11 topics plus two fallback codes. Each topic maps to the three closest published studies, so our results stay comparable.

| # | Code | Covers | Maps to |
| --- | --- | --- | --- |
| 1 | `politics_government` | Elections, policy, immigration policy | Chuai Politics, Li & Bakker Politics, Bertani Politics |
| 2 | `war_geopolitics` | Wars and international conflict. Subcodes: `ukraine_russia`, `israel_gaza_mideast`, `iran`, `south_asia`, `other` | Li & Bakker Geopolitics, Bertani War, X UkraineConflict and GazaConflict |
| 3 | `health_medicine` | Health, medicine, vaccines | All three |
| 4 | `science_environment` | Climate, space, natural science | Chuai Science |
| 5 | `technology_ai` | Tech companies, AI, software | Li & Bakker Sci & Tech |
| 6 | `economy_finance` | Markets, prices, companies, crypto as investment | Chuai Economy, Li & Bakker Economy |
| 7 | `crime_safety_disasters` | Crime, courts, attacks, accidents, disasters | Bertani Crime/legal |
| 8 | `society_culture_religion` | Identity, gender, race, religion, history | Li & Bakker Social/Cultural |
| 9 | `entertainment_celebrity` | Celebrities, film, music, influencers, viral content | Li & Bakker Celebrity/Viral |
| 10 | `sports` | Sports | Li & Bakker Sports, X MessiRonaldo |
| 11 | `scams_spam_ads` | Fraud, giveaways, gambling, spam | X Scams, Bertani Crypto & scams |
| 12 | `other` | A clear topic that is not on the list | |
| 13 | `unclear` | The text cannot support a topic ("note not needed", link only, too short) | |

Two yes/no flags sit outside the list, because they cut across topics:

- `synthetic_or_manipulated_media` (a deepfake about an election is politics and synthetic media). Cross-check against `misleading_manipulated_media` and `is_media_note`.
- `conspiracy_pseudoscience`, for comparability with Li & Bakker.

Each note gets one primary topic and an optional secondary topic. Headline numbers use the primary topic only.

The PI signs off on the taxonomy before any labeling starts. It replaces the 15-label draft in the September PRD-TDD. That draft had separate `immigration`, `religion`, and `media_journalism` labels, which this version folds in or drops.

### 4.3 Two tracks, one classifier

The user asked for both a non-LLM and an LLM approach. Both tracks train the **same final model**: multilingual sentence embeddings (`multilingual-e5-base`) fed into logistic regression. This model runs free on a laptop or Colab and labels the whole corpus in one to two hours on a Colab GPU. It is frozen and fully reproducible.

The tracks differ only in **where the training labels come from**. Both are scored on the same RA gold set, so the comparison is fair.

#### Track A: non-LLM

1. **Discover.** Run BERTopic with multilingual embeddings on a sample of about 200,000 notes. Read the clusters. Look for topics the taxonomy misses. This is a check on the taxonomy, not the classifier. BERTopic clusters tend to form around single events or single languages.
2. **Seed.** Write keyword lexicons per topic in several languages. This mirrors X's own method: keyword seeds, then a TF-IDF and logistic regression model.
3. **Weak labels.** Notes that match one topic's keywords strongly become training examples. Ambiguous matches are dropped.
4. **Train** the shared classifier on the weak labels.
5. **Baseline.** Run zero-shot NLI (`mDeBERTa-v3-base-xnli-multilingual`) on the gold set only. Both tracks must beat it.

#### Track B: LLM-assisted, at no extra cost

1. **Label a training sample with Claude Code.** Use headless mode (`claude -p`) under the existing subscription. Send 50 to 100 notes per prompt with the codebook, and ask for JSON keyed by `note_id`. Target 5,000 to 10,000 labeled notes.
2. **Stay inside plan limits.** Spread the work over several sessions. A subscription cannot label all 3 million notes, and we do not try.
3. **Handle refusals.** Some notes describe violence or abuse. Log refusals as `unclear`.
4. **Check packing.** On the dev set, confirm that answers for packed prompts match single-note prompts. This catches labels landing on the wrong note.
5. **Train** the shared classifier on the Claude labels.

Paid batch labeling of the full corpus would cost roughly $60 to $270 at current list prices. It stays a future option if budget appears.

**Expected result:** Track B usually produces cleaner training labels and a higher score. Track A has no external dependency and no refusals. The gold set decides. If they score within a few points, Track A is the simpler story for a paper.

### 4.4 Compute plan

| Task | Where | Runtime |
| --- | --- | --- |
| Sampling, gold set, keyword seeds, logistic regression | Laptop | Minutes |
| BERTopic on a 200k sample | Colab GPU | 1 to 2 hours |
| Embedding the full corpus | Colab GPU | 1 to 2 hours (save to Drive every chunk, since sessions disconnect) |
| Claude labeling of 5k to 10k notes | Laptop, Claude Code | A few sessions over 2 to 3 days |
| Zero-shot NLI on the gold set only | Colab GPU | Under 1 hour |

### 4.5 Validation

- **Pilot.** Both RAs label the same 150 notes. Revise the codebook if kappa is below 0.6. Aim for 0.70 or higher. (Chuai et al. reached 0.711 with five classes.)
- **Gold set.** About 1,000 notes, split 200 for development and 800 for the final test. It is the same sheet as the language gold set (3.5).
  - **Stratify:** by `creator_type` (oversample AI), by language, by year (2021 to 2026), and by `classification`.
  - **Coverage:** at least 40 examples per topic.
  - **Double-labeling:** 300 notes get two labels. The PhD student settles disagreements.
- **Metrics:**
  - Macro-F1 as the headline, with per-topic precision, recall, and F1 and a confusion matrix.
  - **Report F1 separately for AI and Human notes.** If the model is worse on one group, the AI vs Human topic comparison is biased.
  - Report F1 per language.
- **Gate for the full run:** test macro-F1 of 0.75 or higher. AI vs Human F1 gap of 5 points or less.
- **Published shares** should be corrected for misclassification using the gold set's confusion matrix. Raw counts are not enough.
- **Policy for `other`:** if it exceeds 10% in the pilot, look for a missing topic.

### 4.6 Output

`note_topics.parquet`:

| Column | Type | Notes |
| --- | --- | --- |
| `note_id` | string or Int64 | Never float (2.2) |
| `summary_md5` | string | Text that was classified |
| `topic`, `topic_confidence` | string, float | Primary topic |
| `secondary_topic`, `secondary_confidence` | string, float, nullable | |
| `subtopic` | string, nullable | `war_geopolitics` subcodes |
| `flag_synthetic_media`, `flag_conspiracy` | bool | |
| `label_source` | string | `track_a`, `track_b`, or `human_gold` |
| `model_version`, `taxonomy_version`, `labeled_at` | string, string, timestamp | Provenance |

Plus `dim_topic.parquet` (`topic_code`, `name`, `definition`, `taxonomy_version`) and an optional `tweet_topics.parquet` with the post-level topic.

The code lives in `classification/topic/`, next to the language code.

### 4.7 Steps and effort

| # | Step | Who | Effort | Depends on |
| --- | --- | --- | --- | --- |
| 1 | Codebook v2 with definitions, edge cases, examples | Wild, PhD student | 1 to 2 days | None |
| 2 | PI sign-off on taxonomy | PI | 1 meeting | 1 |
| 3 | BERTopic discovery on a 200k sample | Wild | 1 to 2 days | Path B corpus |
| 4 | Pilot double-labeling of 150 notes, kappa, revise | RAs | about 3 hours each | 2 |
| 5 | Combined gold set labeling (language and topic) | RAs, PhD student | about 10 hours each | 4, language pilot |
| 6 | Track A: keyword seeds, weak labels, train | Wild | 2 days | 3 |
| 7 | Track B: Claude labeling of 5k to 10k notes, train | Wild | 2 to 3 days elapsed | 2 |
| 8 | Score both tracks and the NLI baseline on the test split | Wild | 1 day | 5, 6, 7 |
| 9 | Full corpus run with the winning model, QA of topic shares | Wild | 1 day | 8 |
| 10 | README, data dictionary, rerun notebook for RAs | Wild | 1 day | 9 |
| | **Total** | | **about 10 to 12 engineering days** | |

### 4.8 Risks and open questions

**Risks:**

- RAs may not agree on the taxonomy.
- Note text is a weaker topic signal than the post.
- The model may treat AI and Human notes differently. This is a real risk when a model classifies text another model wrote.
- Topics are heavily imbalanced. Politics and war dominate the sample.
- Topics drift: COVID in 2021, Iran in 2026.
- Claude Code usage limits may slow Track B.
- Colab disconnects.

**Open questions for the PI:**

1. Who signs off on the taxonomy, and by when?
2. One label per note, or primary plus secondary?
3. Unit of analysis for AI vs Human: the note, the post, or both?
4. Must results map to a specific prior study's scheme?
5. All years 2021 to 2026, or recent years first?

---

## 5. Deliverable 3: Agent methodology document

**Owner:** Tala Abuzeid. **Output:** a markdown document (proposed path `Documents/Agent_Methodology.md`).

### 5.1 The problem

Researchers want to ask questions in plain language and get correct numbers. None of them write SQL. The deliverable is a document that explains:

- how to build the agent
- the tech stack
- how it would run on GCP
- what must be in place first

### 5.2 Core design: semantic layer, no text-to-SQL

The September plan made a binding decision, and our research supports keeping it. The agent never writes SQL. It picks a metric from a fixed catalog and fills typed parameters. The service runs the pre-written, tested SQL.

This matters for research. Every number traces to one reviewed query. Wrong joins and invented columns cannot happen. Several managed products, including BigQuery's Conversational Analytics API, generate SQL with a model. They conflict with this decision.

### 5.3 Metric catalog (first 15)

These come from the stakeholders' stated questions and the Gold schema.

| # | `metric_id` | For | Key parameters |
| --- | --- | --- | --- |
| 1 | `notes_created_by_creator_type` | PI | dates, grain, creator_type |
| 2 | `note_status_mix_by_creator_type` | PI | dates, creator_type |
| 3 | `publication_funnel` | PI | dates, creator_type, language |
| 4 | `crh_rate_over_time` | PI | dates, grain, creator_type |
| 5 | `time_to_first_outcome` | PI, Co-PI | dates, creator_type, outcome |
| 6 | `rating_helpfulness_by_creator_type` | PI | rating dates, creator_type |
| 7 | `notes_by_language` | PI, RAs | dates, creator_type, top_n (needs Deliverable 1) |
| 8 | `topic_mix_before_after` | PI | cutoff date, creator_type (needs Deliverable 2) |
| 9 | `top_tweets_by_note_volume` | Co-PI | dates, top_n |
| 10 | `first_note_vs_later_outcomes` | Co-PI | dates, max position, min notes per tweet |
| 11 | `tweet_note_timeline` | Co-PI | tweet_id |
| 12 | `enrollment_state_distribution` | PhD | as-of date |
| 13 | `enrollment_transitions` | PhD | dates, grain, from_state, to_state |
| 14 | `new_user_time_to_earn_in` | PhD | cohort grain, dates |
| 15 | `data_freshness` | Everyone | none (attached to every answer) |

Metric 13 needs `LAG()` over `dim_users` versions. The current `v_rater_lifecycle` view has no `from_state`. It should return both the observed date (`valid_from`) and X's own timestamp (`last_state_changed_at`), since the PhD student needs exact dates.

### 5.4 Methodology the document should cover

- **Registry.** Each metric in `metrics.yaml` has:
  - an id, a plain-English description, and example questions
  - typed parameters with defaults and allowed values
  - BigQuery-dialect SQL
  - output columns with chart roles
  - caveats, a byte cap, and test cases
- **Safe SQL.** Values pass only as bound query parameters (`@name`). Choices that change SQL structure, like grain, select from fixed SQL variants. String templating is never used.
- **Tool loop.** One strict tool per metric, generated from the registry, plus `get_data_freshness`, `list_metrics`, and `report_unanswerable`. A cap of four metric calls per question.
- **Grounding.** Every answer shows the metric, the resolved parameters (including defaults it applied), the SQL, the data-through date, and the caveats. The model may only state numbers that appear in results.
- **Clarify or default.** If a required parameter has no default, ask. If it has one, use it and say so.
- **Refusals.** The agent refuses free-form SQL, identifying individuals, causal claims, predictions, and dates outside coverage. Unmatched questions get logged, so the catalog can grow.
- **Evaluation.** 40 to 60 questions written by the researchers in their own words, plus about 20% out-of-scope questions. Score metric choice, parameters, and refusals. Target 90% correct routing before release. Rerun on every catalog or model change.

### 5.5 Tech stack

| Layer | Now (local) | Later (GCP) |
| --- | --- | --- |
| Metric registry, validation, eval set | Same files | Same files |
| Query backend | DuckDB over the Path A Parquet export | BigQuery `gold` dataset |
| SQL dialect | BigQuery SQL transpiled to DuckDB with `sqlglot` | Native |
| Model | Claude through the Anthropic Python SDK | Same SDK, or Claude on Vertex AI |
| Service | FastAPI on a laptop | Cloud Run behind IAP |
| Logs | JSONL file | Cloud Logging |
| Cost guard | Row cap and timeout | `maximumBytesBilled`, quotas, budget |

Every metric must return the same rows on DuckDB and BigQuery against `gold_mock`. That test catches transpile errors.

**Why this stack:** it uses Python, which the team already uses. Adding a metric means editing YAML and adding a test. Swapping backends is one setting.

**Options considered:**

- **MCP Toolbox for Databases:** good BigQuery support, but it has no DuckDB source and it ships text-to-SQL tools that must stay off. It is an optional later layer.
- **Google ADK and Agent Engine:** more framework than a short tool loop needs.
- **LangGraph:** adds nothing for a short tool loop.
- **Claude Agent SDK:** built for coding agents, so it is a poor fit.

### 5.6 A zero-cost path that fits our budget

The React chat panel needs a model API at runtime. At team scale that is a few dollars a month, but we have no API budget today. Two steps keep the work moving:

1. **Build the registry as a local MCP server.** Researchers with Claude Code or Claude Desktop can connect to it and ask questions under their own subscriptions. The metric code is the same code the API will use later.
2. **Use recorded transcripts in the wireframe.** The React prototype replays scripted agent answers (Section 6). It needs no live model.

The document should list "an Anthropic API key or Claude on Vertex AI, with a small monthly budget" as a requirement for the live chat panel.

### 5.7 Adding it to GCP (target state)

- **Hosting:** Cloud Run service in `us-central1`, next to BigQuery. Min instances 0, max 3. Behind Identity-Aware Proxy (IAP), open only to the five to seven named team accounts.
- **Service account:**
  - `roles/bigquery.dataViewer` on the `gold` dataset only, plus `roles/bigquery.jobUser` on the project.
  - No access to bronze or silver. No write access.
- **Secrets:** the API key in Secret Manager, or no key at all with Claude on Vertex AI.
- **Cost guards:**
  - A byte cap per metric.
  - Daily query quotas per user.
  - A billing budget with alerts.
  - A materialized current-status table, so no metric scans the 458.8M-row snapshot fact through `v_current_note_status` (`sql/05_gold_views.sql:5-11`).
- **Resources to re-provision:**
  - APIs: Cloud Run, IAP, Secret Manager, Artifact Registry, Cloud Build. Add Vertex AI if used.
  - The service account and its bindings.
  - The IAP OAuth consent screen.
  - The budget and quotas.
- **Open question:** a read-only serving API is not ETL. It schedules nothing and writes nothing. But Cloud Functions gen2 runs on Cloud Run, so if the restriction is about the platform or billing, it may block this too. The GCP owner must decide.

### 5.8 API contract for the React chat panel

`POST /api/agent/chat` with `{conversation_id, message, ui_context: {active_view, filters}}`. It streams Server-Sent Events:

| Event | Payload |
| --- | --- |
| `status` | `{phase: selecting_metric or running_query}` |
| `tool_call` | `{metric_id, params}` |
| `result` | `{metric_id, label, params_resolved, defaults_applied, sql, backend, bytes_processed, data_through, columns, rows, chart, caveats}` |
| `text` | `{delta}` for the written summary |
| `clarify` | `{question, options}` |
| `unanswerable` | `{reason, closest_metrics}` |
| `error`, `done` | Error details; token usage and latency |

The app's own views call `GET /api/metrics` and `POST /api/query {metric_id, params}`. They render with the same chart component as agent results.

### 5.9 Outline for the document

1. Purpose and scope
2. Design principle: semantic layer, no text-to-SQL
3. Research use cases and metric catalog
4. Methodology: registry, parameters, SQL safety, tool loop, grounding, refusals
5. Evaluation
6. Tech stack and cost
7. Local prototype: export, DuckDB, `gold_mock` tests, MCP server
8. Adding it to GCP
9. Integration with the React app
10. Requirements checklist
11. Data caveats the agent must surface
12. Work plan, risks, open questions

### 5.10 Requirements checklist

- **Data:**
  - The Path A export and its manifest.
  - A materialized current-status table.
  - Frozen value lists for `enrollment_state` and similar fields, from one `SELECT DISTINCT`.
  - The classification tables from Deliverables 1 and 2.
- **Model access:** an Anthropic API key with a spend limit, or Claude on Vertex AI.
- **GCP, later:** the resources in 5.7 and the GCP owner's approval.
- **People:**
  - One builder with Python and SQL.
  - About two hours from each researcher to write eval questions and review metric definitions.
  - A runbook so RAs can add a metric.

### 5.11 Steps and effort

| Step | Effort |
| --- | --- |
| Write the methodology document | 3 to 4 days |
| Optional proof of concept: registry, DuckDB backend, 5 metrics, local MCP server | 4 to 5 days |
| Full build (all metrics, eval, FastAPI, chat integration, GCP deploy) | 25 to 32 days |

**For M4:** the document plus, if time allows, the proof of concept. The full build does not fit in November.

### 5.12 Risks and open questions

**Risks:**

- BigQuery access may vanish before the export. Export first.
- `sqlglot` transpile errors (caught by the dual-backend tests).
- Researchers may read today's `creator_type` as authorship-time.
- Users may expect free-form answers and feel limited by the catalog.

**Open questions:**

1. Is a read-only Cloud Run service allowed?
2. Who owns the GCP project and billing now?
3. Can participant-level metrics be shown? The September PRD-TDD says participant IDs stay out of the app (Section 15.1), but contributor scores need them.
4. Who approves new metrics?
5. Written summary with charts, or data only?

---

## 6. Deliverable 4: React app wireframe

**Owner:** Tala Abuzeid. **Output:** ASCII wireframes (proposed path `Documents/Wireframes.md`), then a clickable prototype in a new `app/` folder.

### 6.1 The problem, and a correction

The request asks for views "similar to the PBI views". **No Power BI dashboard was ever built.** The Phase 1 deliverable lists six planned pages and states that no Power BI work was completed (`deliverables/final-deliverable.md:316-339`). So "similar to PBI" means those six planned pages and the six Gold views behind them.

### 6.2 The Gold views and their defects

| View | Planned page | Defect to fix in the app's metrics |
| --- | --- | --- |
| `v_weekly_note_counts` | AI vs Human overview | Groups by Sunday-based `EXTRACT(WEEK)` and Monday-based `week_start` together, so weeks split into two rows (`sql/05_gold_views.sql:16-18`). Use `week_start` only. No language column. |
| `v_publication_funnel` | Publication funnel | Returns a single row, so it cannot filter by `creator_type` or date (`:27-39`). Replace with a funnel metric by creator_type. |
| `v_current_note_status` | Status KPIs | Full scan of 458.8M rows on every query (`:5-11`) |
| `v_rater_lifecycle` | Rater lifecycle | No `from_state`. Every user's first version starts 2026-01-01, which shows a false spike that day (`:42-54`). |
| `v_top_tweets_by_notes` | Top tweets | No date column, so the planned date filter cannot work (`:57-66`) |
| `v_contributor_score_panel` | Contributor scores | Joins the author's current enrollment, not the enrollment on the rating date (`:69-83`) |
| `pipeline_log` | Pipeline health | Static now. Becomes a Data coverage page. |

### 6.3 Screens

| # | Screen | For | Main content |
| --- | --- | --- | --- |
| 1 | Overview | PI | KPIs (total notes, % AI, CRH rate by type). Notes per day by creator_type. Status by creator_type. Mini funnel. |
| 2 | AI vs Human quality | PI | CRH rate by creator_type. Time to first outcome. Helpfulness reasons. |
| 3 | Publication funnel | PI | Written, rated, CRH, CRNH, NMR, side by side for AI and Human |
| 4 | Language & Topics | PI, RAs | Language bars. Topic by creator_type heatmap. Empty state until Deliverables 1 and 2 land. |
| 5 | Note relationships | Co-PI | Top tweets table. Notes per tweet. First note vs later notes. Tweet timeline. |
| 6 | Rater lifecycle | PhD | Transition matrix. Promotions and demotions. Participant lookup (pending the privacy decision). |
| 7 | Contributor scores | PI, PhD | Daily helpful ratings per author, with enrollment change markers |
| 8 | Note explorer | All | Search by note or tweet ID. Detail page with text, version history, status history. |
| 9 | Data coverage | RAs | Calendar of loaded and missing dates. Export manifest. |
| 10 | Ask | All | Full-page agent chat |

**On every screen:**

- A top bar with a **data-source badge** ("Static export, 1-week sample, data through 2026-07-20").
- Global filters synced to the URL, so any view is a shareable link.
- CSV export and a "show query" toggle on every chart.
- An **Ask** button that opens the agent drawer with the current screen and filters as context.

Each agent result has an "Open as view" button. The agent and the app share one catalog, so a `{metric_id, params}` answer maps straight to a screen.

### 6.4 What a one-week export can show

| Screen | From the week export? | Limit |
| --- | --- | --- |
| Overview, AI vs Human, Funnel | Yes | Daily over seven days. Funnel covers the week's cohort. |
| Language & Topics | Yes, once labels exist | Week cohort only. No before/after. |
| Note relationships | Yes | Tweets whose notes fall in the week |
| Rater lifecycle | Partly | Transitions seen that week, plus current state of cohort users |
| Contributor scores | Partly | Cohort authors only |
| Note explorer | Yes for cohort notes | Status history limited to the week |
| Data coverage | Yes | From `pipeline_log` and the manifest |

Screens the export cannot fully serve show a clear **"Not in this export"** state. They never show an empty or misleading chart.

### 6.5 Architecture: one API contract, three backends

```
React app  ->  /api/metrics   /api/query {metric_id, params}   /api/agent/chat (SSE)
                  (same contract in every mode)

Mode 1, prototype:  Mock Service Worker in the browser serves JSON fixtures. No server.
Mode 2, near term:  FastAPI on a laptop, DuckDB over the exported Parquet files.
Mode 3, target:     FastAPI on Cloud Run behind IAP, BigQuery with a read-only service account.
```

The browser never holds credentials. Moving between modes changes one setting (`DATA_BACKEND=static|duckdb|bigquery`). The front end does not change.

The data is a frozen snapshot, so caching is simple: results never go stale. Cache them by metric, parameters, and export ID.

### 6.6 Why this is more reliable than Power BI

This compares against the planned Power BI design, since none was built.

1. **Credentials.** Power BI's BigQuery connector ties refresh to one person's Google login. When the token expires or the person leaves, refresh breaks. The React app uses a service account the team controls.
2. **Refresh cost.** Refreshing the heavy views rescans hundreds of millions of rows every time. DirectQuery bills a query on every slicer click.
3. **Identity and licensing.** Sharing Power BI needs Microsoft accounts and per-viewer licenses. The team already uses Google accounts.
4. **Platform.** Power BI Desktop runs only on Windows. The team works on macOS.
5. **One definition.** DAX measures would duplicate the SQL, and the agent cannot use DAX. Here one registry serves the app and the agent.
6. **Agent chat.** Power BI has no place to embed our agent.

**Caveat:** with a static snapshot, Power BI in Import mode would also be stable. The strongest arguments are points 1, 3, 5, and 6.

### 6.7 Front-end stack

- **Vite, React, TypeScript.**
- **TanStack Query** for data fetching and caching.
- **React Router**, with filters in the URL.
- **Recharts** for most charts. ECharts only for the Sankey and calendar views.
- **MUI**, including its data grid and date pickers.
- **Mock Service Worker** for the prototype fixtures.

The key component is a catalog-driven `<MetricPanel metricId params />`. It reads chart hints from `metrics.yaml` and renders the chart, table, CSV button, and query disclosure. Adding a chart then means adding YAML, not writing React. That keeps the app within reach of the RAs.

### 6.8 Wireframe format

1. **ASCII wireframes in markdown first.** They are cheap, live in the repo, and the team can review them in one sitting.
2. **Then a clickable prototype on fixtures.** Non-engineers give far better feedback on something they can click, and the prototype becomes the real app shell.

**Fixture sources, best first:**

1. Default-parameter results from the week export.
2. Aggregates from the public files (Path B).
3. `gold_mock` for the version-history demos (10 notes, 7 users, one versioned note, one deleted note).

The agent chat uses recorded transcripts for the suggested prompts.

Skip Figma. Nobody on the team maintains it.

**Wireframe A: Overview with the agent drawer open**

```
+---------------------------------------------------------------------------------------------+
| Community Notes Research   [Source: static export, 1-week sample, thru 2026-07-20]  [Ask]   |
+-----------+---------------------------------------------------------------------------------+
| Overview  | Dates [2026-07-14 to 2026-07-20]  Creator [AI|Human]  Lang [all]  Topic [all]   |
| AI vs Hum |  Status [all]                                         [Reset] [Copy link]       |
| Funnel    +-----------------------------------------------------+---------------------------+
| Lang/Topic| [Total notes] [% AI] [CRH rate AI / Human]          | ASK                   [x] |
| Relations |-----------------------------------------------------| Context: Overview, week   |
| Raters    | Notes per day, AI vs Human        [CSV] [Query]     |---------------------------|
| Contrib.  |   |      __/\__        __ Human                     | You: Did AI share change  |
| Notes     |   |  ___/      \___/   -- AI                        |   during the week?        |
| Coverage  |   +--------------------------- day                  | Agent: AI share went from |
| --------- |-----------------------------------------------------|   x% to y%...             |
| Ask       | Status by creator type       | Mini funnel          |   [line chart]            |
|           |  AI    [CRH|CRNH|NMR=====]   | Written              |   > Metric used: ...      |
|           |  Human [CRH|CRNH|NMR=====]   | Rated                |   [Open as view] [CSV]    |
|           |                              | CRH                  | [Ask about this chart...] |
+-----------+------------------------------+----------------------+---------------------------+
```

**Wireframe B: Note detail with version history**

```
+---------------------------------------------------------------------------------------------+
| < Notes   Note 1007 on Tweet 18...42   Author type: AI (current enrollment)                 |
+---------------------------------------------------------------------------------------------+
| Text (current version v2): "The image is from 2019 ..."                                     |
| Language: en (reliable)   Topic: war_geopolitics / ukraine_russia   Media note: no          |
+---------------------------------------------+-----------------------------------------------+
| Version history                             | Scoring status over time                      |
| v1  2026-07-14 to 2026-07-17  text changed  | NMR ---+                                      |
| v2  2026-07-17 to current     [diff v1|v2]  |        +--- CRH -----------                   |
|                                             | First non-NMR: 2026-07-15 (CRH)               |
+---------------------------------------------+-----------------------------------------------+
| Ratings in window: 412   Helpful 61%   Top reasons: [good sources] [unique context]  [CSV]  |
| Other notes on this tweet: #1 this note (CRH)   #2 Human, NMR   #3 AI, CRNH                 |
+---------------------------------------------------------------------------------------------+
```

**Wireframe C: Ask page**

```
+---------------------------------------------------------------------------------------------+
| Ask    History: [Rater promotions] [AI share by language]   [+ New]                         |
+---------------------------------------------------------------------------------------------+
| Try:  PI "CRH rate for AI vs Human notes"   Co-PI "Top 20 tweets by note count"             |
|       PhD "How many raters were promoted?"  RA "Which dates are missing?"                   |
|---------------------------------------------------------------------------------------------|
| You: How many raters got promoted?                                                          |
| Agent: Do you mean newUser to earnedIn only, or any upward move?  [newUser->earnedIn] [Any] |
| You: [newUser->earnedIn]                                                                    |
| Agent: 2,104 raters moved from newUser to earnedIn during the week...                       |
|   [bar chart]   [table]                                                                     |
|   > How I got this: metric enrollment_transitions, params {from: newUser, to: earnedIn,     |
|     start: 2026-07-14, end: 2026-07-20}, source: DuckDB, static export   [SQL]              |
|   ! This counts only changes observed in the 1-week sample.                                 |
|   [Open as view] [CSV] [Copy link] [thumbs up/down]                                         |
|---------------------------------------------------------------------------------------------|
| [ Ask a question about the data...                                              ] [Send]    |
+---------------------------------------------------------------------------------------------+
```

The numbers in these wireframes are placeholders.

### 6.9 Agent chat panel behavior

- **Message list** with history kept in the browser and a new-chat button.
- **Streaming** over Server-Sent Events, using the contract in 5.8.
- **"How I got this"** disclosure, collapsed by default: metric, parameters, source, and SQL.
- **Results render through `<MetricPanel>`,** so agent charts match screen charts.
- **Clarifying questions** appear as buttons.
- **Catalog misses** show "I can answer these instead" suggestions.
- **Suggested prompts per stakeholder,** drawn from each metric's example questions.
- **Thumbs up and down,** logged for the agent's eval set.

### 6.10 Steps and effort

| # | Task | Effort | Depends on |
| --- | --- | --- | --- |
| 1 | Agree on the API contract with the agent work (5.8) | 1 to 2 days | Deliverable 3 |
| 2 | ASCII wireframes document, team review | 2 to 3 days | None |
| 3 | Fixtures from the week export, `gold_mock`, Path B aggregates | 1 to 2 days | Step 0 |
| 4 | App shell: routing, layout, URL filters, badge, drawer | 3 to 4 days | 1 |
| 5 | `<MetricPanel>` component | 2 to 3 days | 1 |
| 6 | Screens 1 to 3 and 5 to 9 on fixtures | 6 to 9 days | 3, 5 |
| 7 | Screen 4 with empty state, then real labels | 1 day, plus 1 day later | Deliverables 1 and 2 |
| 8 | Agent drawer and Ask page with recorded transcripts | 3 to 4 days | 1 |
| 9 | Walkthrough with PI, Co-PI, PhD student, then fixes | 2 to 3 days | 6, 8 |
| | **Total** | **about 4 weeks** | |

Mode 2 (FastAPI and DuckDB) adds about one week. Mode 3 (Cloud Run and BigQuery) is later work.

### 6.11 Risks and open questions

**Risks:**

- The planned page filters do not exist in the current views. New metrics fix this, but they must be in the export.
- Classification labels may not exist at review time.
- The agent API contract is not yet agreed.
- RAs know Python, not TypeScript. `<MetricPanel>` reduces how often anyone needs to touch React.

**Open questions:**

1. Can participant IDs appear in the app (screens 6 and 7)?
2. Which week, or which weeks, does the PI want in the export?
3. Who maintains `metrics.yaml`?

---

## 7. Dependencies and timeline

### 7.1 Critical path

```
Step 0 (done 2026-11-07: week rebuild and corpus from raw GCS)
   |
   +--> Language pilot --> combined gold set (RAs) --> language full run
   |                              |
   |                              +--> topic tracks A and B --> topic full run
   |                                                                |
   |                                                                v
   +--> Wireframes and app shell (start now) ----------> Language & Topics screen
   |
   +--> Agent document (start now) ---> optional MCP proof of concept
```

The wireframes and the agent document can start today. They need only the schema and the catalog. Both classifiers depend on the Path B corpus, which is already built. The combined gold set is the one shared bottleneck, because it needs RA time.

### 7.2 Week by week

| Week | Wild Guevara | Tala Abuzeid | RAs, PhD, PI |
| --- | --- | --- | --- |
| Nov 9 to 13 | Step 0 is done (week rebuild and corpus). Language code, cleaning, pilot. Codebook v2 draft. | API contract. ASCII wireframes. Agent document sections 1 to 4. | PI signs off on taxonomy. RAs run the 150-note pilot. |
| Nov 16 to 20 | Language evaluation and full run. BERTopic. Track A seeds. Track B Claude labeling. | Wireframe review. App shell, `<MetricPanel>`. Agent document sections 5 to 12. | RAs label the combined gold set (about 1,000 notes). |
| Nov 23 to 27 (Thanksgiving) | Score both tracks. Pick the model. | Screens on fixtures. Agent drawer and Ask page. | Researchers write agent eval questions. |
| Nov 30 (M4) | Topic full run. READMEs. | Walkthrough with the team. Optional MCP proof of concept. | Review. |

**This schedule is tight.** The likeliest slip is the topic validation. It needs the full gold set, and labeling falls in the same weeks as the Thanksgiving break. If labeling slips, topic validation moves into the first week of December. The language deliverable and both of Tala's deliverables should still land by M4.

---

## 8. Decisions needed

### 8.1 From the PI

1. Sign off on the topic taxonomy (4.2).
2. Unit of analysis for AI vs Human topic comparisons: note, post, or both.
3. Is location in scope (3.4)?
4. Can participant IDs appear in the app?
5. Which week, or weeks, to export.
6. Classify every version of a note's text, or the current one only.
7. Which languages each RA can read.

### 8.2 From the GCP project owner

1. Resolved: BigQuery datasets were deleted on 2026-11-03. Will the raw bucket `gs://birdwatch_raw_data` stay, and for how long?
2. Is a read-only Cloud Run service allowed later?
3. Who owns billing?

### 8.3 Between Wild and Tala

1. The final shape of `metrics.yaml` and the chat API contract.
2. The column names and file paths of the language and topic tables, so the app and agent can join them.

---

## 9. Changes from the September PRD-TDD

`PRD-TDD_Phase2_Community_Notes_Platform.md` v1.1 recorded five binding decisions. This is where each stands.

| # | September decision | Status now |
| --- | --- | --- |
| 1 | Milestone 0 is pipeline recovery, and everything blocks on it | **Dropped.** No pipelines run. Step 0 is a data access check and a one-week export. |
| 2 | Reconstruct the sparse 2025 history the cumulative files support | **Dropped.** It needs Gold rebuilds. |
| 3 | Add `creator_type_at_authorship` as a new column | **Deferred.** It needs a Gold rebuild. The caveat in 2.3 applies until then. |
| 4 | Classification through a BigQuery ML remote model calling Gemini | **Replaced** by local models (Sections 3 and 4) |
| 5 | Agent uses a semantic layer of templated, parameterized queries. No text-to-SQL. | **Kept** (Section 5) |

The September document still describes the Phase 1 system and the target architecture correctly. Read it for background. Where the two conflict, this document wins.

---

## Appendix A: Sources

**Language detection**

- lingua-py: https://github.com/pemistahl/lingua-py
- langdetect: https://pypi.org/project/langdetect/
- fastText language identification: https://fasttext.cc/docs/en/language-identification.html
- fasttext-numpy2: https://pypi.org/project/fasttext-numpy2/
- GlotLID: https://github.com/cisnlp/GlotLID
- OpenLID: https://huggingface.co/laurievb/OpenLID
- Community Notes data documentation: https://github.com/twitter/communitynotes/blob/main/documentation/under-the-hood/download-data.md

**Topic classification**

- Chuai et al., 2024: https://arxiv.org/abs/2409.08781
- Bertani et al., 2025: https://arxiv.org/abs/2510.09585
- Li & Bakker, 2026: https://arxiv.org/abs/2604.02592
- X topic model: https://github.com/twitter/communitynotes/blob/main/scoring/src/scoring/topic_model.py
- BERTopic: https://maartengr.github.io/BERTopic/

**Agent**

- MCP Toolbox for Databases, BigQuery SQL tool: https://mcp-toolbox.dev/integrations/bigquery/tools/bigquery-sql/
- Claude on Vertex AI: https://docs.cloud.google.com/vertex-ai/generative-ai/docs/partner-models/claude/use-claude
- BigQuery Conversational Analytics API (rejected, text-to-SQL): https://cloud.google.com/blog/products/data-analytics/build-data-agents-with-conversational-analytics-api

## Appendix B: Repo references

- `CLAUDE.md`: design decisions, excluded dates, data state
- `sql/README.md`: column-level schema
- `sql/03_gold_dimensions.sql`, `sql/04_gold_facts.sql`: table definitions and partitioning
- `sql/05_gold_views.sql`: the six Gold views
- `sql/06_gold_mock.sql`: the mock dataset
- `sql/sample_queries.sql`: example research queries
- `deliverables/final-deliverable.md:316-339`: the planned Power BI pages
- `Documents/tmp/PRD-TDD_Phase2_Community_Notes_Platform.md`: the long September draft, with the earlier taxonomy and metric catalog
