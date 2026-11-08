# Community Notes Research Platform, Phase 2

## Product and Technical Requirements

| Field | Value |
| --- | --- |
| Version | 1.1 |
| Date | 2026-09-28 |
| Status | Draft for review |

Part I states what we are building and why. Part II gives an overview of the technical work each workstream requires, without fixing the implementation. The two Phase 1 documents stay valid for everything they describe.

---

# Part I: Product

## 1. Background

### 1.1 What Phase 1 delivered

Phase 1 replaced manual TSV downloads and ad-hoc scripting with a medallion data warehouse on GCP project `birdwatch2025`.

- Two HTTP Cloud Functions. One streams X's daily ZIP snapshots into `gs://birdwatch_raw_data/`. The other loads them into BigQuery.
- Bronze holds raw append-only tables partitioned by data date.
- Silver holds per-date table functions, materialized into working tables on each run.
- Gold holds two SCD Type 2 dimensions (`dim_notes`, `dim_users`), three fact tables, six BI views, and a pipeline run log.
- The research signal `creator_type` (`AI` or `Human`) derives from `user_enrollment.enrollmentState = 'apiEarnedIn'`.

### 1.2 Current state of the system

We audited the live system in late September 2026 and found three things that differ from what the project documents assume.

**The pipeline is down.** Both Cloud Functions have been deleted. The download scheduler is still enabled and has been calling a dead endpoint every morning. BigQuery and GCS are intact, but Gold has not advanced since data date 2026-07-20.

**Source data is being lost.** X keeps roughly seven days of snapshots online. Sixteen data dates in August and September 2026 are already gone for good. Another week of snapshots is still reachable and expires one date per day, so the rescue is time-critical.

**Pre-2026 history is thinner than it looks.** X publishes the complete dataset daily rather than a delta, so notes and ratings back to 2021 are already in the warehouse. What does not exist before 2026 is the daily observation history, and no source for it exists. That limits which questions the earlier years can answer, and it means `creator_type` on an older note reflects its author's enrollment status today rather than when the note was written.

## 2. Goals and non-goals

### 2.1 Goals

1. Get the pipeline running again and rescue every source file still reachable.
2. Extend usable history back to 2021 for the questions the source data can answer.
3. Add language and topic classification to every note.
4. Give researchers a web application they can use without SQL.
5. Give researchers a natural language way to ask questions of the same data.

### 2.2 Non-goals

- Real-time or streaming ingestion. Daily batch is enough.
- Replicating the Community Notes bridging algorithm. We surface transitions, not scores.
- Multi-tenant or public deployment. This serves five to seven named researchers.
- Custom authentication. We use identity the team already has.

Added for Phase 2:

- No reconstruction of a daily pre-2026 state series. The source data does not support it.
- No changes to the download service's source code. Redeploying it unchanged is in scope, editing it is not.

## 3. Stakeholders and users

| Role | Person | Primary interest |
| --- | --- | --- |
| PI | Sameer Borwankar | AI versus human note creation, language breakdown, publication funnel, topic analysis |
| Co-PI | (assistant professor) | Impact of first notes on later notes, relationships between notes, top tweets by note volume |
| PhD student | | Rater lifecycle: enrollment, promotion, demotion. Exact promotion and demotion dates for causal analysis |
| Research Assistants (2) | Katherine and one other | Language analysis, pipeline operations, ETL maintenance after handoff |
| Data engineering and modeling | Wild Guevara | Workstreams A, B, C |
| Front-end and agent | Tala Abuzeid | Workstreams D, E, F |

None of the research team are engineers. Every interface has to work without SQL, and every new component needs a runbook the RAs can follow.

## 4. Scope and roles

The statement of work names four workstreams. Phase 2 splits data engineering into three, because pipeline recovery and historical modeling are different jobs with different risks.

| ID | Workstream | Owner | Summary |
| --- | --- | --- | --- |
| A | Pipeline recovery | Wild Guevara | Redeploy, rescue, catch up |
| B | Historical depth, 2021 to 2025 | Wild Guevara | Status event history, authorship-time creator type, history quality flag |
| C | Language and topic dimension | Wild Guevara | Classification tables, taxonomy, classification job |
| D | Shared query layer | Tala Abuzeid | One governed way for the app and the agent to reach the warehouse |
| E | React application | Tala Abuzeid | Researcher-facing views |
| F | Natural language agent | Tala Abuzeid | Plain English questions over the same data |

Workstream D is new relative to the statement of work. The application and the agent both need a safe, shared way to reach BigQuery, and building it once serves both.

## 5. User stories

### 5.1 Carried forward from Phase 1

**PI.** Compare note volume and quality between AI and human authors. Filter notes by language to understand geographic and linguistic reach. See the publication funnel end to end.

**Co-PI.** Understand how the first note on a tweet influences later notes. See which tweets attract the most notes in a day or a week. Visualize relationships between notes on the same tweet.

**PhD student.** See how many raters joined over time. Track promotions and demotions within rater tiers. Segment rater activity by enrollment cohort.

**Research Assistants.** See note language distribution. Monitor pipeline health.

### 5.2 New in Phase 2

| As a | I want to | So that |
| --- | --- | --- |
| PI | Compare the topic mix of human notes before and after AI entered the program | I can test whether AI presence changed what humans fact check |
| PI | Split every chart by language | I can see reach without guessing from author names |
| PI | See AI versus human counts using the author's status at the time of writing | My trend lines are not rewritten by later enrollment changes |
| Co-PI | See notes from 2021 onward, not just 2026 | My baseline period covers the pre-AI era |
| Any researcher | Ask a question in plain English and get a chart or a table | I do not need SQL or an analyst to answer a simple question |
| Any researcher | See clearly when a chart is using inferred rather than observed history | I do not publish a finding built on reconstructed data |
| RA | Rerun the classification job without touching code | I can fix a bad batch myself |

## 6. Milestones

The statement of work's calendar holds. Milestone 0 replaces "load all 2025 data", because the part of that work which is possible is already done.

| Target | ID | Milestone | What ships |
| --- | --- | --- | --- |
| End of September 2026 | M0 | Pipeline recovery | Functions redeployed. Expiring source snapshots rescued. Bronze and Gold caught up. Schedulers running. |
| Beginning of October 2026 | M1 | Runbook, wireframes | Runbook updated. Application wireframes reviewed with the team. |
| Middle of October 2026 | M2 | Historical depth, language | Status event history live. Authorship-time creator type and history quality flag live. Language classification backfilled. |
| End of October 2026 | M3 | Query layer, first views, agent v1 | Shared query layer deployed. Three application views live. First working agent. |
| End of November 2026 | M4 | Topic classification, full app, full agent | Topic classification backfilled and validated. All views live. Agent at target coverage. Handoff documentation complete. |

M0 blocks everything. No classification, application, or agent work can be validated against fresh data while the pipeline is down. The snapshot rescue inside M0 should run within days of this document being approved.

## 7. Assumptions and constraints

### 7.1 Assumptions

- X keeps publishing the full dataset daily at the current URL pattern and schema.
- Roughly seven days of retention is the rule, so an outage longer than a week causes permanent data loss.
- The research team continues to accept daily granularity. No sub-daily requirement exists.
- Google Cloud stays the platform. The Azure preference recorded in Phase 1 is closed.

### 7.2 Constraints

- The RAs maintain this after handoff and are not engineers.
- The download service's source code stays unchanged, by standing instruction.
- The loader runs single-instance and single-concurrency. That is the SCD2 concurrency guard, not a performance setting.
- Gold rebuilds are expensive and disruptive. Schema changes that alter the SCD2 row hash get batched into one rebuild.
- Classification cost scales with note count. Roughly 3.0 million notes exist today.

---

# Part II: Technical

This part describes the shape of the work in each workstream. It does not fix the tools, services, or libraries. Those choices stay open until the team makes them.

## 8. Architecture overview

The medallion core does not change. Everything Phase 2 adds sits beside it or downstream of it.

The ingestion path, in order:

1. X public data, picked up by the scheduled download.
2. GCS raw snapshots, picked up by the scheduled load.
3. Bronze, then Silver, then Gold.

Gold then feeds two things:

- The classification job, which labels each note with a language and a topic.
- The query layer, which in turn serves both the React application and the agent.

Two additions:

1. A **classification step** that labels each note with a language and a topic.
2. A **query layer** that both the application and the agent go through, so neither one holds warehouse credentials or writes its own SQL.

## 9. Workstream A: pipeline recovery

- Restore the deleted functions from the existing source.
- Rescue the expiring snapshots first. They disappear on a fixed schedule, and nothing else in the project is time-bound that way.
- Load the raw files already sitting in GCS into Bronze.
- Replay Gold in date order, because SCD2 history depends on processing sequence.
- Carry the three 2025 data dates that reached Bronze but never Gold through to Gold, a free extension of the history.
- Record the known data gaps alongside the ones already documented.
- Delete the leftover backfill VM.

## 10. Workstream B: historical depth, 2021 to 2025

Three changes, all in the Gold layer.

- **A status event history.** The status file carries per-note transition timestamps going back to 2021, and those timestamps survive in every snapshot, so they describe history the pipeline never watched happen. Turning the wide current-state row into one row per timestamped transition gives a sparse event stream covering the full period. It answers when a note first reached a given status. It does not answer what every note's status was on an arbitrary past day, and nothing can.
- **An authorship-time creator type.** Today's `creator_type` reflects the author's enrollment state at the time the snapshot was taken, and it re-versions whenever that state changes. A second column resolving the author's state as of the note's creation date gives researchers a stable trend line. The existing column keeps its meaning so current reports do not shift.
- **A history quality flag.** Every note gets marked as observed or inferred, so charts can shade the reconstructed period and nobody mistakes it for measured history.

Then:

- Add the new columns to the BI views' groupings and update the schema documentation to match.
- Ship the three changes together, in one planned rebuild, after the warehouse has caught up. Adding tracked columns to a dimension changes its row hash, which makes every record look changed and triggers a full re-version.

## 11. Workstream C: language and topic classification

- Add a classification attribute table keyed by note, holding a language code, a primary topic, a secondary topic, confidence scores, and enough provenance to reproduce a result later.
- Keep the topic list in its own reference table, so the taxonomy is versioned rather than being whatever the model produced that day.
- Take language and topic from the same pass over the note text, which roughly halves the cost compared with two separate passes.
- Run the job separately from the daily load, so a classification failure cannot break ingestion.
- Reprocess only notes that are new or whose text has changed, so steady-state cost stays small.
- Validate the taxonomy before any bulk run. Sample a few hundred notes, have both RAs label them independently, and check whether the humans agree with each other first. If they cannot, the label set is wrong and no model will fix it.
- Use the same sample to measure model quality and gate the full backfill.
- Price the work from a sample rather than an estimate. Roughly 3.0 million notes exist, and a full pass is likely in the low hundreds of dollars, but that is an estimate, not a measurement.
- Chunk the backfill by year, so it can be stopped partway and still leave the most relevant data labelled.

## 12. Workstream D: shared query layer

- Define the set of questions the platform can answer as a catalog of named metrics. Each entry carries a label, a description, a typed set of parameters with allowed values, and the query behind it.
- Keep the catalog in version control as the single source of truth for both the application and the agent, so adding a capability means adding an entry rather than writing new code twice.
- Put a small service in front of it that lists the catalog, runs a named metric with validated parameters, and reports data freshness.
- Bind parameters as query parameters rather than pasting them into SQL.
- Give the service a read-only account scoped to the Gold layer, and keep warehouse credentials out of the browser.
- Put a scan limit on every request, so a mistake fails loudly instead of billing.
- Log every request.

## 13. Workstream E: React application

- Build a React application covering the stakeholder questions in section 5, talking only to the query layer.
- Limit access to the team's accounts.
- Build the views below, roughly one per research interest.

| View | Serves | Content |
| --- | --- | --- |
| Overview | PI | AI versus human volume over time. Freshness banner. |
| Publication funnel | PI | Written, rated, and the current status breakdown |
| Language and topic explorer | PI, RAs | Distribution by language and topic, cross-tabbed against creator type and period |
| Note relationships | Co-PI | Top tweets by note volume. Note ordering within a tweet. |
| Rater lifecycle | PhD student | Enrollment, promotion, and demotion over time, by cohort |
| Contributor scores | PI, PhD student | Daily helpful and not-helpful counts per contributor |
| Pipeline health | RAs | Run history, freshness, and a map of the known data gaps |
| Ask | Everyone | The agent from Workstream F |

Three requirements cut across every view.

- Charts covering pre-2026 dates mark the inferred period.
- Every view shows the data freshness date.
- Every view exports CSV, because the team analyses in Python.

## 14. Workstream F: natural language agent

- Have the agent answer questions by choosing a metric from the Workstream D catalog and filling in its parameters. It does not compose SQL.
- Use the catalog's parameter definitions as the schema the model fills, and let the query layer validate every argument before anything runs.
- Accept the trade this makes. The agent cannot produce a wrong join, ignore SCD2 semantics, or return a plausible-looking but incorrect answer. In exchange, it only answers questions someone has modelled.
- Handle the gap. An unmatched question should say what the catalog can answer and record what was asked, so the catalog grows from real demand rather than guesswork.
- Set up evaluation before the build. Ask the research team to write a few dozen questions in their own words, then score whether the agent picks the right metric with the right parameters.
- Rerun the evaluation whenever the catalog changes.

## 15. Cross-cutting requirements

### 15.1 Security and access

Access is limited to named team accounts. The query layer holds the only warehouse credential, read-only and scoped to Gold. Participant identifiers are already hashed at source and stay out of the application layer. Requests are logged.

### 15.2 Handoff

The RAs maintain this. Every new component needs a section in the repository README covering what it does, how to run it, and how to tell it is broken. Schema changes need documenting alongside the existing reference. New work should stay within the languages the project already uses.

### 15.3 Known limitations to carry forward

- Sixteen data dates in August and September 2026 are permanently missing, alongside the gaps already documented from earlier in the year.
- Daily observation history does not exist before 2026. Charts covering earlier periods rest on reconstructed history and are marked as such.
- `apiEarnedIn` as a proxy for AI authorship has not been confirmed with X's documentation.
