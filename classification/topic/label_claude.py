"""Label notes by topic with Claude Code in headless mode (`claude -p`).

Runs under the Claude Code subscription. No API key and no paid API.

Usage:
    # one pass over part of a sheet
    .venv/bin/python classification/topic/label_claude.py \
        --sheet exports/week_2026-07-14_2026-07-20/topic_labels/eval_sheet.csv \
        --where split=dev --model opus --name dev_opus

    # settle the notes where two passes disagree
    .venv/bin/python classification/topic/label_claude.py \
        --sheet .../eval_sheet.csv --where split=test --model fable --name test_adj \
        --adjudicate test_opus test_sonnet --batch-size 10

A sheet is a CSV with `summary_md5` and `text`. Answers go to
`labels_<name>.jsonl` next to the sheet, one line per text. A rerun skips
texts already labeled under the current codebook, so a stopped run resumes.

Each call sends the codebook as the system prompt, no tools, and a JSON
schema for the answer. Notes are numbered 1..N inside a call, and an answer
whose numbers do not match is rejected. A rejected batch is split in half and
retried. A single note that still fails is recorded as `unclear` with
status `refused`. A CLI failure (usage limit, network) stops the run instead,
so an outage never turns into labels.
"""

import argparse
import csv
import json
import os
import random
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import taxonomy

BATCH_SIZE = 50
RETRY_WAITS = (20, 90)  # seconds between attempts after a CLI failure

ADJUDICATE_NOTE = (
    "\n\nTwo coders disagreed on the primary topic of these notes. Each note lists their two answers in random "
    "order. Decide by the codebook. You may pick either answer or a third topic."
)


class LabelerDown(RuntimeError):
    """The CLI itself failed (usage limit, auth, network). Stop the run."""


class BadAnswer(ValueError):
    """The model answered, but the labels are unusable."""


def parse_labels(payload, n: int) -> list[dict]:
    """Check one batch answer against the batch size and the taxonomy. Returns labels in note order."""
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as e:
            raise BadAnswer(f"not JSON: {e}") from e
    items = payload.get("labels") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        raise BadAnswer("no labels list")
    by_n = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("n"), int):
            raise BadAnswer("entry without a note number")
        if item["n"] in by_n:
            raise BadAnswer(f"note {item['n']} answered twice")
        by_n[item["n"]] = item
    if sorted(by_n) != list(range(1, n + 1)):
        raise BadAnswer(f"expected notes 1..{n}, got {len(by_n)} entries")
    out = []
    for i in range(1, n + 1):
        item = by_n[i]
        topic, secondary, subtopic = item.get("topic"), item.get("secondary"), item.get("subtopic")
        if topic not in taxonomy.TOPICS:
            raise BadAnswer(f"unknown topic {topic!r}")
        if secondary not in taxonomy.TOPICS or secondary == topic:
            secondary = None
        if taxonomy.WAR not in (topic, secondary):
            subtopic = None
        elif subtopic not in taxonomy.SUBTOPICS[taxonomy.WAR]:
            subtopic = "other"
        out.append({"topic": topic, "secondary": secondary, "subtopic": subtopic,
                    **{flag: bool(item.get(flag)) for flag in taxonomy.FLAGS},
                    "sure": bool(item.get("sure", True))})
    return out


def build_prompt(texts: list[str], hints: list[str] | None = None) -> str:
    lines = [f"Label these {len(texts)} notes."]
    for i, text in enumerate(texts, 1):
        lines += ["", f"[{i}] {text}"]
        if hints:
            lines.append(f"    Coders answered: {hints[i - 1]}")
    return "\n".join(lines)


def call_claude(model: str, system: str, prompt: str, workdir: Path, timeout: int = 900) -> tuple[dict, str]:
    """One headless call. Returns (answer payload, model id). Raises LabelerDown on a CLI failure."""
    exe = shutil.which("claude")
    if not exe:
        raise LabelerDown("the `claude` CLI is not on PATH")
    # A Claude Code session refuses to start inside another one, so drop the parent session's markers.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_PID"))}
    cmd = [exe, "-p", "--model", model, "--system-prompt", system, "--tools", "",
           "--output-format", "json", "--json-schema", json.dumps(taxonomy.label_schema()),
           "--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands"]
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, env=env, cwd=workdir, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise LabelerDown(f"timed out after {timeout}s") from e
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise LabelerDown(f"exit {proc.returncode}: {(proc.stderr or proc.stdout)[:400]}") from e
    if proc.returncode != 0 or out.get("is_error"):
        raise LabelerDown(f"exit {proc.returncode}: {str(out.get('result'))[:400]}")
    model_id = next(iter(out.get("modelUsage") or {}), model)
    payload = out.get("structured_output")
    return (payload if payload is not None else out.get("result", "")), model_id


def call_with_retry(model: str, system: str, prompt: str, workdir: Path) -> tuple[dict, str]:
    for wait in (*RETRY_WAITS, None):
        try:
            return call_claude(model, system, prompt, workdir)
        except LabelerDown:
            if wait is None:
                raise
            time.sleep(wait)


def label_batch(rows: list[dict], model: str, system: str, workdir: Path) -> list[dict]:
    """Label rows ({summary_md5, text, hint?}). Splits the batch when the answer is unusable."""
    hints = [r["hint"] for r in rows] if "hint" in rows[0] else None
    payload, model_id = call_with_retry(model, system, build_prompt([r["text"] for r in rows], hints), workdir)
    try:
        labels = parse_labels(payload, len(rows))
    except BadAnswer as e:
        if len(rows) == 1:
            refused = {"topic": taxonomy.UNCLEAR, "secondary": None, "subtopic": None,
                       **{flag: False for flag in taxonomy.FLAGS}, "sure": False}
            return [{"summary_md5": rows[0]["summary_md5"], **refused, "status": "refused",
                     "error": str(e)[:200], "model_id": model_id}]
        mid = len(rows) // 2
        return label_batch(rows[:mid], model, system, workdir) + label_batch(rows[mid:], model, system, workdir)
    return [{"summary_md5": r["summary_md5"], **lab, "status": "ok", "model_id": model_id}
            for r, lab in zip(rows, labels)]


def read_sheet(path: Path, where: dict | None = None) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if all(r.get(k) == v for k, v in (where or {}).items())]
    seen, out = set(), []
    for r in rows:
        if r["summary_md5"] not in seen:
            seen.add(r["summary_md5"])
            out.append(r)
    return out


def labels_path(sheet: Path, name: str) -> Path:
    return sheet.parent / f"labels_{name}.jsonl"


def read_labels(path: Path, codebook_id: str | None = taxonomy.CODEBOOK_ID) -> dict[str, dict]:
    """Labels by summary_md5. The last line for a text wins. `codebook_id=None` reads every codebook."""
    labels = {}
    if path.exists():
        with path.open(encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                if codebook_id is None or rec["codebook_id"] == codebook_id:
                    labels[rec["summary_md5"]] = rec
    return labels


def consensus(first: dict, second: dict, adjudicated: dict) -> dict[str, dict]:
    """Reference labels from two independent passes plus an adjudication pass.

    Where the passes agree on the primary topic, the first pass's record stands.
    Where they disagree, the adjudicator's record stands. A disagreement nobody
    adjudicated is kept with source `unresolved`, so the caller can refuse it.
    """
    out = {}
    for md5, a in first.items():
        b = second.get(md5)
        if b is None:
            continue
        if a["topic"] == b["topic"]:
            out[md5] = {**a, "source": "agreed"}
        elif md5 in adjudicated:
            out[md5] = {**adjudicated[md5], "source": "adjudicated"}
        else:
            out[md5] = {**a, "source": "unresolved"}
    return out


def add_hints(rows: list[dict], first: dict, second: dict, rng: random.Random) -> list[dict]:
    """Keep the rows where two passes disagree on the primary topic, with both answers as a shuffled hint."""
    out = []
    for r in rows:
        a, b = first.get(r["summary_md5"]), second.get(r["summary_md5"])
        if a and b and a["topic"] != b["topic"]:
            pair = [a["topic"], b["topic"]]
            rng.shuffle(pair)
            out.append({**r, "hint": " / ".join(pair)})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", type=Path, required=True)
    ap.add_argument("--where", action="append", default=[], metavar="COL=VALUE", help="keep sheet rows that match")
    ap.add_argument("--model", required=True, help="alias or full id, e.g. sonnet, opus, fable")
    ap.add_argument("--name", required=True, help="name of this pass; answers go to labels_<name>.jsonl")
    ap.add_argument("--adjudicate", nargs=2, metavar="PASS", help="label only where these two passes disagree")
    ap.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--limit", type=int, help="label at most this many texts (smoke test)")
    args = ap.parse_args()

    rows = read_sheet(args.sheet, dict(w.split("=", 1) for w in args.where))
    rng = random.Random(args.name)  # each pass sees its own order and batch mix
    system = taxonomy.codebook()
    if args.adjudicate:
        first, second = (read_labels(labels_path(args.sheet, p)) for p in args.adjudicate)
        rows = add_hints(rows, first, second, rng)
        system += ADJUDICATE_NOTE
    out_path = labels_path(args.sheet, args.name)
    done = read_labels(out_path)
    todo = [r for r in rows if r["summary_md5"] not in done]
    n_done = len(rows) - len(todo)
    rng.shuffle(todo)
    todo = todo[:args.limit] if args.limit else todo
    batches = [todo[i:i + args.batch_size] for i in range(0, len(todo), args.batch_size)]
    print(f"{args.name}: {len(rows)} texts, {n_done} already labeled, "
          f"{len(todo)} to label in {len(batches)} calls ({args.model}, codebook {taxonomy.CODEBOOK_ID})", flush=True)
    if not batches:
        return

    lock, stop, counts = threading.Lock(), threading.Event(), {"ok": 0, "refused": 0}
    with tempfile.TemporaryDirectory() as tmp, out_path.open("a", encoding="utf-8") as out:
        def work(batch: list[dict]) -> None:
            if stop.is_set():
                return
            try:
                records = label_batch(batch, args.model, system, Path(tmp))
            except LabelerDown:
                stop.set()
                raise
            stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
            with lock:
                for rec in records:
                    out.write(json.dumps({**rec, "pass": args.name, "model": args.model,
                                          "codebook_id": taxonomy.CODEBOOK_ID, "labeled_at": stamp}) + "\n")
                    counts[rec["status"]] += 1
                out.flush()
                print(f"  {counts['ok'] + counts['refused']}/{len(todo)}", flush=True)

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(work, b) for b in batches]
        errors = [f.exception() for f in futures if f.exception()]
    print(f"{args.name}: {counts['ok']} labeled, {counts['refused']} refused", flush=True)
    if errors:
        raise SystemExit(f"stopped: {errors[0]}. Rerun the same command to resume.")


if __name__ == "__main__":
    main()
