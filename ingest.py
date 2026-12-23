import json
import re
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
CORPUS_PATH = ROOT / "corpus/mechanisms.json"
CACHE_DIR = ROOT / "cache"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

BASE_DOMAINS = [
    "healthcare_and_medicine",
    "transportation_and_logistics",
    "computer_networking",
    "biology_and_ecology",
    "manufacturing_and_industrial",
]
DOMAIN_ID = re.compile(r"[^\W_A-Z]+(_[^\W_A-Z]+)*")  # any other domain can be added, written like marine_biology

REQUIRED_FIELDS = [
    "id", "domain", "concept", "raw_text", "problem_pattern",
    "abstract_mechanism", "io_flow", "constraints", "failure_modes",
    "source_title", "source_url", "citation_excerpt",
]

_model = None


def get_model():
    global _model
    if _model is None:
        # Imported here because it takes many seconds and would leave the app blank meanwhile.
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(MODEL_NAME)
    return _model


def validate_records(records: list[dict]) -> tuple[list[dict], list[str]]:
    seen_ids, seen_texts = set(), set()
    valid, errors = [], []
    for i, rec in enumerate(records, 1):
        if not isinstance(rec, dict):
            errors.append(f"Row {i}: not an object")
            continue
        missing = [f for f in REQUIRED_FIELDS if not (isinstance(rec.get(f), str) and rec[f].strip())]
        if missing:
            errors.append(f"Row {i} ({rec.get('id', '?')}): missing or not text {missing}")
            continue
        if not DOMAIN_ID.fullmatch(rec["domain"]):
            errors.append(f"Row {i} ({rec['id']}): domain '{rec['domain']}' must be lower case words joined by _")
            continue
        if rec["id"] in seen_ids:
            errors.append(f"Row {i} ({rec['id']}): duplicate id skipped")
            continue
        if not rec["source_url"].startswith(("https://", "http://")):
            errors.append(f"Row {i} ({rec['id']}): source_url must start with http:// or https://")
            continue
        if "VERIFY" in rec["citation_excerpt"]:
            errors.append(f"Row {i} ({rec['id']}): citation_excerpt is still a VERIFY placeholder")
            continue
        text_key = " ".join(rec["raw_text"].lower().split())
        if text_key in seen_texts:
            errors.append(f"Row {i} ({rec['id']}): duplicate content skipped")
            continue
        seen_texts.add(text_key)
        seen_ids.add(rec["id"])
        valid.append(rec)
    return valid, errors


def merge_records(current: list[dict], incoming: list[dict]) -> tuple[list[dict], int, list[str]]:
    """Add incoming cards, replacing any with the same id. Returns (merged, number accepted, errors)."""
    new, errors = validate_records(incoming)
    new_ids = {r["id"] for r in new}
    merged, merge_errors = validate_records([r for r in current if r["id"] not in new_ids] + new)
    accepted = sum(r["id"] in new_ids for r in merged)
    return merged, accepted, errors + merge_errors


def build_index(corpus_path: Path = CORPUS_PATH) -> dict:
    raw_data = json.loads(corpus_path.read_text(encoding="utf-8"))
    valid, errors = validate_records(raw_data)
    if not valid:
        raise ValueError(f"No valid records found. Errors: {errors}")

    model = get_model()
    raw_texts = [r["raw_text"] for r in valid]
    mech_texts = [
        f"Problem: {r['problem_pattern']} Mechanism: {r['abstract_mechanism']} Flow: {r['io_flow']}"
        for r in valid
    ]

    raw_embs = model.encode(raw_texts, normalize_embeddings=True).astype(np.float32)
    mech_embs = model.encode(mech_texts, normalize_embeddings=True).astype(np.float32)

    CACHE_DIR.mkdir(exist_ok=True)
    (CACHE_DIR / "records.json").write_text(json.dumps(valid, indent=2), encoding="utf-8")
    np.save(CACHE_DIR / "raw_embs.npy", raw_embs)
    np.save(CACHE_DIR / "mech_embs.npy", mech_embs)

    return {"count": len(valid), "errors": errors, "shape": list(raw_embs.shape)}


def save_corpus(records: list[dict]) -> None:
    CORPUS_PATH.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    build_index()


if __name__ == "__main__":
    summary = build_index()
    print(f"INDEXED: {summary['count']} | SHAPE: {summary['shape']} | ERRORS: {len(summary['errors'])}")
    for err in summary["errors"]:
        print(" -", err)
