"""Shared helpers for the local (no-GCP) rebuild from raw X Community Notes ZIPs.

The loader's rules are the source of truth, so this module reads them from the
loader instead of copying them:
  - column lists come from EXPECTED_HEADERS in ingest.py (parsed with ast,
    because importing ingest.py would pull in google.cloud),
  - SCD2 tracked columns come from scd2.py the same way,
  - Silver dedup/cast logic is the TVF bodies in sql/02_silver.sql,
    transpiled BigQuery -> DuckDB with sqlglot.

Bronze parity: raw TSV is unquoted (design decision 6), empty string = NULL,
lines whose tab count differs from the header are dropped, and a shard with
more than 0.5% malformed lines hard-fails (ingest.py).
"""

import ast
import json
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path

import duckdb
import sqlglot

REPO = Path(__file__).resolve().parent.parent
LOADER = REPO / "services" / "load-birdwatch-to-bigquery"
SILVER_SQL = REPO / "sql" / "02_silver.sql"


def _module_literal(path: Path, name: str):
    """Return the value of a top-level `name = <literal>` assignment in a module."""
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == name for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise KeyError(f"{name} not found in {path}")


EXPECTED_HEADERS = _module_literal(LOADER / "ingest.py", "EXPECTED_HEADERS")
CATEGORIES = _module_literal(LOADER / "ingest.py", "CATEGORIES")  # category -> table
NOTES_TRACKED_COLS = _module_literal(LOADER / "scd2.py", "NOTES_TRACKED_COLS")
USERS_TRACKED_COLS = _module_literal(LOADER / "scd2.py", "USERS_TRACKED_COLS")

META_COLS = ["_gcs_prefix", "_data_date", "_source_filename"]


def legacy_prefix(data_date: date) -> str:
    """MMDD-MMDD prefix of the blobs for a data date (download date = data date + 3)."""
    return f"{data_date + timedelta(days=3):%m%d}-{data_date:%m%d}"


def check_eocd(zip_path: Path) -> None:
    """Fail on a truncated ZIP (no end-of-central-directory record), as zip_scan_and_salvage.py does."""
    size = zip_path.stat().st_size
    with zip_path.open("rb") as f:
        f.seek(max(0, size - 128))
        if b"PK\x05\x06" not in f.read():
            raise ValueError(f"{zip_path.name}: truncated ZIP (no EOCD record)")


def clean_shard(zip_path: Path, category: str, out_tsv: Path, prefix: str, data_date: date) -> dict:
    """Stream one raw ZIP shard to a Bronze-equivalent TSV with metadata columns appended.

    Mirrors ingest.py: exact header, or a strict prefix of EXPECTED_HEADERS
    (padded with empty values). The loader's load-by-name case for mid-header
    insertions is not needed for 2026 files and is refused here.

    One local extension: a header that STARTS with all of EXPECTED_HEADERS and
    adds new trailing columns (X appended timestampMillisAbovePcrhThreshold to
    noteStatusHistory after July 2026) is accepted. The extra columns are kept
    in the TSV and reported in `extra_columns`; Silver selects by name and
    ignores them. The loader itself would still hard-fail on such a file.
    """
    check_eocd(zip_path)
    expected = EXPECTED_HEADERS[category]
    meta_suffix = f"\t{prefix}-\t{data_date.isoformat()}\t{zip_path.name}".encode()
    with zipfile.ZipFile(zip_path) as zf, zf.open(zf.namelist()[0]) as f, out_tsv.open("wb") as out:
        actual = f.readline().rstrip(b"\r\n").decode("utf-8").split("\t")
        pad = b""
        extra = []
        if actual != expected:
            if actual[: len(expected)] == expected:
                extra = actual[len(expected):]
                print(f"    {zip_path.name}: new trailing column(s) {extra}, kept but unused by Silver")
            elif actual == expected[: len(actual)]:
                pad = b"\t" * (len(expected) - len(actual))
                print(f"    {zip_path.name}: missing trailing column(s) {expected[len(actual):]}, padding")
            else:
                raise ValueError(f"{zip_path.name}: header mismatch.\n  Expected: {expected}\n  Got:      {actual}")
        out.write("\t".join(expected + extra + META_COLS).encode() + b"\n")
        suffix = pad + meta_suffix
        n_tabs = len(actual) - 1
        total = dropped = 0
        leftover = b""
        while True:
            chunk = f.read(64 * 1024 * 1024)
            lines = (leftover + chunk).split(b"\n")
            leftover = b"" if not chunk else lines.pop()
            buf = []
            for line in lines:
                line = line.rstrip(b"\r")
                if not line:
                    continue
                total += 1
                if line.count(b"\t") == n_tabs:
                    buf.append(line + suffix)
                else:
                    dropped += 1
            if buf:
                out.write(b"\n".join(buf) + b"\n")
            if not chunk:
                break
    if dropped > max(100, total // 200):
        raise ValueError(f"{zip_path.name}: {dropped:,} of {total:,} lines malformed (> 0.5%)")
    if dropped:
        print(f"    {zip_path.name}: dropped {dropped:,} malformed line(s) of {total:,}")
    return {"blob": zip_path.name, "lines": total, "dropped": dropped, "extra_columns": extra}


def silver_sql(table: str, bronze_view: str, data_date: date) -> str:
    """DuckDB SQL for silver.<table>_at(data_date), transpiled from sql/02_silver.sql."""
    text = SILVER_SQL.read_text()
    m = re.search(
        rf"CREATE OR REPLACE TABLE FUNCTION `birdwatch2025\.silver\.{table}_at`\(snapshot_date DATE\) AS \((.*?)\n\);",
        text, re.S,
    )
    if not m:
        raise KeyError(f"silver.{table}_at not found in {SILVER_SQL}")
    sql = sqlglot.transpile(m.group(1), read="bigquery", write="duckdb")[0]
    sql = sql.replace(f'"birdwatch2025"."bronze"."{table}"', bronze_view)
    return sql.replace("_data_date = snapshot_date", f"_data_date = DATE '{data_date}'")


def materialize_silver(con: duckdb.DuckDBPyConnection, raw_dir: Path, data_date: date,
                       categories: list[str], keep_tsv: bool = False,
                       filters: dict[str, tuple[str, str]] | None = None) -> dict:
    """Build silver.<table> for one data date as Parquet under raw_dir/<prefix>/silver/.

    `filters` maps a category to (name_suffix, predicate on raw Bronze columns),
    applied before the Silver dedup. Only safe when the predicate cannot split a
    natural key's versions in a way that changes which row wins (e.g. a
    createdAtMillis window ending at the snapshot date for ratings).
    Reuses existing Parquet (reruns are cheap). Returns {category: {path, shards}}.
    """
    filters = filters or {}
    prefix = legacy_prefix(data_date)
    pdir = raw_dir / prefix
    out = {}
    for category in categories:
        table = CATEGORIES[category]
        suffix, predicate = filters.get(category, ("", "TRUE"))
        parquet = pdir / "silver" / f"{table}{suffix}.parquet"
        zips = sorted(pdir.glob(f"{prefix}-{category}-*.zip"))
        if not zips:
            raise FileNotFoundError(f"no {category} shards in {pdir}")
        sidecar = parquet.with_suffix(".shards.json")
        if parquet.exists() and sidecar.exists():
            shards = json.loads(sidecar.read_text())
        else:
            print(f"  {data_date} {category}: {len(zips)} shard(s)")
            tsv_dir = pdir / "bronze"
            tsv_dir.mkdir(exist_ok=True)
            tsvs, shards = [], []
            for z in zips:
                tsv = tsv_dir / z.name.replace(".zip", ".tsv")
                shards.append(clean_shard(z, category, tsv, prefix, data_date))
                tsvs.append(str(tsv))
            extras = {tuple(s["extra_columns"]) for s in shards}
            if len(extras) > 1:
                raise ValueError(f"{data_date} {category}: shards disagree on extra columns {extras}")
            cols = EXPECTED_HEADERS[category] + list(extras.pop()) + META_COLS
            col_spec = ", ".join(f"'{c}': 'VARCHAR'" for c in cols)
            con.execute(f"""
                CREATE OR REPLACE TEMP VIEW bronze_src AS
                SELECT * REPLACE (CAST(_data_date AS DATE) AS _data_date)
                FROM read_csv({tsvs!r}, delim='\t', header=true, quote='', escape='',
                              nullstr='', columns={{{col_spec}}}, parallel=true)
                WHERE {predicate}
            """)
            parquet.parent.mkdir(exist_ok=True)
            con.execute(f"COPY ({silver_sql(table, 'bronze_src', data_date)}) TO '{parquet}' (FORMAT parquet)")
            sidecar.write_text(json.dumps(shards, indent=1))
            if not keep_tsv:
                for t in tsvs:
                    Path(t).unlink()
        out[category] = {"path": parquet, "shards": shards}
    return out
