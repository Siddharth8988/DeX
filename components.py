"""Shared pieces of the interface: labels, result cards, list rows and the mapping dialog."""
import json
from datetime import datetime
from html import escape

import streamlit as st

import store
from ingest import BASE_DOMAINS, CORPUS_PATH
from reasoner import WEIGHTS

ICONS = dict(zip(BASE_DOMAINS, ("cardiology", "route", "lan", "genetics", "precision_manufacturing")))
COLOURS = ["#687D87", "#34658B", "#52718B", "#527C72", "#92744C"]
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


def domains() -> list[str]:
    """The five built-in domains first, then any that were added."""
    present = dict.fromkeys(c["domain"] for c in corpus())
    return [d for d in BASE_DOMAINS if d in present] + [d for d in present if d not in BASE_DOMAINS]


def label(domain: str | None) -> str:
    return domain.replace("_", " ").capitalize() if domain else "All other domains"


def badge(domain: str) -> str:
    known = domains()
    colour = COLOURS[known.index(domain) % len(COLOURS)] if domain in known else COLOURS[0]
    return f'<span class="badge" style="color:color-mix(in srgb, {colour} 65%, var(--t));border-color:{colour}">{escape(label(domain))}</span>'


def bar(value: float, top: float) -> str:
    return f'<div class="bar"><i style="width:{max(0, min(100, 100 * value / top)):.0f}%"></i></div>'


def matches(query: str, *texts: str) -> bool:
    haystack = " ".join(texts).lower()
    return all(word in haystack for word in query.lower().split())


def filters(scope: str, title: str) -> tuple[str, str | None]:
    left, right = st.columns([3, 2])
    text = left.text_input(title, key=f"search_{scope}", placeholder="Type to filter", live=True)
    return text, right.selectbox("Domain", domains(), index=None, key=f"domain_{scope}", format_func=label, placeholder="All domains")


def page_header(crumb: str, title: str, description: str) -> None:
    """title may hold a <span> for the accent colour, so pass only fixed text."""
    st.html(f'<div class="crumb">Workspace / <b>{crumb}</b></div><h1 class="hero">{title}</h1><p class="lead">{description}</p>')


def result_card(key: str, item: dict, rank: int | None = None, note: str = "") -> None:
    card, score = item["card"], item.get("transfer_score")
    head = f"#{rank:02d}" if rank else ""
    body = f'<div class="res"><div class="rhead"><b>{head}</b>{badge(card["domain"])}</div><h2>{escape(card["concept"])}</h2>'
    if score is not None:
        body += f'<div>Transferability <b class="mono">{score:.2f} / 5</b>{bar(score, 5)}<span class="badge">{escape(item["validation_status"])}</span></div>'
    if "mapped_mechanism" in item:
        body += f'<p><b>Mapped mechanism:</b> {escape(shorten(item["mapped_mechanism"], 190))}</p><p class="m">Text similarity {item["retrieval_score"]:.2f}</p>'
    else:
        body += f'<p>{escape(shorten(card["abstract_mechanism"], 190))}</p>'
    if note:
        body += f'<p class="m">{escape(note)}</p>'
    with st.container(border=True, key=f"card_{'top' if rank == 1 else 'item'}_{key}", height="stretch"):
        st.html(body + "</div>")
        if st.button("View mapping", key=f"view_{key}"):
            mapping_dialog(item)


def card_grid(scope: str, cards: list[dict], columns: int = 3) -> None:
    """cards: keyword arguments for result_card."""
    for start in range(0, len(cards), columns):
        for i, (column, kwargs) in enumerate(zip(st.columns(columns), cards[start:start + columns]), start):
            with column:
                result_card(f"{scope}_{i}", **kwargs)


@st.dialog("Mechanism mapping", width="large", on_dismiss="rerun")
def mapping_dialog(item: dict) -> None:
    card = item["card"]
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.html(badge(card["domain"]), width="content")
        st.button("Remove from saved" if store.is_saved(item) else "Save", key="save_mapping", on_click=store.toggle_saved, args=(item,))
    st.header(md(card["concept"]), anchor=False)
    if item.get("transfer_score") is not None:
        result_details(item)
        return
    if "target_problem" in item:
        st.warning(MEANING["Not evaluated"] + " Run the discovery again to retry.")
    mechanism_details(card)
    source_details(card)


def result_details(r: dict) -> None:
    st.markdown(f"**{r['validation_status']}** `{r['transfer_score']:.2f} / 5`")
    st.caption(MEANING[r["validation_status"]])
    fit, scores, pilot, mechanism, source = st.tabs(["Fit", "Assessment", "Pilot", "Mechanism", "Source"])
    with fit:
        steps = [("Source mechanism", r["card"]["raw_text"]), ("Transferable principle", r["card"]["abstract_mechanism"]), ("Target application", r["mapped_mechanism"])]
        st.html('<div class="arrow">↓</div>'.join(f'<div class="step"><b>{name}</b><br>{escape(text)}</div>' for name, text in steps))
        st.subheader("Why it might apply", anchor=False)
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
