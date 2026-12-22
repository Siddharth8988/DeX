# Scoring rubric and benchmark method

## Transfer score

Gemini gives five scores from 0 to 5, each with a reason. Python calculates the total:

`0.25 F + 0.25 S + 0.20 C + 0.15 A + 0.15 E`

| Score | 5 | 3 | 1 |
|---|---|---|---|
| **F** Functional | Removes the stated cause | Eases a symptom or one part | Solves a different problem |
| **S** Structural | Every flow element has a counterpart | One key element is missing | Surface similarity only |
| **C** Constraints | All already hold in the target | One needs new controls | One is violated (safety, law, physics) |
| **A** Assumptions | None untested | One needs a pilot | Several are unlikely |
| **E** Evidence | The quote reports a measured outcome | The quote describes how it works | The quote only names it |

Python caps E at 3 when the quote contains no number.

- **3.8 or more:** Strong Proposed
- **2.8 to 3.79:** Speculative Proposed
- **Below 2.8:** Rejected / Weak Analogy
- **Not evaluated:** Gemini failed. No score is shown and nothing is cached.

Scores are structured judgements, not probabilities. Evidence covers the source field only, so no transfer is proven.

## Where the values come from

| Label | Check made in Python |
|---|---|
| Calculated from your numbers | The arithmetic is redone. Inputs must be in the problem, or be 60, 24, 7 or 100 for unit conversion. The stated value must be within 5%. |
| Cited in source | Every number must appear in the card |
| From your problem | Every number must appear in the problem |
| Proposed starting value | Anything else, including values that fail a check |

These checks confirm where a number came from, not that it is the right number to use.

## Benchmark

`eval/benchmark.json` holds 20 problems, each with one or two expected mechanisms. `python eval/run_eval.py` compares four rankings and writes `eval/results.json`:

1. **baseline_raw:** plain similarity over all cards.
2. **baseline_cross_domain:** plain similarity over the same candidates as the engine. This is the fair comparison.
3. **engine_retrieval_only:** similarity to the abstract mechanism.
4. **engine_full:** the six closest candidates, re-ranked by the transfer score.

**Hit@3** is the share of problems with an expected mechanism in the top 3. **MRR@3** also rewards ranking it higher.

### Limits

- The same author wrote the cards, problems and expected answers. The questions were fixed before the first run, but the author knew the cards, which probably favours the engine.
- With 20 problems, one answer moves Hit@3 by 5 points.
- Each problem has only one or two accepted answers, so a useful unexpected transfer counts as a miss.
- After the first run, the prompt gained checked calculations, E was capped for quotes without numbers, and one weak quote (`hc_03`) was replaced. Questions and expected answers did not change.
- It measures whether the expected mechanism is found, not whether the transfer works in practice.

### Result

The fair baseline finds an expected mechanism for 65% of problems and the full engine for 95%. Most of the gain comes from matching abstract mechanisms: retrieval alone reaches 90%. Reasoning finds one more, but ranks the expected answer slightly lower on average (MRR 0.79 against 0.82). Its main value is the explanation, values and limits.
