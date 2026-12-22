"""Discovery history, saved mechanisms and settings, kept as JSON files in data/."""
import json
import os
import uuid
from datetime import datetime

from ingest import ROOT

DATA_DIR = ROOT / "data"
# shortcut: one shared set of files for everyone using this installation, add accounts before hosting it publicly


def load(name: str, default):
    path = DATA_DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(name: str, value) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    tmp = DATA_DIR / f"{name}.{uuid.uuid4().hex}.tmp"
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, DATA_DIR / f"{name}.json")  # a crash mid-write must not destroy earlier history


def add_discovery(problem: str, context: str, target: str, source: str | None, ranked: list[dict], baseline: list[dict]) -> str:
    entry = {
        "id": uuid.uuid4().hex[:12],
        "created": datetime.now().isoformat(timespec="minutes"),
        "problem": problem,
        "context": context,
        "target": target,
        "source": source,
        "ranked": ranked,
        "baseline": baseline,
    }
    save("history", [entry] + load("history", []))
    return entry["id"]


def item_key(item: dict) -> str:
    """A mechanism is saved once per problem it was evaluated for, or once from the library."""
    return f"{item['card']['id']}|{item.get('target_problem', '')}"


def is_saved(item: dict) -> bool:
    return any(item_key(s) == item_key(item) for s in load("saved", []))


def toggle_saved(item: dict) -> None:
    saved = load("saved", [])
    kept = [s for s in saved if item_key(s) != item_key(item)]
    if len(kept) == len(saved):
        kept.insert(0, {**item, "saved": datetime.now().isoformat(timespec="minutes")})
    save("saved", kept)
