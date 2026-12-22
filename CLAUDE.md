\# Cross-Domain AI Discovery Engine (Problem Statement 10)



\## Goal \& Constraints

\- Team: 4 members | Time: 5 hours | Host: Windows, i5-13420H, 16 GB RAM, CPU-only

\- Free cloud APIs allowed (read `GEMINI\_API\_KEY` and `GEMINI\_MODEL` from `.env`; never hardcode keys)

\- Keep code minimal, modular, and token-friendly (no ChromaDB, React, PDF OCR, or multi-agent loops)



\## 5 Bounded Domains (exact IDs)

\- `healthcare\_and\_medicine`

\- `transportation\_and\_logistics`

\- `computer\_networking`

\- `biology\_and\_ecology`

\- `manufacturing\_and\_industrial`



\## Provisional Rubric (no official rubric provided)

\- Domain Coverage 20% | Feasible Answer 25% | Ranking Quality 25% | Auditability 20% | Demo \& Usability 10%



\## Mandatory Acceptance Criteria (Tier 1)

\- R01: Curated KB across 3+ distinct domains (target: 5 domains, 8-10 cards each)

\- R02: Semantic retrieval (`retriever.py`) + distinct reasoning/scoring stage (`reasoner.py`)

\- R03: Show source concept, target problem, mapped mechanism, assumptions, and evidence

\- R04: Interactive UI (`app.py`): problem input, domain pair selector, ranked view, live re-query

\- R05: Documented rubric + benchmark (`eval/`); never label speculative transfers as proven

\- R06: Explicit transfer limitations / where each analogy breaks down

\- R07: Plain similarity baseline (`baseline.py`) using the SAME embedding model as `retriever.py`

\- R08: Add or replace corpus docs and re-run discovery without changing code

\- R09: Citation/source on every corpus item + documented scoring weights



\## File Map (6 core files)

\- `corpus/mechanisms.json` — curated cited mechanism cards

\- `ingest.py` — schema check, dedupe, embed, `.npy` cache rebuild

\- `baseline.py` — raw-text cosine similarity only (no reasoning)

\- `retriever.py` — abstract-mechanism cross-domain top-K retrieval (source != target)

\- `reasoner.py` — LLM JSON sub-scores (0-5) + Python weighted score + fallback scorer + cache

\- `app.py` — Streamlit judge UI (query, cards, baseline diff, doc upload/replace)

\- `eval/` — `rubric.md`, `benchmark.json`, `run\_eval.py`



\## Non-Negotiable Rules

\- Never invent citations, URLs, dataset items, or benchmark scores; reject rows missing `source\_url` or `citation\_excerpt`.

\- Python computes final score: `0.25\*F + 0.25\*S + 0.20\*C + 0.15\*A + 0.15\*E` (sub-scores 0-5). Labels: >=3.8 `Strong Proposed`, 2.8-3.7 `Speculative Proposed`, <2.8 `Rejected`.

\- After every step, output a 4-line check: `Test run | R-ID | Weakness/risk | Status`.

