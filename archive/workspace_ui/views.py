"""One function per page."""
import json

import streamlit as st

import store
from baseline import search_baseline
from components import (
    DIMENSIONS, DOMAINS, WEAK, corpus, filters, inspector, matches, md, mechanism_row, page_header, pick, shorten, split_view, when,
)
from ingest import CORPUS_PATH, ROOT, build_index, get_model, merge_records
from reasoner import WEIGHTS, discover

EXAMPLES = [
    ("healthcare_and_medicine", "Our emergency room has 20 beds, but 45 patients arrive in the 3 busiest evening hours and waits exceed 4 hours. How can we shorten waits without adding staff?"),
    ("computer_networking", "Malware spreads from machine to machine across our 2,000 office computers and we can only patch 300 per day. How do we stop it spreading?"),
    ("manufacturing_and_industrial", "Our furnace exhaust leaves at 600 C while incoming material enters at 20 C and must be heated with gas. How can we cut fuel use?"),
]
MIN_PROBLEM = 20


@st.cache_resource(show_spinner=False)
def prepare() -> None:
    get_model()
    build_index()


# Discover


def new_discovery() -> None:
    for key in ("current", "pending", "request", "failure"):
        st.session_state.pop(key, None)
    st.session_state.update(problem="", context="", target=None, source=None, editing=False)
    pick("discover", None)


def open_discovery(entry: dict) -> None:
    for key in ("pending", "failure"):
        st.session_state.pop(key, None)
    st.session_state.update(current=entry, request={k: entry[k] for k in ("problem", "context", "target", "source")}, editing=False)
    pick("discover", None)
    st.session_state.selected_discover = next((r for r in entry["ranked"] if r["transfer_score"] is not None and r["validation_status"] != WEAK), None)


def edit_problem() -> None:
    st.session_state.update(**st.session_state.request, editing=True)


def use_example(target: str, problem: str) -> None:
    st.session_state.update(target=target, problem=problem, source=None)


def problem_form() -> None:
    with st.container(border=True, key="problem_form"):
        st.text_area("Problem statement", key="problem", height=96, max_chars=600, placeholder="What is going wrong, for whom, and how much? Real numbers lead to more specific results.")
        left, right = st.columns(2)
        target = left.selectbox("Target domain", list(DOMAINS), index=None, key="target", format_func=DOMAINS.get, placeholder="Where the problem is")
        sources = [d for d in DOMAINS if d != target]
        if st.session_state.get("source") not in sources:
            st.session_state.source = None
        right.selectbox("Look for mechanisms in", sources, index=None, key="source", format_func=DOMAINS.get, placeholder="All other domains")
        st.text_input("Constraints or context (optional)", key="context", max_chars=300, placeholder="Budget, rules, equipment or anything that must not change")
        with st.container(horizontal=True, vertical_alignment="center"):
            submitted = st.button("Discover mechanisms", type="primary")
            if st.session_state.get("editing"):
                st.button("Cancel", on_click=lambda: st.session_state.update(editing=False))
        if submitted:
            problem = st.session_state.problem.strip()
            if len(problem) < MIN_PROBLEM:
                st.error(f"Describe the problem in at least {MIN_PROBLEM} characters.")
            elif not target:
                st.error("Choose the domain where the problem occurs.")
            else:
                request = {"problem": problem, "context": st.session_state.context.strip(), "target": target, "source": st.session_state.source}
                st.session_state.update(request=request, pending=True, editing=False)
                st.session_state.pop("current", None)
                pick("discover", None)
                st.rerun()


def run_pending(main, side) -> None:
    """Show skeletons while the real work runs, then store the outcome."""
    st.session_state.pop("pending")
    st.session_state.pop("failure", None)
    request = st.session_state.request
    with main:
        st.caption("Searching the library and evaluating each candidate. New problems usually take 5 to 30 seconds, and up to a minute when the service is busy.")
        for _ in range(4):
            st.skeleton(height=104)
    if side:
        with side:
            st.skeleton(height=420)
    top_k = store.load("settings", {}).get("top_k", 5)
    try:
        prepare()
        ranked = discover(request["problem"], request["target"], request["source"], top_k, request["context"])
        plain = search_baseline(request["problem"], top_k, request["source"], request["target"])
        if all(r["transfer_score"] is None for r in ranked):
            raise RuntimeError(ranked[0]["error"] if ranked else "no cards to search")
        entry_id = store.add_discovery(request["problem"], request["context"], request["target"], request["source"], ranked, plain)
    except Exception as exc:  # the page must stay usable; the detail goes to the server log
        print(f"Discovery failed: {exc}")
        st.session_state.failure = str(exc)
    else:
        open_discovery(next(e for e in store.load("history", []) if e["id"] == entry_id))
    st.rerun()


def failure_message(error: str) -> str:
    if "429" in error:
        return "The reasoning service has reached its request limit. Wait about a minute, then try again."
    if "GEMINI_API_KEY" in error or "API key" in error or "API_KEY" in error:
        return "The reasoning service has no valid key. Add GEMINI_API_KEY to the .env file and restart the application."
    if "no cards" in error:
        return "The library has no mechanisms in the chosen domain. Choose another domain or add mechanisms to the library."
    return "The reasoning service did not respond. Check the connection and try again. Your problem statement is kept."


def problem_summary(request: dict) -> None:
    with st.container(border=True, key="problem_summary", gap="xsmall"):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.caption("Problem", width="content")
            st.button("Edit problem", size="small", on_click=edit_problem)
        st.markdown(md(request["problem"]))
        facts = [f"Target: {DOMAINS[request['target']]}", f"Searched: {DOMAINS.get(request['source'], 'All other domains')}"]
        if request["context"]:
            facts.append(f"Constraints: {md(request['context'])}")
        st.caption(" · ".join(facts))


def results(entry: dict) -> None:
    useful = [r for r in entry["ranked"] if r["transfer_score"] is not None and r["validation_status"] != WEAK]
    weak = [r for r in entry["ranked"] if r["validation_status"] == WEAK]
    missing = [r for r in entry["ranked"] if r["transfer_score"] is None]
    if missing:
        st.warning(f"{len(missing)} of {len(entry['ranked'])} mechanisms could not be evaluated. {failure_message(missing[0]['error'])}")
        st.button("Evaluate again", on_click=lambda: st.session_state.update(pending=True))
    if useful:
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.subheader(f"{len(useful)} proposed mechanism{'s' * (len(useful) > 1)}", anchor=False, width="content")
            order = st.selectbox("Sort by", ["Transferability", "Text similarity"], key="sort", format_func=lambda o: f"Sort: {o}", label_visibility="collapsed", width=210)
        if order == "Text similarity":
            useful = sorted(useful, key=lambda r: r["retrieval_score"], reverse=True)
        for i, r in enumerate(useful):
            mechanism_row("discover", i, r)
    elif weak:
        st.subheader("No sufficiently relevant mechanisms", anchor=False)
        st.markdown("Every candidate scored below 2.8, which is too weak to recommend. Describe the cause of the problem in more detail, or search all other domains.")
        st.button("Revise the problem", type="primary", on_click=edit_problem)
    if weak and st.toggle(f"Show {len(weak)} weak match{'es' * (len(weak) > 1)}", key="show_weak"):
        for i, r in enumerate(weak, len(useful)):
            mechanism_row("discover", i, r)


def discover_page() -> None:
    state = st.session_state
    page_header("Discover", "Describe a problem and find mechanisms from other domains that could help solve it.", inspector=True)
    main, side = split_view("discover")
    if state.get("pending"):
        with main:
            problem_summary(state.request)
        run_pending(main, side)
    with main:
        if state.get("editing") or not (state.get("current") or state.get("failure")):
            problem_form()
        else:
            problem_summary(state.request)
        if state.get("failure"):
            st.error(failure_message(state.failure))
            st.button("Try again", type="primary", on_click=lambda: state.update(pending=True, editing=False))
        elif state.get("current"):
            results(state.current)
        else:
            st.subheader("Start from an example", anchor=False)
            for i, (target, problem) in enumerate(EXAMPLES):
                with st.container(border=True, key=f"row_example_{i}", gap=None):
                    st.button(md(problem), key=f"example_{i}", type="tertiary", wrap=True, on_click=use_example, args=(target, problem))
                    st.caption(DOMAINS[target])
    inspector("discover", side, "Select a mechanism in the results to read why it might apply, how it was assessed, what could go wrong and where it comes from.")


# Records


def history_page() -> None:
    page_header("Discovery history", "Every completed discovery, with its original problem statement.")
    entries = store.load("history", [])
    if not entries:
        st.markdown("No discoveries yet. Completed discoveries are listed here so you can reopen them.")
        st.page_link(st.session_state.pages["discover"], label="Start a discovery")
        return
    text, domain = filters("history", "Search history")
    shown = [e for e in entries if domain in (None, e["target"]) and matches(text, e["problem"], e["context"], *(r["card"]["concept"] for r in e["ranked"]))]
    st.caption(f"{len(shown)} of {len(entries)} discoveries")
    if not shown:
        st.markdown("Nothing matches. Try fewer words or another domain.")
    for e in shown:
        with st.container(border=True, key=f"row_history_{e['id']}", gap=None):
            if st.button(md(e["problem"]), key=f"open_{e['id']}", type="tertiary", wrap=True):
                open_discovery(e)
                st.switch_page(st.session_state.pages["discover"])
            best = max((r for r in e["ranked"] if r["transfer_score"] is not None), key=lambda r: r["transfer_score"])
            st.caption(f"{when(e['created'])} · {DOMAINS[e['target']]} · Best match: {md(best['card']['concept'])} {best['transfer_score']:.2f} / 5")


def library_page() -> None:
    page_header("Mechanism library", "The curated mechanisms that every discovery searches. Each one has a source.", inspector=True)
    cards = corpus()
    if notice := st.session_state.pop("notice", None):
        st.info(notice[0])
        if notice[1]:
            st.warning("Skipped:\n" + "\n".join(f"- {md(e)}" for e in notice[1]))
    main, side = split_view("library")
    with main:
        text, domain = filters("library", "Search library")
        shown = [c for c in cards if domain in (None, c["domain"]) and matches(text, c["concept"], c["raw_text"], c["abstract_mechanism"], c["problem_pattern"])]
        st.caption(f"{len(shown)} of {len(cards)} mechanisms")
        if not shown:
            st.markdown("Nothing matches. Try fewer words or another domain.")
        with st.expander("Add or replace mechanisms"):
            manage_library(cards)
        for c in shown:
            mechanism_row("library", c["id"], {"card": c})
    inspector("library", side, "Select a mechanism to read how it works, what it needs, how it fails and where it comes from.")


def manage_library(cards: list[dict]) -> None:
    st.markdown("Upload one mechanism or a list as JSON. A mechanism with an existing ID replaces the old one. Use the current library as the template.")
    st.download_button("Download library", CORPUS_PATH.read_bytes(), "mechanisms.json", "application/json")
    uploaded = st.file_uploader("Mechanism file (JSON)", type=["json"], max_upload_size=2)
    if not st.button("Apply and re-index", disabled=uploaded is None):
        return
    try:
        incoming = json.loads(uploaded.getvalue().decode("utf-8-sig"))
    except ValueError:
        st.error("This file is not valid JSON. Check it against the downloaded library and try again.")
        return
    merged, accepted, errors = merge_records(cards, incoming if isinstance(incoming, list) else [incoming])
    if not accepted:
        st.error("Nothing was added:\n" + "\n".join(f"- {md(e)}" for e in errors))
        return
    with st.spinner("Re-indexing the library"):
        CORPUS_PATH.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
        build_index()
    st.session_state.notice = (f"Added or replaced {accepted}. The library now has {len(merged)} mechanisms.", errors)
    st.rerun()


def saved_page() -> None:
    page_header("Saved mechanisms", "Mechanisms you kept, with the problem each one was assessed for.", inspector=True)
    saved = store.load("saved", [])
    main, side = split_view("saved")
    with main:
        if not saved:
            st.markdown("Nothing saved yet. Open a mechanism in Discover or in the library and select Save.")
        else:
            text, domain = filters("saved", "Search saved")
            shown = [s for s in saved if domain in (None, s["card"]["domain"]) and matches(text, s["card"]["concept"], s["card"]["abstract_mechanism"], s.get("target_problem", ""))]
            st.caption(f"{len(shown)} of {len(saved)} saved")
            if not shown:
                st.markdown("Nothing matches. Try fewer words or another domain.")
            for i, s in enumerate(shown):
                mechanism_row("saved", i, s)
                st.caption(f"Saved {when(s['saved'])}" + (f" for: {md(shorten(s['target_problem'], 90))}" if "target_problem" in s else " from the library"))
    inspector("saved", side, "Select a saved mechanism to read it again.")


# Evaluation and settings


def evaluation_page() -> None:
    page_header("Evaluation", "How the engine compares with plain text similarity, and how scores are calculated.")
    entry = st.session_state.get("current")
    st.header("Current discovery", anchor=False)
    if entry:
        st.caption(md(entry["problem"]))
        plain_ids = {b["id"] for b in entry["baseline"]}
        rows = zip(entry["baseline"], entry["ranked"])
        st.table(
            [{
                "Rank": i,
                "Plain similarity": f"{md(b['concept'])} ({b['raw_score']:.2f})",
                "Domain Expansion": f"{md(r['card']['concept'])} ({'no score' if r['transfer_score'] is None else format(r['transfer_score'], '.2f')})",
                "Found by plain similarity": "Yes" if r["id"] in plain_ids else "No",
            } for i, (b, r) in enumerate(rows, 1)],
            border="horizontal", hide_index=True, alt="Plain similarity ranking beside the engine ranking",
        )
        st.caption("Both methods use the same embedding model and the same candidate domains. The last column refers to the engine result in that row.")
    else:
        st.markdown("Open or run a discovery to compare both methods on it.")

    st.header("Benchmark", anchor=False)
    path = ROOT / "eval/results.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        labels = {
            "baseline_raw": "Plain similarity, target domain included",
            "baseline_cross_domain": "Plain similarity, other domains only",
            "engine_retrieval_only": "Domain Expansion, retrieval only",
            "engine_full": "Domain Expansion, retrieval and reasoning",
        }
        st.table(
            [{"Method": labels[n], "Expected mechanism in top 3": f"{m['hit@3']:.0%}", "Mean reciprocal rank": f"{m['mrr@3']:.2f}"} for n, m in data["summary"].items()],
            border="horizontal", hide_index=True, alt="Benchmark results for four ranking methods",
        )
        st.caption(f"{data['queries']} fixed problems. The project team wrote the problems and the expected answers, so read this as a small check. The second row is the fair comparison.")
        names = {c["id"]: c["concept"] for c in corpus()}
        show = lambda ids: ", ".join(names.get(i, i) for i in ids)
        with st.expander("Results for every problem"):
            st.dataframe(
                [{"Problem": r["query"], "Expected": show(r["expected"]), "Plain similarity": show(r["top3"]["baseline_cross_domain"]), "Domain Expansion": show(r["top3"]["engine_full"])} for r in data["rows"]],
                alt="Expected and returned mechanisms for each benchmark problem",
            )
    else:
        st.markdown("No benchmark results are stored. Run `python eval/run_eval.py` to create them.")

    st.header("Scoring", anchor=False)
    asks = {"F": "Does it address the cause of the problem?", "S": "Does each part have a counterpart?", "C": "Do its operating conditions hold in the target domain?", "A": "How much is untested?", "E": "Does the quoted source report a measured outcome?"}
    st.table([{"Dimension": DIMENSIONS[k], "Question": asks[k], "Weight": f"{w:.0%}"} for k, w in WEIGHTS.items()], border="horizontal", hide_index=True, alt="Scoring dimensions, questions and weights")
    st.markdown("Totals of 3.8 or higher are Strong Proposed. From 2.8 to 3.79 they are Speculative Proposed. Anything lower is a weak match and stays hidden until you ask for it.")


def settings_page() -> None:
    page_header("Settings", "Preferences and stored data for this installation.")
    settings = store.load("settings", {})
    st.header("Discovery", anchor=False)
    top_k = st.selectbox("Mechanisms per discovery", [3, 4, 5], index=settings.get("top_k", 5) - 3, width=240)
    if top_k != settings.get("top_k", 5):
        store.save("settings", {**settings, "top_k": top_k})
        st.caption("Saved. This applies to the next discovery.")
    st.header("Stored data", anchor=False)
    for name, label in (("history", "discovery history"), ("saved", "saved mechanisms")):
        count = len(store.load(name, []))
        if not count:
            st.caption(f"No {label} stored.")
            continue
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.popover(f"Clear {label}"):
                st.markdown(f"This permanently deletes {count} record{'s' * (count > 1)}.")
                if st.button("Delete permanently", key=f"clear_{name}", type="primary"):
                    store.save(name, [])
                    if name == "history":
                        new_discovery()
                    pick("saved", None)
                    st.rerun()
            st.caption(f"{count} stored", width="content")


def text_page(name: str) -> None:
    with st.container(width=720):
        st.markdown((ROOT / f"content/{name}.md").read_text(encoding="utf-8"))


def terms_page() -> None:
    text_page("terms")


def privacy_page() -> None:
    text_page("privacy")
