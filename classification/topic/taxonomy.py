"""Read taxonomy.json, the one place the topics, rules and version live.

The labeling prompt, the answer schema and dim_topic.parquet are all built
from it, so they cannot drift apart.
"""

import hashlib
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "taxonomy.json"
_T = json.loads(PATH.read_text(encoding="utf-8"))

VERSION = _T["taxonomy_version"]
STATUS = _T["status"]
TOPICS = tuple(t["code"] for t in _T["topics"])
FALLBACK = tuple(t["code"] for t in _T["topics"] if t.get("fallback"))
OTHER, UNCLEAR, WAR = "other", "unclear", "war_geopolitics"
SUBTOPICS = {parent: tuple(s["code"] for s in subs) for parent, subs in _T["subtopics"].items()}
FLAGS = tuple(f["code"] for f in _T["flags"])
FLAG_COLUMNS = {f["code"]: f["column"] for f in _T["flags"]}


def codebook() -> str:
    """The codebook as prompt text."""
    lines = ["You label X Community Notes by topic. Follow this codebook exactly.", "", "TOPICS"]
    lines += [f"- {t['code']}: {t['definition']}" for t in _T["topics"]]
    for parent, subs in _T["subtopics"].items():
        lines += ["", f"SUBTOPICS of {parent}"]
        lines += [f"- {s['code']}: {s['definition']}" for s in subs]
    lines += ["", "FLAGS (true or false, independent of the topic)"]
    lines += [f"- {f['code']}: {f['definition']}" for f in _T["flags"]]
    lines += ["", "RULES"]
    lines += [f"{i}. {rule}" for i, rule in enumerate(_T["rules"], 1)]
    lines += ["", "Notes come in many languages. Label each note on its own. Return one entry per note, "
              "with the note's number in n. Do not skip a note and do not add one."]
    return "\n".join(lines)


# Part of the label cache key: labels made under an edited codebook are not reused.
CODEBOOK_ID = f"{VERSION}-{hashlib.sha256(codebook().encode('utf-8')).hexdigest()[:8]}"


def label_schema() -> dict:
    """JSON Schema for one batch of answers."""
    subs = sorted({code for codes in SUBTOPICS.values() for code in codes})
    return {
        "type": "object",
        "properties": {"labels": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "n": {"type": "integer"},
                "topic": {"type": "string", "enum": list(TOPICS)},
                "secondary": {"type": ["string", "null"], "enum": [*TOPICS, None]},
                "subtopic": {"type": ["string", "null"], "enum": [*subs, None]},
                **{flag: {"type": "boolean"} for flag in FLAGS},
                "sure": {"type": "boolean"},
            },
            "required": ["n", "topic", "secondary", "subtopic", *FLAGS, "sure"],
        }}},
        "required": ["labels"],
    }


def dim_rows() -> list[dict]:
    """Rows of dim_topic.parquet."""
    return [{"topic_code": t["code"], "name": t["name"], "definition": t["definition"],
             "is_fallback": bool(t.get("fallback")), "sort_order": i, "taxonomy_version": VERSION}
            for i, t in enumerate(_T["topics"], 1)]
