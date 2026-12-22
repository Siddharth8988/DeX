import json

import altair as alt
import streamlit as st

from baseline import search_baseline
from ingest import CORPUS_PATH, ROOT, VALID_DOMAINS, build_index, get_model, merge_records
from reasoner import WEIGHTS, discover

DOMAINS = {
    "healthcare_and_medicine": "Healthcare & Medicine",
    "transportation_and_logistics": "Transportation & Logistics",
    "computer_networking": "Computer Networking",
    "biology_and_ecology": "Biology & Ecology",
    "manufacturing_and_industrial": "Manufacturing & Industrial",
}
assert set(DOMAINS) == VALID_DOMAINS
DIMENSIONS = {"F": "Functional", "S": "Structural", "C": "Constraints", "A": "Assumptions", "E": "Evidence"}
BASIS = {"calculated": "Calculated from your numbers", "cited": "Cited in source", "user_input": "From your problem", "proposed": "Proposed starting value"}
STATUS_COLOR = {"Strong Proposed": "blue", "Speculative Proposed": "violet", "Rejected / Weak Analogy": "gray", "Not evaluated": "red"}
PRESETS = {
    "ER surge": ("healthcare_and_medicine", "Our emergency room has 20 beds, but 45 patients arrive in the 3 busiest evening hours and waits exceed 4 hours. How can we shorten waits without adding staff?"),
    "Malware spread": ("computer_networking", "Malware spreads from machine to machine across our 2,000 office computers and we can only patch 300 per day. How do we stop it spreading?"),
    "Cold furnace feed": ("manufacturing_and_industrial", "Our furnace exhaust leaves at 600 C while incoming material enters at 20 C and must be heated with gas. How can we cut fuel use?"),
}
ALL = "all"

st.set_page_config(page_title="DOMAIN EXPANSION", page_icon=":material/hub:", layout="wide")
with st.container(key="theme_wipe"):
    st.html(ROOT / "theme_wipe.html", unsafe_allow_javascript=True)
st.html("""<style>
[class*="st-key-card"] { background: light-dark(#FFFFFF, #131C31); border-radius: 16px; }
[class*="st-key-mech"] { background: light-dark(#EEF3F8, #070B14); }
[class*="st-key-mech"] p { font-family: "Space Mono", monospace; font-size: 13px; }
[class*="st-key-filter"] button { background: light-dark(#FFFFFF, #131C31); border-color: transparent; }
[class*="st-key-filter"] button, [class*="st-key-filter"] button * { justify-content: flex-start; text-align: left; }
</style>""")
st.logo(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 230 40">
    <style>.t{fill:#172B4D}.s{fill:#475569}@media(prefers-color-scheme:dark){.t{fill:#F1F5F9}.s{fill:#94A3B8}}</style><rect width="40" height="40" rx="8" fill="#2563EB"/>
    <g stroke="#fff" stroke-width="2"><path d="M20 20L10 12M20 20L30 12M20 20L20 32"/></g>
    <g fill="#fff"><circle cx="20" cy="20" r="5"/><circle cx="10" cy="12" r="3"/><circle cx="30" cy="12" r="3"/><circle cx="20" cy="32" r="3"/></g>
    <text x="50" y="18" class="t" font-family="sans-serif" font-size="15" font-weight="600">DOMAIN EXPANSION</text>
    <text x="50" y="34" class="s" font-family="monospace" font-size="11">Discover beyond boundaries</text></svg>""",
    size="large",
)


@st.cache_resource(show_spinner="Loading the embedding model. This takes up to a minute on first start...")
def prepare() -> None:
    get_model()
    build_index()


def md(text: str) -> str:
    """Show model and corpus text literally: no LaTeX, links or images from untrusted text."""
    for ch in "\\$[]*_`<~:":
        text = text.replace(ch, "\\" + ch)
    return text


def score_text(r: dict) -> str:
    return "–" if r["transfer_score"] is None else f"{r['transfer_score']:.2f} / 5"


def use_preset(name: str) -> None:
    st.session_state.target, st.session_state.query = PRESETS[name]
    st.session_state.source = ALL


@st.dialog("Mapping details", width="large")
def inspect(r: dict) -> None:
    st.header(md(r["source_concept"]))
    st.caption(f"{DOMAINS[r['source_domain']]} → {DOMAINS[r['target_domain']]}")
    st.markdown(f"**Target problem:** {md(r['target_problem'])}")
    st.badge(f"{r['validation_status']} · {score_text(r)}", color=STATUS_COLOR[r["validation_status"]])
    st.markdown(f"**Mapped mechanism:** {md(r['mapped_mechanism'])}")
    st.markdown("**How the parts correspond**")
    st.table([{"In the source": md(m["source"]), "In your problem": md(m["target"])} for m in r["mapping"]])
    st.markdown("**What to do**")
    st.markdown("\n".join(f"{i}. {md(s)}" for i, s in enumerate(r["steps"], 1)))
    st.markdown("**Values to start with**")
    st.table([{"Parameter": md(p["name"]), "Value": md(p["value"]), "Where it comes from": BASIS[p["basis"]] + (f": {md(p['calculation'])}" if p["basis"] == "calculated" else ""), "Note": md(p["note"])} for p in r["parameters"]])
    st.markdown(f"**How to tell if it works:** {md(r['metric'])}")
    st.markdown("**Why it got this score**")
    st.table([
        {"Dimension": f"{k} · {DIMENSIONS[k]}", "Score": f"{r['subscores'][k]} / 5", "Weight": f"{w:.0%}", "Reason": md(r["score_reasons"][k])}
        for k, w in WEIGHTS.items()
    ])
    st.markdown(f"**Assumptions:** {md(r['assumptions'])}")
    st.warning(f"**Where the analogy breaks down:** {md(r['limitations'])}", icon=":material/warning:")
    st.markdown(f"**Evidence for the source mechanism:** “{md(r['evidence_excerpt'])}”")
    st.link_button(r["evidence_title"], r["evidence_url"], icon=":material/open_in_new:")
    st.caption(f"This is a proposal, not a proven result: the evidence covers the source field only. Reasoning: {r['mode']}")


def result_card(rank: int, r: dict) -> None:
    with st.container(border=True, key=f"card_{rank}", height="stretch"):
        with st.container(horizontal=True, horizontal_alignment="distribute"):
            st.caption(f"#{rank} · {DOMAINS[r['source_domain']]}", width="content")
            st.badge(r["validation_status"], color=STATUS_COLOR[r["validation_status"]])
        st.subheader(md(r["source_concept"]))
        if r["transfer_score"] is None:
            st.error(f"Gemini did not evaluate this candidate, so it has no score. Run discovery again to retry. ({md(r['error'])})")
            return
        st.progress(r["transfer_score"] / 5, text=f"Transferability score: {score_text(r)}")
        with st.container(border=True, key=f"mech_{rank}"):
            st.caption("Mapped mechanism")
            st.markdown(md(r["mapped_mechanism"]))
        st.markdown(md(r["transfer_rationale"]))
        first = min(r["parameters"], key=lambda p: list(BASIS).index(p["basis"]), default=None)
        if first:
            st.markdown(f"**{md(first['name'])}:** {md(first['value'])} · {BASIS[first['basis']]}")
        st.space("stretch")
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.caption("Live Gemini evaluation" if r["mode"].startswith("live") else "Saved Gemini evaluation", width="content")
            st.button("Inspect mapping", key=f"inspect_{rank}", icon=":material/arrow_forward:", on_click=inspect, args=(r,))


def score_chart(ranked: list[dict]) -> None:
    rows = [
        {"Rank": f"#{i}", "Concept": r["source_concept"], "Transferability": r["transfer_score"], "Text similarity": r["retrieval_score"], "Status": r["validation_status"]}
        for i, r in enumerate(ranked, 1) if r["transfer_score"] is not None
    ]
    if not rows:
        return
    with st.container(border=True, key="card_chart"):
        st.subheader("Transferability vs. similarity")
        st.caption("Numbers match the ranked cards below. Higher means a better transfer. Further left means less obviously similar to your problem.")
        base = alt.Chart(alt.Data(values=rows)).encode(
            x=alt.X("Text similarity:Q", scale=alt.Scale(zero=False, padding=60), axis=alt.Axis(tickCount=6), title="Embedding similarity to your problem"),
            y=alt.Y("Transferability:Q", scale=alt.Scale(domain=[0, 5]), title="Transferability (0–5)"),
            tooltip=["Concept:N", "Transferability:Q", "Text similarity:Q", "Status:N"],
        )
        status = alt.Scale(domain=list(STATUS_COLOR)[:3], range=["#3B82F6", "#6366F1", "#64748B"])
        points = base.mark_point(size=160, filled=True, opacity=1).encode(
            color=alt.Color("Status:N", scale=status, legend=alt.Legend(orient="top", title=None)),
            shape=alt.Shape("Status:N", legend=None, scale=alt.Scale(domain=list(STATUS_COLOR)[:3])),
        )
        labels = base.mark_text(dx=22, fontSize=14, fontWeight="bold").encode(text="Rank:N", color=alt.Color("Status:N", scale=status))
        st.altair_chart((points + labels).properties(background="transparent"), height=280, alt=f"Best transfer: {rows[0]['Concept']} at {rows[0]['Transferability']} out of 5")


def workspace() -> None:
    st.title("Discover solutions beyond your domain.")
    st.caption("Connect ideas from unrelated fields to discover innovative solutions. Every result is a proposal, not a proven fix.")

    with st.container(border=True, key="card_form"):
        st.subheader("Problem formulation & transfer scope", icon=":material/psychology:")
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption("Examples:", width="content")
            for name in PRESETS:
                st.button(name, on_click=use_preset, args=(name,), size="small")
        st.text_area("Describe the problem. Include your real numbers to get specific values back.", key="query", max_chars=600, height=100)
        c1, c2, c3, c4 = st.columns([3, 3, 2, 2], vertical_alignment="bottom")
        c1.selectbox("Target domain", list(DOMAINS), key="target", format_func=DOMAINS.get)
        sources = [ALL] + [d for d in DOMAINS if d != st.session_state.target]
        c2.selectbox("Source domain", sources, key="source", format_func=lambda d: DOMAINS.get(d, "All unrelated domains (4)"))
        c3.selectbox("Results", [3, 4, 5], key="top_k", format_func=lambda k: f"Top {k}")
        run = c4.button("Run discovery", type="primary", icon=":material/bolt:", width="stretch")

    if run:
        query = st.session_state.query.strip()
        if not query:
            st.error("Describe a problem first.")
        else:
            target, top_k = st.session_state.target, st.session_state.top_k
            source = None if st.session_state.source == ALL else st.session_state.source
            with st.spinner("Retrieving mechanisms and asking Gemini to evaluate each one..."):
                st.session_state.ranked = discover(query, target, source, top_k)
                st.session_state.baseline = search_baseline(query, top_k, source, target)

    ranked = st.session_state.get("ranked", [])
    scores = [r["transfer_score"] for r in ranked if r["transfer_score"] is not None]
    cards = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    with st.grid(4):
        st.metric("Indexed mechanisms", len(cards), border=True)
        st.metric("Supported domains", len(DOMAINS), border=True)
        st.metric("Results shown", len(ranked), border=True)
        st.metric("Average transferability", f"{sum(scores) / len(scores):.2f} / 5" if scores else "–", border=True)

    if not ranked:
        st.caption("Run discovery to see ranked mechanisms here.")
        return
    st.header("Ranked discoveries")
    st.caption(f"For: {md(ranked[0]['target_problem'])} · {DOMAINS[ranked[0]['target_domain']]}")
    score_chart(ranked)
    for i in range(0, len(ranked), 2):
        for col, (rank, r) in zip(st.columns(2), enumerate(ranked[i : i + 2], i + 1)):
            with col:
                result_card(rank, r)


def baseline_page() -> None:
    st.title("Baseline comparison")
    st.caption("Plain text similarity uses the same embedding model and the same candidates. It has no mechanism abstraction and no reasoning.")
    ranked, base = st.session_state.get("ranked", []), st.session_state.get("baseline", [])
    if ranked:
        base_ids = {b["id"] for b in base}
        st.header("Your last query")
        st.caption(md(ranked[0]["target_problem"]))
        left, right = st.columns(2)
        with left.container(border=True, key="card_base", height="stretch"):
            st.subheader("Plain similarity")
            for i, b in enumerate(base, 1):
                st.markdown(f"{i}. **{md(b['concept'])}** · similarity {b['raw_score']:.2f}")
        with right.container(border=True, key="card_engine", height="stretch"):
            st.subheader("Discovery engine")
            for i, r in enumerate(ranked, 1):
                missed = "" if r["id"] in base_ids else " :blue-badge[Missed by baseline]"
                st.markdown(f"{i}. **{md(r['source_concept'])}** · {score_text(r)}{missed}")
    else:
        st.info("Run a discovery first to compare the two on your own problem.")

    results_path = ROOT / "eval/results.json"
    if not results_path.exists():
        st.warning("No benchmark results yet. Run `python eval/run_eval.py`.")
        return
    results = json.loads(results_path.read_text(encoding="utf-8"))
    st.header(f"Benchmark on {results['queries']} fixed problems")
    labels = {
        "baseline_raw": "Plain similarity, same domain allowed",
        "baseline_cross_domain": "Plain similarity, other domains only (fair comparison)",
        "engine_retrieval_only": "Engine, retrieval only",
        "engine_full": "Engine, retrieval and reasoning",
    }
    st.table([{"Method": labels[n], "Right answer in top 3": f"{m['hit@3']:.0%}", "Ranking quality (MRR@3)": f"{m['mrr@3']:.2f}"} for n, m in results["summary"].items()])
    st.caption("We wrote the problems and the expected answers ourselves, so treat this as a small sanity check. The method is in eval/rubric.md.")
    names = {c["id"]: c["concept"] for c in json.loads(CORPUS_PATH.read_text(encoding="utf-8"))}
    show = lambda ids: ", ".join(names.get(i, i) for i in ids)
    st.dataframe(
        [{"Problem": r["query"], "Expected": show(r["expected"]), "Baseline top 3": show(r["top3"]["baseline_cross_domain"]), "Engine top 3": show(r["top3"]["engine_full"])} for r in results["rows"]],
        alt="Expected and returned mechanisms for each benchmark problem",
    )


def corpus_page() -> None:
    st.title("Knowledge corpus")
    cards = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    st.caption(f"{len(cards)} mechanisms, each with a source and a supporting quote.")
    if notice := st.session_state.pop("notice", None):
        st.success(notice[0])
        if notice[1]:
            st.warning("Skipped:\n" + "\n".join(f"- {md(e)}" for e in notice[1]))
    st.dataframe(
        [{"ID": c["id"], "Domain": DOMAINS[c["domain"]], "Concept": c["concept"], "Mechanism": c["abstract_mechanism"], "Quote": c["citation_excerpt"], "Source": c["source_url"]} for c in cards],
        column_config={"Source": st.column_config.LinkColumn()},
        alt="All mechanism cards with their sources",
    )
    st.download_button("Download corpus JSON", CORPUS_PATH.read_bytes(), "mechanisms.json", "application/json", icon=":material/download:")
    with st.container(border=True, key="card_upload"):
        st.subheader("Add or replace cards")
        st.caption("Upload one card or a list. A card with an existing ID replaces it. Use the downloaded file as the template.")
        uploaded = st.file_uploader("Mechanism cards (JSON)", type=["json"], max_upload_size=2)
        if st.button("Apply and re-index", type="primary", disabled=uploaded is None):
            try:
                incoming = json.loads(uploaded.getvalue().decode("utf-8-sig"))
            except ValueError as exc:
                st.error(f"That file is not valid JSON: {exc}")
                return
            merged, accepted, errors = merge_records(cards, incoming if isinstance(incoming, list) else [incoming])
            if not accepted:
                st.error("No cards were added:\n" + "\n".join(f"- {md(e)}" for e in errors))
                return
            CORPUS_PATH.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
            build_index()
            st.session_state.notice = (f"Added or replaced {accepted} card(s). {len(merged)} are now indexed.", errors)
            st.rerun()


def about_page() -> None:
    st.title("About the project")
    st.markdown("""
1. **Retrieve.** Your problem is embedded and compared with the abstract mechanism of every card outside your domain.
2. **Reason.** Gemini evaluates the closest candidates one by one. It scores five dimensions and must give a reason for each.
3. **Score.** Python, not Gemini, calculates the weighted total from those five scores.
4. **Check.** Python redoes every calculation and looks up every cited number. A value that fails is relabelled as proposed.
""")
    st.header("Scoring rubric")
    asks = {"F": "Does it fix the cause of the problem?", "S": "Does each part have a counterpart?", "C": "Do its operating conditions hold in the target?", "A": "How much is untested?", "E": "Does the quoted source measure an outcome?"}
    st.table([{"Dimension": f"{k} · {DIMENSIONS[k]}", "Question": asks[k], "Weight": f"{w:.0%}"} for k, w in WEIGHTS.items()])
    st.markdown("**3.8 or more:** Strong Proposed · **2.8 to 3.79:** Speculative Proposed · **below 2.8:** Rejected / Weak Analogy")
    st.warning("Scores are structured judgements, not probabilities. No transfer shown here has been tested in the target field.")


prepare()
st.session_state.setdefault("query", PRESETS["ER surge"][1])
st.session_state.setdefault("target", PRESETS["ER surge"][0])
# Widget values are dropped when another page is shown; re-assigning keeps the form filled in.
for key in ("query", "target", "source", "top_k"):
    if key in st.session_state:
        st.session_state[key] = st.session_state[key]

page = st.navigation([
    st.Page(workspace, title="Discovery workspace", icon=":material/science:", default=True),
    st.Page(baseline_page, title="Baseline comparison", icon=":material/compare_arrows:", url_path="baseline"),
    st.Page(corpus_page, title="Knowledge corpus", icon=":material/database:", url_path="corpus"),
    st.Page(about_page, title="About project", icon=":material/info:", url_path="about"),
])
with st.sidebar.container(gap="xsmall"):
    st.caption("Source domain · cards indexed")
    all_cards = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    for d, label in DOMAINS.items():
        count = sum(c["domain"] == d for c in all_cards)
        st.button(
            f"{label} · {count}", key=f"filter_{d}", width="stretch", disabled=d == st.session_state.target,
            on_click=lambda d=d: st.session_state.update(source=ALL if st.session_state.get("source") == d else d),
            help="This is your target domain" if d == st.session_state.target else "Search only this domain, or click again for all",
        )
page.run()
