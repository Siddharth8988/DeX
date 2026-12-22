"""Hit@3 and MRR@3 for four rankings on eval/benchmark.json. Method and limits: eval/rubric.md"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from baseline import search_baseline
from reasoner import discover
from retriever import retrieve_candidates

K = 3


def main() -> None:
    tests = json.loads((ROOT / "eval/benchmark.json").read_text(encoding="utf-8"))
    names = ["baseline_raw", "baseline_cross_domain", "engine_retrieval_only", "engine_full"]
    totals = {n: {"hit@3": 0.0, "mrr@3": 0.0} for n in names}
    rows, failed = [], 0

    for t in tests:
        q, d = t["query"], t["target_domain"]
        full = discover(q, d, top_k=K)
        failed += any(r["transfer_score"] is None for r in full)
        rankings = {
            "baseline_raw": search_baseline(q, K),
            "baseline_cross_domain": search_baseline(q, K, target_domain=d),
            "engine_retrieval_only": retrieve_candidates(q, d, top_k=K),
            "engine_full": full,
        }
        row = {**t, "top3": {}}
        for name, ranking in rankings.items():
            ids = [r["id"] for r in ranking]
            rank = next((i for i, x in enumerate(ids, 1) if x in t["expected"]), 0)
            totals[name]["hit@3"] += bool(rank) / len(tests)
            totals[name]["mrr@3"] += (1 / rank if rank else 0) / len(tests)
            row["top3"][name] = ids
        rows.append(row)
        print(f"{q[:62]:62} want {t['expected']} | " + " | ".join(f"{n}: {i}" for n, i in list(row["top3"].items())[1:]))

    print()
    for name, m in totals.items():
        m.update({k: round(v, 3) for k, v in m.items()})
        print(f"{name:24} Hit@3 {m['hit@3']:.2f}  MRR@3 {m['mrr@3']:.2f}")
    if failed:
        sys.exit(f"NOT SAVED: Gemini failed on {failed} of {len(tests)} queries; re-run to retry them.")
    out = {"queries": len(tests), "summary": totals, "rows": rows}
    (ROOT / "eval/results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
