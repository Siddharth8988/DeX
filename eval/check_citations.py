"""Confirm that every citation_excerpt really appears on its source_url page. Usage: python eval/check_citations.py"""
import html
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CORPUS = Path(__file__).resolve().parent.parent / "corpus/mechanisms.json"


def normalise(text: str) -> str:
    text = re.sub(r"<(script|style).*?</\1>|<[^>]+>", "", text, flags=re.S)
    return re.sub(r"\W+", "", re.sub(r"\[[^\]]{1,20}\]", "", html.unescape(text))).lower()


def check(card: dict) -> str:
    try:
        req = urllib.request.Request(card["source_url"], headers={"User-Agent": "Mozilla/5.0 citation-check"})
        page = urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace")
    except Exception as exc:
        return f"page failed: {exc}"
    return "ok" if normalise(card["citation_excerpt"]) in normalise(page) else "excerpt not found"


if __name__ == "__main__":
    cards = json.loads(CORPUS.read_text(encoding="utf-8"))
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(check, cards))
    for card, result in zip(cards, results):
        if result != "ok":
            print(f"{card['id']}: {result} ({card['source_url']})")
    print(f"CITATIONS: {results.count('ok')}/{len(cards)} verified")
    sys.exit(results.count("ok") != len(cards))
