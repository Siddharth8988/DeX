"""Offline checks, no API or model needed. Usage: python tests/test_pipeline.py"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import domain_corpus
import reasoner
import store
from ingest import REQUIRED_FIELDS, merge_records, validate_records

CARD = {f: f"text {f}" for f in REQUIRED_FIELDS} | {
    "id": "a1", "domain": "computer_networking", "source_url": "https://example.org",
    "raw_text": "speeds rose 22% after 3 weeks", "retrieval_score": 0.4,
}


def test_score_and_labels():
    assert reasoner.compute_weighted_score(dict.fromkeys("FSCAE", 5)) == (5.0, "Strong Proposed")
    assert reasoner.compute_weighted_score({"F": 4, "S": 4, "C": 3, "A": 3, "E": 5}) == (3.8, "Strong Proposed")
    assert reasoner.compute_weighted_score({"F": 1, "S": 1, "C": 1, "A": 1, "E": 1})[1].startswith("Rejected")


def test_unsupported_numbers_become_proposed():
    params = [{"value": v, "basis": b} for v, b in [("22%", "cited"), ("50%", "cited"), ("20 beds", "user_input"), ("2 beds", "user_input"), ("fast", "cited")]]
    checked = reasoner.check_basis(params, "we have 20 beds", CARD)
    assert [p["basis"] for p in checked] == ["cited", "proposed", "user_input", "proposed", "proposed"]


def test_calculations_are_recomputed():
    cases = [
        ("15 patients per hour", "45 / 3", "calculated"),
        ("16 patients per hour", "45 / 3", "proposed"),  # wrong result
        ("15 patients per hour", "90 / 6", "proposed"),  # numbers not in the problem
        ("7 days", "2,000 / 300", "calculated"),  # rounding within 5%
        ("6.7 days", "2,000 / 300", "calculated"),
        ("1", "__import__('os')", "proposed"),
        ("0", "45 / 0", "proposed"),
    ]
    query = "45 patients in 3 hours; 2,000 computers, 300 per day, 0 spare"
    params = [{"value": v, "calculation": c, "basis": "calculated"} for v, c, _ in cases]
    assert [p["basis"] for p in reasoner.check_basis(params, query, CARD)] == [c[2] for c in cases]


def test_bad_cards_rejected():
    bad = [{**CARD, "source_url": "javascript:alert(1)"}, {**CARD, "citation_excerpt": "VERIFY"}, {**CARD, "domain": ["x"]}, {**CARD, "domain": "Two Words"}, "text"]
    for card in bad:
        assert validate_records([card])[0] == []
    assert len(validate_records([CARD, {**CARD, "id": "a2"}])[0]) == 1


def test_merge_replaces_by_id():
    merged, accepted, errors = merge_records([CARD], [{**CARD, "concept": "new"}])
    assert (len(merged), merged[0]["concept"], accepted, errors) == (1, "new", 1, [])
    assert merge_records([CARD], [{**CARD, "id": "a2"}])[1] == 0  # same content under a new id


def test_api_failure_has_no_score_and_is_not_cached():
    def fail(prompt, model):
        raise RuntimeError("503")

    original = reasoner._llm_reason, reasoner.CACHE_FILE
    with tempfile.TemporaryDirectory() as tmp:
        reasoner._llm_reason, reasoner.CACHE_FILE = fail, Path(tmp) / "cache.json"
        try:
            result = reasoner.evaluate_candidates("q", "biology_and_ecology", [CARD])[0]
            assert (result["transfer_score"], result["validation_status"], result["error"]) == (None, "Not evaluated", "503")
            assert not reasoner.CACHE_FILE.exists()
        finally:
            reasoner._llm_reason, reasoner.CACHE_FILE = original


def test_constraints_reach_reasoning_but_not_retrieval():
    seen = {}
    original = reasoner.retrieve_candidates, reasoner.evaluate_candidates
    reasoner.retrieve_candidates = lambda query, *a, **k: seen.update(retrieval=query) or [CARD]
    reasoner.evaluate_candidates = lambda query, *a, **k: seen.update(reasoning=query) or []
    try:
        reasoner.discover("long waits", "biology_and_ecology", None, 5, "no budget")
    finally:
        reasoner.retrieve_candidates, reasoner.evaluate_candidates = original
    assert seen["retrieval"] == "long waits" and "no budget" in seen["reasoning"]


def test_history_and_saved_survive_a_reload():
    original = store.DATA_DIR
    with tempfile.TemporaryDirectory() as tmp:
        store.DATA_DIR = Path(tmp) / "data"
        try:
            first = store.add_discovery("p1", "", "biology_and_ecology", None, [], [])
            second = store.add_discovery("p2", "", "biology_and_ecology", None, [], [])
            assert [e["id"] for e in store.load("history", [])] == [second, first]
            item, other = {"card": CARD, "target_problem": "p1"}, {"card": CARD, "target_problem": "p2"}
            store.toggle_saved(item)
            assert store.is_saved(item) and not store.is_saved(other)
            store.toggle_saved(item)
            assert store.load("saved", []) == []
        finally:
            store.DATA_DIR = original


def test_added_domain_keeps_only_quotes_found_in_the_article():
    quote = "The method cut average waiting time by 22% in three weeks."
    articles = [{"title": "Real title", "url": "https://en.wikipedia.org/wiki/Real", "text": f"Intro. {quote} More."}, {"title": "B", "url": "https://en.wikipedia.org/wiki/B", "text": "Other text."}]
    draft = {f: f"text {f}" for f in REQUIRED_FIELDS} | {"article": 1, "usable": True, "citation_excerpt": quote}
    invented = {**draft, "article": 2, "raw_text": "b", "citation_excerpt": "It cut average waiting time by 90% in every hospital."}
    bad = [invented, {**draft, "article": 9}, {**draft, "usable": False}]
    cards = domain_corpus.to_cards([*bad, draft, draft], articles, "marine_biology")
    assert [(c["id"], c["source_title"], c["citation_excerpt"]) for c in cards] == [("marine_biology_01", "Real title", quote)]
    assert domain_corpus.slug("  Marine Biology & <b>") == "marine_biology_b" and domain_corpus.slug("!!") == ""


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
