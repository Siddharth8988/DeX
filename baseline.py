import json
from pathlib import Path
import numpy as np
from ingest import CACHE_DIR, get_model


def load_baseline_index():
    records = json.loads((CACHE_DIR / "records.json").read_text(encoding="utf-8"))
    raw_embs = np.load(CACHE_DIR / "raw_embs.npy")
    return records, raw_embs


def search_baseline(
    query: str,
    top_k: int = 3,
    source_domain: str | None = None,
    target_domain: str | None = None,
) -> list[dict]:
    """Pass target_domain to exclude same-domain cards, so the engine is compared on equal terms."""
    records, raw_embs = load_baseline_index()
    q_emb = get_model().encode([query], normalize_embeddings=True).astype(np.float32)[0]
    scores = raw_embs @ q_emb  # cosine similarity (vectors are L2-normalized)

    results = []
    for idx in np.argsort(scores)[::-1]:
        rec = records[idx]
        if rec["domain"] == target_domain:
            continue
        if source_domain and rec["domain"] != source_domain:
            continue
        results.append({
            "id": rec["id"],
            "domain": rec["domain"],
            "concept": rec["concept"],
            "raw_score": round(float(scores[idx]), 4),
            "source_url": rec["source_url"],
        })
        if len(results) >= top_k:
            break
    return results


if __name__ == "__main__":
    test_q = "hospital emergency room patients waiting too long during surges"
    for r in search_baseline(test_q, top_k=3):
        print(f"[BASELINE] {r['raw_score']:.4f} | {r['domain']} | {r['concept']}")
