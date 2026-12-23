"""One function per page."""
import json

import streamlit as st

import domain_corpus
import store
from baseline import search_baseline
from components import (
    DIMENSIONS, WEAK, badge, bar, card_grid, corpus, domains, escape, filters, label, mapping_dialog, matches, md, page_header, shorten, when,
)
from ingest import BASE_DOMAINS, CORPUS_PATH, ROOT, build_index, get_model, merge_records, save_corpus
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
    st.session_state.update(problem="", context="", target=None, source=None)


def open_discovery(entry: dict) -> None:
    """Show a stored discovery and put its problem back in the form. Call it before the form is drawn."""
    for key in ("pending", "failure"):
        st.session_state.pop(key, None)
    st.session_state.update(current=entry, **{k: entry[k] for k in ("problem", "context", "target", "source")})


def start() -> None:
    """Queue a discovery for what is in the form, or say what is missing."""
    state = st.session_state
    problem = state.problem.strip()
    if len(problem) < MIN_PROBLEM:
        state.form_error = f"Describe the problem in at least {MIN_PROBLEM} characters."
    elif not state.target:
        state.form_error = "Choose the domain where the problem occurs."
    else:
        state.request = {"problem": problem, "context": state.context.strip(), "target": state.target, "source": state.source}
        state.pending = True
        state.pop("current", None)
        state.pop("failure", None)


def load_example() -> None:
    state = st.session_state
    state.example = (state.get("example", -1) + 1) % len(EXAMPLES)
    target, problem = EXAMPLES[state.example]
    state.update(target=target, problem=problem, source=None, context="")


def problem_form() -> None:
    state = st.session_state
    known = domains()
    if state.get("target") not in known:
        state.target = None
    with st.container(border=True, key="console"):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.header("New Discovery", anchor=False, width="content")
            st.button("Load example", on_click=load_example)
        st.text_area("Problem description", key="problem", height=96, max_chars=600, placeholder="What is going wrong, for whom, and how much? Real numbers lead to more specific results.")
        st.text_input("Constraints or context (optional)", key="context", max_chars=300, placeholder="Budget, rules, equipment or anything that must not change")
        target, source, amount, run = st.columns([4, 4, 2, 3], vertical_alignment="bottom")
        chosen = target.selectbox("Target domain", known, index=None, key="target", format_func=label, placeholder="Where the problem is")
        sources = [d for d in known if d != chosen]
        if state.get("source") not in sources:
            state.source = None
        source.selectbox("Source domain", sources, index=None, key="source", format_func=label, placeholder="All other domains")
        settings = store.load("settings", {})
        top_k = amount.selectbox("Top K", [3, 4, 5], index=settings.get("top_k", 5) - 3)
        if top_k != settings.get("top_k", 5):
            store.save("settings", {**settings, "top_k": top_k})
        run.button("Run Discovery", type="primary", width="stretch", on_click=start)
        if error := state.pop("form_error", None):
            st.error(error)


def run_pending() -> None:
    """Show the animation and skeletons while the real work runs, then store the outcome."""
    state = st.session_state
    state.pop("pending")
    request = state.request
    st.caption("Searching the corpus and evaluating each candidate. New problems usually take 5 to 30 seconds, and up to a minute when the service is busy.")
    names = [label(d) for d in domains() if d != request["target"] and request["source"] in (None, d)]
    script = (ROOT / "discovery_animation.html").read_text(encoding="utf-8")
    st.html(script.replace("__DOMAINS__", json.dumps(names).replace("<", "\\u003c")), unsafe_allow_javascript=True)
    for column in st.columns(3):
        column.skeleton(height=260)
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
        state.failure = str(exc)
    else:
        state.current = next(e for e in store.load("history", []) if e["id"] == entry_id)
    st.rerun()


def failure_message(error: str) -> str:
    if "429" in error:
        return "The reasoning service has reached its request limit. Wait about a minute, then try again."
    if "GEMINI_API_KEY" in error or "API key" in error or "API_KEY" in error:
        return "The reasoning service has no valid key. Add GEMINI_API_KEY to the .env file and restart the application."
    if "no cards" in error:
        return "The corpus has no mechanisms in the chosen domain. Choose another domain or add mechanisms to the corpus."
    return "The reasoning service did not respond. Check the connection and try again. Your problem statement is kept."


def stats() -> None:
    history = store.load("history", [])
    scores = [r["transfer_score"] for e in history for r in e["ranked"] if r["transfer_score"] is not None]
    average = sum(scores) / len(scores) if scores else None
    cells = [
        ("database", str(len(corpus())), "Indexed mechanisms", ""),
        ("category", str(len(domains())), "Supported domains", ""),
        ("manage_search", str(len(history)), "Discoveries stored", ""),
        ("speed", f"{average:.2f} / 5" if scores else "None yet", "Average transferability", bar(average, 5) if scores else ""),
    ]
    for i, (column, (icon, value, name, extra)) in enumerate(zip(st.columns(4), cells)):
        with column.container(border=True, key=f"card_stat_{i}", height="stretch", gap=None):
            st.markdown(f":primary[:material/{icon}:]")
            st.html(f'<div class="stat"><b>{value}</b>{name}{extra}</div>')


def results(entry: dict) -> None:
    ranks = {r["id"]: i for i, r in enumerate(entry["ranked"], 1)}
    useful = [r for r in entry["ranked"] if r["transfer_score"] is not None and r["validation_status"] != WEAK]
    weak = [r for r in entry["ranked"] if r["validation_status"] == WEAK]
    missing = [r for r in entry["ranked"] if r["transfer_score"] is None]
    facts = [f"Target: {label(entry['target'])}", f"Source: {label(entry['source'])}"] + ([f"Constraints: {md(entry['context'])}"] if entry["context"] else [])
    left, right = st.columns([4, 1], vertical_alignment="bottom")
    with left:
        st.header("Ranked Discoveries" if useful else "No sufficiently relevant mechanisms", anchor=False)
        st.markdown(md(entry["problem"]))
        st.caption(" · ".join([f"{len(useful)} proposed", *facts]))
    if missing:
        st.warning(f"{len(missing)} of {len(entry['ranked'])} mechanisms could not be evaluated. {failure_message(missing[0]['error'])}")
        st.button("Evaluate again", on_click=lambda: (open_discovery(entry), start()))
    if useful:
        orders = {
            "Transferability": lambda r: -r["transfer_score"],
            "Text similarity": lambda r: -r["retrieval_score"],
            "Name": lambda r: r["card"]["concept"],
            "Source domain": lambda r: r["card"]["domain"],
        }
        useful = sorted(useful, key=orders[right.selectbox("Sort by", list(orders), key="sort")])
        card_grid(f"result_{entry['id']}", [{"item": r, "rank": ranks[r["id"]]} for r in useful])
    elif weak:
        st.markdown("Every candidate scored below 2.8, which is too weak to recommend. Describe the cause of the problem in more detail, or search all other domains.")
    if weak and st.toggle(f"Show {len(weak)} weak match{'es' * (len(weak) > 1)}", key="show_weak"):
        card_grid(f"weak_{entry['id']}", [{"item": r, "rank": ranks[r["id"]]} for r in weak])


def discover_page() -> None:
    state = st.session_state
    page_header("Discovery Workspace", "Discover Solutions <span>Beyond Your Domain.</span>", "Connect ideas from unrelated fields to discover innovative solutions.")
    if notice := state.get("domain_notice"):
        st.info(notice)
        if not state.get("pending"):
            del state.domain_notice
    problem_form()
    if state.get("pending"):
        run_pending()
    if state.get("failure"):
        st.error(failure_message(state.failure))
        st.button("Try again", type="primary", on_click=start)
    elif state.get("current"):
        results(state.current)
    stats()


# Domains added by the user


@st.dialog("Add a domain")
def add_domain_dialog() -> None:
    st.markdown("Name any field. Its best-known mechanisms are fetched from Wikipedia, and only those whose quote is found in the article are added. This takes about 15 to 60 seconds.")
    name = st.text_input("Domain", max_chars=50, placeholder="Aviation safety, architecture, music, sports", key="new_domain")
    if not st.button("Retrieve corpus and find matches", type="primary"):
        return
    domain_id = domain_corpus.slug(name)
    if len(domain_id) < 3:
        st.error("Enter the name of a field.")
        return
    if domain_id in domains():
        st.session_state.added_domain = (domain_id, f"{label(domain_id)} is already in the corpus, so it was selected as the source.")
        st.rerun()
    try:
        with st.status("Retrieving the corpus") as status:
            cards, skipped = domain_corpus.retrieve_domain(" ".join(name.split()), st.write)
            st.write("Indexing the new mechanisms")
            merged, accepted, _ = merge_records(corpus(), cards)
            save_corpus(merged)
            status.update(label="Corpus ready", state="complete")
    except ValueError as exc:
        st.error(str(exc))
        return
    except Exception as exc:
        print(f"Adding a domain failed: {exc}")
        st.error(failure_message(str(exc)).replace(" Your problem statement is kept.", ""))
        return
    note = f"Added {accepted} mechanisms from {label(domain_id)}, each with a verified quote."
    if skipped:
        note += f" {skipped} article{'s were' if skipped > 1 else ' was'} skipped."
    st.session_state.added_domain = (domain_id, note)
    st.rerun()


def use_added_domain() -> bool:
    """After a domain is added, search it for the current problem. Returns True if the workspace should open."""
    state = st.session_state
    if "added_domain" not in state:
        return False
    state.source, state.domain_notice = state.pop("added_domain")
    if state.target == state.source:
        state.target = None
    if len(state.problem.strip()) >= MIN_PROBLEM and state.target:
        start()
    else:
        state.pop("current", None)
        state.domain_notice += " Describe a problem, choose its target domain and run the discovery to search it."
    return True


# Records


def history_page() -> None:
    page_header("Discovery History", "Discovery History", "Every completed discovery, with its original problem statement.")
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
        return
    panel = st.container(border=True, key="panel_history", gap=None)
    for e in shown:
        with panel.container(key=f"row_history_{e['id']}", gap=None):
            if st.button(md(e["problem"]), key=f"open_{e['id']}", type="tertiary", wrap=True):
                open_discovery(e)
                st.switch_page(st.session_state.pages["discover"])
            best = max((r for r in e["ranked"] if r["transfer_score"] is not None), key=lambda r: r["transfer_score"])
            st.caption(f"{when(e['created'])} · {label(e['target'])} · Best match: {md(best['card']['concept'])} {best['transfer_score']:.2f} / 5")


def library_page() -> None:
    page_header("Knowledge Corpus", "Knowledge Corpus", "The mechanisms that every discovery searches. Each one has a source. Select a row for details.")
    cards = corpus()
    if notice := st.session_state.pop("notice", None):
        st.info(notice[0])
        if notice[1]:
            st.warning("Skipped:\n" + "\n".join(f"- {md(e)}" for e in notice[1]))
    text, domain = filters("library", "Search")
    shown = [c for c in cards if domain in (None, c["domain"]) and matches(text, c["concept"], c["raw_text"], c["abstract_mechanism"], c["problem_pattern"])]
    st.caption(f"{len(shown)} of {len(cards)} mechanisms")
    with st.expander("Add or replace mechanisms"):
        manage_library(cards)
    if not shown:
        st.markdown("Nothing matches. Try fewer words or another domain.")
        return
    with st.container(border=True, key="panel_corpus", gap=None):
        for c in shown:
            with st.container(key=f"row_corpus_{c['id']}", gap=None):
                name, where, source = st.columns([4, 3, 3], vertical_alignment="center")
                if name.button(md(c["concept"]), key=f"open_card_{c['id']}", type="tertiary"):
                    mapping_dialog({"card": c})
                where.html(badge(c["domain"]))
                source.caption(md(c["source_title"]))


def manage_library(cards: list[dict]) -> None:
    st.markdown("Upload one mechanism or a list as JSON. A mechanism with an existing ID replaces the old one. Use the current corpus as the template.")
    st.download_button("Download corpus", CORPUS_PATH.read_bytes(), "mechanisms.json", "application/json")
    uploaded = st.file_uploader("Mechanism file (JSON)", type=["json"], max_upload_size=2)
    if not st.button("Apply and re-index", disabled=uploaded is None):
        return
    try:
        incoming = json.loads(uploaded.getvalue().decode("utf-8-sig"))
    except ValueError:
        st.error("This file is not valid JSON. Check it against the downloaded corpus and try again.")
        return
    merged, accepted, errors = merge_records(cards, incoming if isinstance(incoming, list) else [incoming])
    if not accepted:
        st.error("Nothing was added:\n" + "\n".join(f"- {md(e)}" for e in errors))
        return
    with st.spinner("Re-indexing the corpus"):
        save_corpus(merged)
    st.session_state.notice = (f"Added or replaced {accepted}. The corpus now has {len(merged)} mechanisms.", errors)
    st.rerun()


def saved_page() -> None:
    page_header("Saved Mechanisms", "Saved Mechanisms", "Mechanisms you kept, with the problem each one was assessed for.")
    saved = store.load("saved", [])
    if not saved:
        st.markdown("Nothing saved yet. Open a mapping or a mechanism in the corpus and select Save.")
        return
    text, domain = filters("saved", "Search")
    shown = [s for s in saved if domain in (None, s["card"]["domain"]) and matches(text, s["card"]["concept"], s["card"]["abstract_mechanism"], s.get("target_problem", ""))]
    st.caption(f"{len(shown)} of {len(saved)} saved")
    if not shown:
        st.markdown("Nothing matches. Try fewer words or another domain.")
    notes = [f"Saved {when(s['saved'])} " + (f"for: {shorten(s['target_problem'], 90)}" if "target_problem" in s else "from the corpus") for s in shown]
    card_grid("saved", [{"item": s, "note": n} for s, n in zip(shown, notes)])


# Evaluation and settings


def evaluation_page() -> None:
    page_header("Baseline Comparison", "Baseline Comparison", "How the engine compares with plain text similarity, and how scores are calculated.")
    history = store.load("history", [])
    if history:
        current = st.session_state.get("current", {}).get("id")
        start_at = next((i for i, e in enumerate(history) if e["id"] == current), 0)
        entry = st.selectbox("Discovery", history, index=start_at, format_func=lambda e: f"{shorten(e['problem'], 90)} ({when(e['created'])})")
        plain_ids = {b["id"] for b in entry["baseline"]}
        engine = [(r["card"]["concept"], r["transfer_score"], "" if r["id"] in plain_ids else "Not found by plain similarity") for r in entry["ranked"]]
        plain = [(b["concept"], b["raw_score"], "") for b in entry["baseline"]]
        sides = [
            ("Domain Expansion", "Abstract mechanism search, then reasoning. Transferability out of 5.", engine, 5),
            ("Plain similarity", "Raw text similarity with the same embedding model and domains. Similarity out of 1.", plain, 1),
        ]
        for i, (column, (title, about, rows, top)) in enumerate(zip(st.columns(2), sides)):
            with column.container(border=True, key=f"panel_side_{i}", height="stretch"):
                lines = "".join(
                    f'<p>{escape(name)} <b class="mono">{"no score" if score is None else format(score, ".2f")}</b>{bar(score or 0, top)}<small class="m">{note}</small></p>'
                    for name, score, note in rows
                )
                st.html(f'<div class="res"><h2>{title}</h2><p class="m">{about}</p>{lines}</div>')
    else:
        st.markdown("Run a discovery to compare both methods on it.")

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
    page_header("Settings", "Settings", "Added domains and stored data for this installation.")
    st.header("Added domains", anchor=False)
    added = [d for d in domains() if d not in BASE_DOMAINS]
    if not added:
        st.caption("No domains added. Use Add a domain in the sidebar.")
    for d in added:
        cards = corpus()
        kept = [c for c in cards if c["domain"] != d]
        with st.popover(f"Remove {md(label(d))}"):
            st.markdown(f"This permanently removes {len(cards) - len(kept)} mechanisms from the corpus. Stored discoveries keep their results.")
            if st.button("Remove permanently", key=f"remove_{d}", type="primary"):
                save_corpus(kept)
                st.rerun()
    st.header("Stored data", anchor=False)
    for name, what in (("history", "discovery history"), ("saved", "saved mechanisms")):
        count = len(store.load(name, []))
        if not count:
            st.caption(f"No {what} stored.")
            continue
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.popover(f"Clear {what}"):
                st.markdown(f"This permanently deletes {count} record{'s' * (count > 1)}.")
                if st.button("Delete permanently", key=f"clear_{name}", type="primary"):
                    store.save(name, [])
                    if name == "history":
                        new_discovery()
                    st.rerun()
            st.caption(f"{count} stored", width="content")


def about_page() -> None:
    page_header("About Project", "About Project", "What this tool does, how it works and where it falls short.")
    with st.container(border=True, key="panel_about"):
        st.markdown((ROOT / "content/about.md").read_text(encoding="utf-8"))


def text_page(name: str) -> None:
    with st.container(width=720):
        st.markdown((ROOT / f"content/{name}.md").read_text(encoding="utf-8"))


def terms_page() -> None:
    text_page("terms")


def privacy_page() -> None:
    text_page("privacy")
