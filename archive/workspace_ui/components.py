"""Shared pieces of the interface: labels, result rows and the mechanism inspector."""
import json
from datetime import datetime

import streamlit as st

import store
from ingest import CORPUS_PATH, VALID_DOMAINS
from reasoner import WEIGHTS

DOMAINS = {
    "healthcare_and_medicine": "Healthcare and medicine",
    "transportation_and_logistics": "Transportation and logistics",
    "computer_networking": "Computer networking",
    "biology_and_ecology": "Biology and ecology",
    "manufacturing_and_industrial": "Manufacturing and industrial",
}
assert set(DOMAINS) == VALID_DOMAINS
DIMENSIONS = {"F": "Function", "S": "Structure", "C": "Constraints", "A": "Assumptions", "E": "Evidence"}
BASIS = {
    "calculated": "Calculated from your numbers",
    "cited": "Cited in the source",
    "user_input": "Stated in your problem",
    "proposed": "Suggested starting value",
}
WEAK = "Rejected / Weak Analogy"
MEANING = {
    "Strong Proposed": "Scores 3.8 or higher. A good candidate for a small pilot. Nobody has tested it in your domain here.",
    "Speculative Proposed": "Scores from 2.8 to 3.79. Part of the mechanism fits, and at least one gap needs work first.",
    WEAK: "Scores below 2.8. The resemblance is too thin to act on.",
    "Not evaluated": "The reasoning service did not answer for this mechanism, so it has no score.",
}


def md(text: str) -> str:
    """Show user, model and corpus text literally: no links, images or formatting from untrusted text."""
    for ch in "\\$[]*_`<~:#":
        text = text.replace(ch, "\\" + ch)
    return " ".join(text.split())


def shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3].rsplit(" ", 1)[0] + "..."


def when(stamp: str) -> str:
    return datetime.fromisoformat(stamp).strftime("%d %b %Y, %H:%M")


def corpus() -> list[dict]:
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def matches(query: str, *texts: str) -> bool:
    haystack = " ".join(texts).lower()
    return all(word in haystack for word in query.lower().split())


def filters(scope: str, label: str) -> tuple[str, str | None]:
    left, right = st.columns([3, 2])
    text = left.text_input(label, key=f"search_{scope}", placeholder="Type to filter", live=True)
    return text, right.selectbox("Domain", list(DOMAINS), index=None, key=f"domain_{scope}", format_func=DOMAINS.get, placeholder="All domains")


def pick(scope: str, item: dict | None) -> None:
    st.session_state[f"selected_{scope}"] = item
    st.session_state[f"picked_{scope}"] = item is not None
    if item:
        st.session_state.show_inspector = True


def mechanism_row(scope: str, index: int, item: dict) -> None:
    """One selectable line in a list. The name is a real button whose hit area covers the row."""
    card, selected = item["card"], st.session_state.get(f"selected_{scope}")
    active = bool(selected) and store.item_key(selected) == store.item_key(item)
    key = f"row_{scope}_{index}"
    if active:
        st.html(f"<style>.st-key-{key} {{ background: light-dark(#E3EAF1, #2A3744); border-color: light-dark(#2F5D8C, #8DB4DA) !important; }}</style>")
    with st.container(border=True, key=key, gap=None):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", wrap=False):
            st.button(md(card["concept"]), key=f"pick_{scope}_{index}", type="tertiary", on_click=pick, args=(scope, item))
            if item.get("transfer_score") is not None:
                st.markdown(f"`{item['transfer_score']:.2f} / 5`", width="content")
        facts = [DOMAINS[card["domain"]]]
        if "validation_status" in item:
            facts += [item["validation_status"], f"Text similarity {item['retrieval_score']:.2f}"]
        if active:
            facts.append("Open in inspector")
        st.caption(" · ".join(facts))
        st.markdown(md(shorten(item.get("mapped_mechanism") or card["abstract_mechanism"], 210)))


def split_view(scope: str):
    """Main column and inspector column. Returns the main column; call show_inspector() after filling it."""
    st.session_state.setdefault("show_inspector", True)
    if not st.session_state.show_inspector:
        return st.container(), None
    with st.container(key="split"):
        main, side = st.columns([8, 5], gap="medium")
    return main, side


def page_header(title: str, description: str, inspector: bool = False) -> None:
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", key="page_header"):
        st.title(title, anchor=False, width="content")
        if inspector:
            st.session_state.setdefault("show_inspector", True)
            st.toggle("Inspector", key="show_inspector")
    st.caption(description)


def inspector(scope: str, side, hint: str) -> None:
    if side is None:
        return
    item = st.session_state.get(f"selected_{scope}")
    # On small screens the inspector is a drawer that opens only after the user picks a row.
    state = "open" if st.session_state.get(f"picked_{scope}") else "idle"
    with side, st.container(border=True, key=f"inspector_{state}"):
        if not item:
            st.subheader("Mechanism inspector", anchor=False)
            st.caption(hint)
            return
        card = item["card"]
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.caption(DOMAINS[card["domain"]], width="content")
            with st.container(horizontal=True, width="content", gap="xsmall"):
                saved = store.is_saved(item)
                st.button("Remove from saved" if saved else "Save", key=f"save_{scope}", size="small", on_click=store.toggle_saved, args=(item,))
                st.button("Close", key=f"close_{scope}", size="small", on_click=pick, args=(scope, None))
        st.header(md(card["concept"]), anchor=False)
        if "target_problem" not in item:
            mechanism_details(card)
            source_details(card)
        elif item["transfer_score"] is None:
            st.warning(MEANING["Not evaluated"] + " Run the discovery again to retry.")
            mechanism_details(card)
            source_details(card)
        else:
            result_details(item)


def result_details(r: dict) -> None:
    st.markdown(f"**{r['validation_status']}** `{r['transfer_score']:.2f} / 5`")
    st.caption(MEANING[r["validation_status"]])
    fit, scores, pilot, mechanism, source = st.tabs(["Fit", "Assessment", "Pilot", "Mechanism", "Source"])
    with fit:
        st.subheader("Why it might apply", anchor=False)
        st.markdown(md(r["mapped_mechanism"]))
        st.markdown(md(r["transfer_rationale"]))
        st.subheader("How the parts correspond", anchor=False)
        st.table(
            [{"Source": md(m["source"]), "Your problem": md(m["target"])} for m in r["mapping"]],
            border="horizontal", hide_index=True, alt="Parts of the source mechanism matched to parts of the problem",
        )
        st.subheader("Where it breaks down", anchor=False)
        st.markdown(md(r["limitations"]))
        st.subheader("What must be true", anchor=False)
        st.markdown(md(r["assumptions"]))
    with scores:
        st.caption("Each dimension is scored from 0 to 5 by the reasoning model. The weighted total is calculated in code. Scores are judgements and should not be read as probabilities.")
        for k, weight in WEIGHTS.items():
            st.markdown(f"**{DIMENSIONS[k]}** `{r['subscores'][k]} / 5` :small[weight {weight:.0%}]")
            st.markdown(md(r["score_reasons"][k]))
    with pilot:
        st.subheader("Steps to try", anchor=False)
        st.markdown("\n".join(f"{i}. {md(s)}" for i, s in enumerate(r["steps"], 1)))
        st.subheader("Values", anchor=False)
        for p in r["parameters"]:
            origin = BASIS[p["basis"]] + (f": {md(p['calculation'])}" if p["basis"] == "calculated" else "")
            st.markdown(f"**{md(p['name'])}:** {md(p['value'])}  \n:small[{origin}. {md(p['note'])}]")
        st.subheader("What to measure", anchor=False)
        st.markdown(md(r["metric"]))
    with mechanism:
        mechanism_details(r["card"])
    with source:
        source_details(r["card"])


def mechanism_details(card: dict) -> None:
    st.subheader("What it is", anchor=False)
    st.markdown(md(card["raw_text"]))
    st.subheader("How it works", anchor=False)
    st.markdown(md(card["abstract_mechanism"]))
    st.markdown("\n".join(f"{i}. {md(s.strip().capitalize())}" for i, s in enumerate(card["io_flow"].split("->"), 1)))
    st.subheader("What it needs", anchor=False)
    st.markdown(md(card["constraints"]))
    st.subheader("Known ways it fails", anchor=False)
    st.markdown(md(card["failure_modes"]))


def source_details(card: dict) -> None:
    st.subheader("Source", anchor=False)
    st.markdown(f"> {md(card['citation_excerpt'])}")
    st.link_button(card["source_title"], card["source_url"])
    st.caption("The source describes this mechanism in its original domain. It is not evidence that the transfer works.")
