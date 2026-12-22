import json
from pathlib import Path
import numpy as np
from ingest import CACHE_DIR, get_model


def load_mech_index():
    records = json.loads((CACHE_DIR / "records.json").read_text(encoding="utf-8"))
    mech_embs = np.load(CACHE_DIR / "mech_embs.npy")
    return records, mech_embs


def retrieve_candidates(
    query: str,
    target_domain: str,
    source_domain: str | None = None,
    top_k: int = 3,
) -> list[dict]:
    records, mech_embs = load_mech_index()
    q_emb = get_model().encode([query], normalize_embeddings=True).astype(np.float32)[0]
    scores = mech_embs @ q_emb

    results = []
    for idx in np.argsort(scores)[::-1]:
        rec = records[idx]
        if rec["domain"] == target_domain:
            continue
        if source_domain and rec["domain"] != source_domain:
            continue
        results.append({
            **rec,
            "retrieval_score": round(float(scores[idx]), 4),
        })
        if len(results) >= top_k:
            break
    return results


if __name__ == "__main__":
    test_q = "hospital emergency room patients waiting too long during surges"
    for r in retrieve_candidates(test_q, target_domain="healthcare_and_medicine", top_k=3):
        print(f"[RETRIEVER] {r['retrieval_score']:.4f} | {r['domain']} | {r['concept']}")