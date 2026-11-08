"""Rebuild a one-week Gold-shaped export locally from raw X Community Notes ZIPs.

Replaces the BigQuery week export (Path A in Documents/Phase2_Revised_Scope_and_Approach.md
section 2.1) after the BigQuery datasets were deleted on 2026-11-03. Needs only:
  - notes, noteStatusHistory, userEnrollment for every day of the window plus
    the day before (the baseline for day-over-day diffs),
  - ratings and batSignals for the last day. X's files are cumulative, so the
    last day's ratings file holds every rating created in the window.

Usage:
    .venv/bin/python local/build_week.py --start 2026-07-14 --end 2026-07-20

Outputs (exports/week_<start>_<end>/):
    notes.parquet          SCD2 versions of notes created in the window (no text)
    note_text.parquet      note_id, summary_md5, summary, first_seen
    note_status.parquet    scoring snapshots of cohort notes (fact_note_status_snapshots grain)
    ratings.parquet        ratings created in the window (fact_ratings grain)
    users_changed.parquet  day-over-day enrollment changes, with from_* and to_*
    users_cohort.parquet   last-day enrollment of cohort authors and window raters
    note_requests.parquet  last-day batSignals rows touching the window
    manifest.json          sources, row counts, caveats
"""

import argparse
import json
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb

from common import NOTES_TRACKED_COLS, REPO, USERS_TRACKED_COLS, legacy_prefix, materialize_silver

DAILY = ["notes", "userEnrollment", "noteStatusHistory"]


def blob_md5s(raw_dir: Path) -> dict:
    """Parse `gcloud storage ls -L` output (written by the download step) into {blob: md5}."""
    path = raw_dir / "blob_metadata.txt"
    if not path.exists():
        return {}
    md5s, blob = {}, None
    for line in path.read_text().splitlines():
        if m := re.match(r"gs://[^/]+/(.+):$", line):
            blob = m.group(1)
        elif blob and (m := re.match(r"\s+Hash \(MD5\):\s+(\S+)", line)):
            md5s[blob] = m.group(1)
    return md5s


def parquet_list(paths: list[Path]) -> str:
    return "[" + ", ".join(f"'{p}'" for p in paths) + "]"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=date.fromisoformat, default=date(2026, 7, 14))
    ap.add_argument("--end", type=date.fromisoformat, default=date(2026, 7, 20))
    ap.add_argument("--raw", type=Path, default=REPO / "data" / "raw")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--keep-tsv", action="store_true", help="keep the cleaned Bronze TSVs")
    args = ap.parse_args()
    start, end = args.start, args.end
    out = args.out or REPO / "exports" / f"week_{start}_{end}"
    out.mkdir(parents=True, exist_ok=True)

    days = [start - timedelta(days=1) + timedelta(days=i) for i in range((end - start).days + 2)]
    window = days[1:]
    start_ms = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp() * 1000)
    end_ms = start_ms + len(window) * 86_400_000  # exclusive

    con = duckdb.connect()
    sources = {}
    for d in days:
        sources[str(d)] = materialize_silver(con, args.raw, d, DAILY, args.keep_tsv)
    window_filter = {"ratings": (f"_{start}_{end}", f"TRY_CAST(createdAtMillis AS BIGINT) >= {start_ms} "
                                                     f"AND TRY_CAST(createdAtMillis AS BIGINT) < {end_ms}")}
    sources[str(end)].update(
        materialize_silver(con, args.raw, end, ["ratings", "batSignals"], args.keep_tsv, window_filter)
    )

    def daily(category: str, over: list[date]) -> str:
        return f"read_parquet({parquet_list([sources[str(d)][category]['path'] for d in over])})"

    con.execute(f"CREATE TEMP VIEW notes_daily AS SELECT * FROM {daily('notes', window)}")
    con.execute(f"CREATE TEMP VIEW ue_daily AS SELECT * FROM {daily('userEnrollment', days)}")
    con.execute(f"CREATE TEMP VIEW nsh_daily AS SELECT * FROM {daily('noteStatusHistory', window)}")
    con.execute(f"CREATE TEMP VIEW ratings_src AS SELECT * FROM read_parquet('{sources[str(end)]['ratings']['path']}')")
    con.execute(f"CREATE TEMP VIEW requests_src AS SELECT * FROM read_parquet('{sources[str(end)]['batSignals']['path']}')")

    # Cohort: every note created in the window, seen on any window day (catches
    # notes deleted before the last day).
    con.execute(f"""
        CREATE TEMP TABLE cohort AS
        SELECT DISTINCT note_id FROM notes_daily
        WHERE created_at >= TIMESTAMP '{start}' AND created_at < TIMESTAMP '{end + timedelta(days=1)}'
    """)

    # notes.parquet: SCD2 versions, same rules as scd2.py. creator_type is the
    # author's enrollment on that day (scd2.py LEFT JOIN, IFNULL 'Unknown').
    # A version closes at the first day its row hash changes (valid_to = that
    # day) or the first day the note is absent (is_deleted, deleted_detected_at).
    tracked = ", ".join(f"{c} := {c}" for c in NOTES_TRACKED_COLS)
    con.execute(f"""
        CREATE TEMP TABLE note_days AS
        WITH base AS (
            SELECT n.* EXCLUDE (_gcs_prefix), IFNULL(u.creator_type, 'Unknown') AS creator_type
            FROM notes_daily n
            JOIN cohort USING (note_id)
            LEFT JOIN ue_daily u
              ON u.participant_id = n.author_participant_id AND u._data_date = n._data_date
        ),
        hashed0 AS (SELECT *, md5(to_json(struct_pack({tracked}))) AS row_hash FROM base),
        hashed AS (
            SELECT *, LAG(row_hash) OVER w AS prev_hash, LAG(_data_date) OVER w AS prev_day
            FROM hashed0 WINDOW w AS (PARTITION BY note_id ORDER BY _data_date)
        )
        SELECT *, SUM(CASE WHEN prev_day IS NULL OR prev_day <> _data_date - 1
                            OR prev_hash <> row_hash THEN 1 ELSE 0 END)
                  OVER (PARTITION BY note_id ORDER BY _data_date) AS version_no
        FROM hashed
    """)
    con.execute(f"""
        COPY (
            WITH v AS (
                SELECT * EXCLUDE (row_hash, prev_hash, prev_day, summary),
                       MIN(_data_date) OVER g AS valid_from, MAX(_data_date) OVER g AS last_day
                FROM note_days
                WINDOW g AS (PARTITION BY note_id, version_no)
                QUALIFY ROW_NUMBER() OVER (PARTITION BY note_id, version_no ORDER BY _data_date) = 1
            ),
            v2 AS (SELECT *, LEAD(valid_from) OVER (PARTITION BY note_id ORDER BY valid_from) AS next_from FROM v)
            SELECT * EXCLUDE (_data_date, last_day, next_from, version_no),
                   CASE WHEN last_day = DATE '{end}' THEN NULL ELSE CAST(last_day + 1 AS DATE) END AS valid_to,
                   last_day = DATE '{end}' AS is_current,
                   last_day < DATE '{end}' AND next_from IS DISTINCT FROM last_day + 1 AS is_deleted,
                   CASE WHEN last_day < DATE '{end}' AND next_from IS DISTINCT FROM last_day + 1
                        THEN CAST(last_day + 1 AS DATE) END AS deleted_detected_at
            FROM v2
            ORDER BY note_id, valid_from
        ) TO '{out / 'notes.parquet'}' (FORMAT parquet)
    """)
    con.execute(f"""
        COPY (
            SELECT note_id, md5(summary) AS summary_md5, summary, MIN(_data_date) AS first_seen
            FROM note_days GROUP BY ALL ORDER BY note_id, first_seen
        ) TO '{out / 'note_text.parquet'}' (FORMAT parquet)
    """)

    # note_status.parquet: load_facts.py inserts a row only for a new
    # (note_id, timestamp_minute_of_final_scoring_output); a NULL timestamp never
    # matches the existing row there, so NULL rows repeat daily. Mirrored.
    con.execute(f"""
        COPY (
            SELECT note_id, note_author_participant_id, _data_date AS snapshot_date_id,
                   created_at_millis AS note_created_at_millis, created_at AS note_created_at,
                   * EXCLUDE (note_id, note_author_participant_id, _data_date, _gcs_prefix,
                              created_at_millis, created_at)
            FROM nsh_daily JOIN cohort USING (note_id)
            QUALIFY timestamp_minute_of_final_scoring_output IS NULL
                 OR ROW_NUMBER() OVER (PARTITION BY note_id, timestamp_minute_of_final_scoring_output
                                       ORDER BY _data_date) = 1
            ORDER BY note_id, snapshot_date_id
        ) TO '{out / 'note_status.parquet'}' (FORMAT parquet)
    """)

    con.execute(f"""
        COPY (
            SELECT note_id, rater_participant_id, CAST(created_at AS DATE) AS rating_date_id,
                   * EXCLUDE (note_id, rater_participant_id, _data_date, _gcs_prefix)
            FROM ratings_src ORDER BY created_at
        ) TO '{out / 'ratings.parquet'}' (FORMAT parquet)
    """)

    # users_changed.parquet: one row per participant per day whose tracked
    # columns (scd2.py USERS_TRACKED_COLS) differ from the day before.
    cols = USERS_TRACKED_COLS + ["creator_type"]
    utracked = ", ".join(f"{c} := {c}" for c in USERS_TRACKED_COLS)
    diffs = []
    for d in window:
        diffs.append(f"""
            SELECT COALESCE(cur.participant_id, prev.participant_id) AS participant_id,
                   DATE '{d}' AS change_date,
                   CASE WHEN prev.participant_id IS NULL THEN 'new'
                        WHEN cur.participant_id IS NULL THEN 'deleted' ELSE 'changed' END AS change_type,
                   {", ".join(f"prev.{c} AS from_{c}, cur.{c} AS to_{c}" for c in cols)},
                   cur.last_state_changed_at
            FROM (SELECT * FROM ue_daily WHERE _data_date = DATE '{d}') cur
            FULL OUTER JOIN (SELECT * FROM ue_daily WHERE _data_date = DATE '{d - timedelta(days=1)}') prev
              USING (participant_id)
            WHERE md5(to_json(struct_pack({utracked.replace(':= ', ':= cur.')})))
                  IS DISTINCT FROM md5(to_json(struct_pack({utracked.replace(':= ', ':= prev.')})))
               OR cur.participant_id IS NULL OR prev.participant_id IS NULL""")
    con.execute(f"COPY ({' UNION ALL '.join(diffs)} ORDER BY change_date, participant_id) "
                f"TO '{out / 'users_changed.parquet'}' (FORMAT parquet)")

    con.execute(f"""
        COPY (
            WITH authors AS (SELECT DISTINCT author_participant_id AS participant_id FROM note_days),
                 raters AS (SELECT DISTINCT rater_participant_id AS participant_id FROM ratings_src)
            SELECT u.* EXCLUDE (_gcs_prefix, _data_date),
                   u.participant_id IN (SELECT participant_id FROM authors) AS is_cohort_author,
                   u.participant_id IN (SELECT participant_id FROM raters) AS is_window_rater
            FROM ue_daily u
            WHERE u._data_date = DATE '{end}'
              AND u.participant_id IN (SELECT participant_id FROM authors UNION SELECT participant_id FROM raters)
            ORDER BY participant_id
        ) TO '{out / 'users_cohort.parquet'}' (FORMAT parquet)
    """)

    in_window = " OR ".join(
        f"({c} >= TIMESTAMP '{start}' AND {c} < TIMESTAMP '{end + timedelta(days=1)}')"
        for c in ["note_request_feed_eligible_at", "api_small_feed_eligible_at",
                  "api_large_feed_eligible_at", "api_xl_feed_eligible_at"]
    )
    con.execute(f"""
        COPY (
            SELECT * EXCLUDE (_gcs_prefix, _data_date) FROM requests_src
            WHERE tweet_id IN (SELECT tweet_id FROM note_days) OR {in_window}
            ORDER BY tweet_id
        ) TO '{out / 'note_requests.parquet'}' (FORMAT parquet)
    """)

    md5s = blob_md5s(args.raw)
    outputs = {}
    for f in sorted(out.glob("*.parquet")):
        outputs[f.name] = con.execute(f"SELECT COUNT(*) FROM read_parquet('{f}')").fetchone()[0]
    manifest = {
        "window": {"start": str(start), "end": str(end)},
        "data_through": str(end),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_sha": subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                                  capture_output=True, text=True).stdout.strip(),
        "source": "gs://birdwatch_raw_data (raw X daily ZIPs), rebuilt locally with local/build_week.py",
        "row_counts": outputs,
        "cohort_notes": con.execute("SELECT COUNT(*) FROM cohort").fetchone()[0],
        "sources": {
            day: {cat: [dict(s, md5=md5s.get(s["blob"])) for s in v["shards"]] for cat, v in cats.items()}
            for day, cats in sources.items()
        },
        "baseline_day": str(days[0]),
        "caveats": [
            "Rebuilt from raw files, not exported from Gold. BigQuery datasets were deleted on 2026-11-03.",
            "No surrogate keys (FARM_FINGERPRINT has no DuckDB equivalent). Join on natural keys.",
            "No row_hash column. A local hash drives versioning but differs from BigQuery's TO_JSON_STRING format.",
            "notes.parquet holds versions from the first day each cohort note appears. Cohort notes are new, so this is their full history.",
            "ratings.parquet holds each rating as of the last day. Gold kept the first-seen version of a re-rated rating.",
            "users_changed.parquet covers changes inside the window only, against the baseline day.",
            "creator_type reflects the author's enrollment on each day, not at authorship. apiEarnedIn as an AI proxy is unconfirmed.",
            "pipeline_log is not reproducible. gold_mock is regenerable from sql/06_gold_mock.sql.",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({"out": str(out), "cohort_notes": manifest["cohort_notes"], "row_counts": outputs}, indent=2))


if __name__ == "__main__":
    main()
