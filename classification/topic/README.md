# Topic classification (Deliverable 2)

Gives each Community Note one of 11 topics, or `other`, or `unclear`. A small local model does the labeling, so it can run on the full corpus. No person needs to check the labels. Human review is a stretch goal.

**Status (2026-11-14):** built and run on the week of 2026-07-14 to 07-20. The model does not pass the quality gate yet (see "Scores" below). Treat the labels as a first version.

## Run it

```bash
.venv/bin/pip install -r classification/topic/requirements.txt
.venv/bin/python -m unittest discover -s classification/topic/tests

# Label the week with the selected model (default input: the week's note_text.parquet)
.venv/bin/python classification/topic/classify.py

# The full corpus (about 3 hours of embedding on an M4 Pro)
.venv/bin/python classification/topic/classify.py \
    --input exports/corpus_2026-11-04/notes_corpus.parquet
```

The input is any Parquet file with `note_id`, `summary_md5` and `summary`. The first run downloads the embedding model (`intfloat/multilingual-e5-base`, about 1 GB) from Hugging Face. Embeddings are cached in `topic_cache/` next to the input, so a rerun takes seconds.

Outputs go next to the input:

- `note_topics.parquet`: one row per (`note_id`, `summary_md5`).
- `dim_topic.parquet`: the topic reference table.
- `tweet_topics.parquet`: one topic per post, from the average of its notes.
- `note_topics_manifest.json`: versions, topic mix, checks and caveats.

## Rebuild the model from scratch

These steps need the Claude Code CLI and a subscription. They use no paid API.

```bash
T=classification/topic
L=exports/week_2026-07-14_2026-07-20/topic_labels

.venv/bin/python $T/sample.py                      # draw dev, test and training samples
.venv/bin/python $T/embed.py                       # embed the week and the corpus pool

# Dev loop: two models label the 200 dev notes. Fix the codebook, then freeze it.
.venv/bin/python $T/label_claude.py --sheet $L/eval_sheet.csv --where split=dev --model opus   --name dev_opus
.venv/bin/python $T/label_claude.py --sheet $L/eval_sheet.csv --where split=dev --model sonnet --name dev_sonnet
.venv/bin/python $T/label_claude.py --sheet $L/eval_sheet.csv --where split=dev --model fable  --name dev_adj \
    --adjudicate dev_opus dev_sonnet --batch-size 10

# Test labels: same three steps with split=test and the names test_opus, test_sonnet, test_adj.
# Then top up thin topics and repeat the three test steps (they label only the new rows).
.venv/bin/python $T/sample.py --topup

# Training labels, one pass
.venv/bin/python $T/label_claude.py --sheet $L/train_sheet.csv --model sonnet --name train_sonnet

.venv/bin/python $T/train.py --track a             # keyword weak labels
.venv/bin/python $T/train.py --track b             # Claude labels
.venv/bin/python $T/evaluate.py --nli              # score, pick the model, write topic_eval.json
.venv/bin/python $T/classify.py
```

`label_claude.py` stops when the subscription hits a usage limit. Rerun the same command and it resumes where it stopped.

## How it works

1. **Taxonomy.** `taxonomy.json` holds the 13 codes, their definitions, the war subtopics, the two flags and the rules for edge cases. The labeling prompt, the answer schema and `dim_topic.parquet` are all built from it. The version is `v2.1`. The PI has not reviewed it yet.
2. **Text.** The model reads the note with HTML entities decoded and URLs and @mentions removed (`classification/language/clean.py`). The Claude labelers read the note with URLs kept, because a `bbc.com/sport` link is evidence.
3. **Embeddings.** `multilingual-e5-base` turns each text into 768 numbers (`embed.py`). The model revision is pinned.
4. **Classifier.** Logistic regression on the embeddings (`model.py`). The weights are small numpy files in `models/`.
5. **Two tracks.** Both train the same classifier. Only the training labels differ.
   - **Track A** uses keyword seeds in five languages (`lexicons.json`, `weak_labels.py`). A note becomes a training example when one topic's keywords clearly win. X's own topic model works this way, and its seed terms are in the lexicon. No model is called at any point.
   - **Track B** uses 6,000 notes that Claude Sonnet labeled from the codebook (`label_claude.py`). Half come from the week and half from the 2021 to 2026 corpus.
6. **Rule.** A note with fewer than 10 clean characters is `unclear`, with `label_source = rule_too_short`.

Track B also trains three small extra models: the two flags and the war subtopic. Each one ships only if it reaches 0.70 in cross-validation. Otherwise its column stays NULL.

## Validation without people

- **Reference labels.** Claude Opus and Claude Sonnet label each dev and test note independently, in different orders. Claude Fable settles the notes where they disagree. Cohen's kappa between the two passes stands in for agreement between human coders.
- **Splits by post.** Notes on one post share a topic. No post that carries a dev or test note appears in any training set.
- **Scores.** Macro-F1 is the headline. `evaluate.py` also reports accuracy, scores per topic, scores by `creator_type` and by language group, bootstrap intervals, and the scores on notes where both labelers agreed.
- **Baselines.** Majority class, e5 zero-shot against the topic definitions, and mDeBERTa zero-shot NLI.
- **Gate.** Macro-F1 of 0.75 or more, an AI vs Human gap of 5 points or less, and a win over every baseline.
- **Label-free bias check.** On posts with two or more notes, `classify.py` counts how often two notes get the same topic. If the model read AI text differently, AI-Human pairs would agree less often than Human-Human pairs.
- **Packing check.** 100 dev notes are relabeled in batches of 5 and compared with their batch-of-50 labels. A plain rerun at batch 50 is the control.

The label sheets in `topic_labels/` are CSV files that RAs could relabel later. Git ignores `exports/`, so back them up.

## Scores on the week

Full numbers are in `exports/week_2026-07-14_2026-07-20/topic_labels/topic_eval.json` and in master doc section 4.9.

| | Macro-F1 | Accuracy |
| --- | --- | --- |
| Track B (selected) | 0.651 | 70.5% |
| Track A | 0.572 | 64.7% |
| e5 zero-shot baseline | 0.305 | 29.4% |
| NLI zero-shot baseline | 0.232 | 28.4% |
| One Claude pass against the reference | 0.92 to 0.94 | 93% to 96% |

The two labelers agreed on 89% of test notes (kappa 0.876). Track B misses the 0.75 gate. It also scores 7.4 points lower on AI notes than on Human notes, against a limit of 5. Sports is the strongest topic (F1 0.90). `other`, `technology_ai` and `economy_finance` are the weakest (F1 under 0.60).

The packing check missed its 90% target: 86% of notes kept their label between batches of 5 and batches of 50. A plain rerun at batch 50 kept 87%. So labels move about this much between any two runs, and packing adds nothing to it.

**The confidence score is honest, so a filter gives a clean subset:**

| Keep notes with `topic_confidence` of at least | Share of notes kept | Accuracy |
| --- | --- | --- |
| 0 (all) | 100% | 70.5% |
| 0.5 | 62% | 84.0% |
| 0.7 | 38% | 91.5% |
| 0.9 | 13% | 98.1% |

**What we tried to close the gap.** Each figure is cross-validated macro-F1 on the 6,000 training labels, where the shipped setup scores 0.685. The scripts are in `experiments/`.

| Change | Macro-F1 |
| --- | --- |
| Shipped: e5-base embeddings, 6,000 labels | 0.685 |
| Same with 3,000 labels | 0.672 |
| Add character TF-IDF features | 0.708 |
| Swap in `multilingual-e5-large` (3 times slower) | 0.706 |
| Both of the above | 0.726 |
| Fine-tune the embedding model (one split, 0.700 before) | 0.718 |

None reaches 0.75, and doubling the labels added about one point. A classifier of this kind tops out near 0.72 on this taxonomy. To do better, Claude would have to label the notes directly, or at least the 38% the model is unsure about.

## Output columns

| Column | Meaning |
| --- | --- |
| `note_id`, `summary_md5` | Keys. Join to other tables on both. |
| `topic` | Primary topic code. Join to `dim_topic.parquet` on `topic_code`. |
| `topic_confidence` | The model's probability for `topic`, from 0 to 1. NULL when the too-short rule decided. |
| `secondary_topic`, `secondary_confidence` | The second topic, when its probability is 0.25 or more |
| `subtopic` | War subcode, when `topic` or `secondary_topic` is `war_geopolitics` |
| `flag_synthetic_media` | TRUE when the note says the media is AI-made or edited |
| `flag_conspiracy` | NULL for now. The model for it did not reach the 0.70 floor. |
| `label_source` | `track_a`, `track_b`, or `rule_too_short` |
| `model_version`, `taxonomy_version`, `labeled_at`, `run_id` | Provenance |
| `text_len_clean` | Length of the text the model read |

## Caveats

- The reference labels are model-made. A score here means agreement with Claude's reading of the codebook.
- Claude wrote both the reference labels and Track B's training labels, so the comparison favors Track B.
- The test notes come from one week in July 2026 (World Cup, strikes on Iran). Scores on other periods may differ.
- The note is a weaker topic signal than the post it sits on. The post text is not in the data.
- `topic_share_corrected` in the manifest is a rough adjustment. Small topics are noisy.
- About 37% of labels have a confidence under 0.5. Filter on `topic_confidence` for a cleaner subset.
