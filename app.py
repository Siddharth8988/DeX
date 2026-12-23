import streamlit as st

import store
import views
from components import ICONS, domains, label, md, shorten, when
from ingest import ROOT

st.set_page_config(page_title="Domain Expansion", page_icon=":material/account_tree:", layout="wide")
st.html(ROOT / "style.css")
with st.container(key="theme_wipe"):
    st.html(ROOT / "theme_wipe.html", unsafe_allow_javascript=True)
st.logo(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 236 40"><g fill="none" stroke="#873F32" stroke-width="2" stroke-linecap="round"><path d="M8 10l12 10L32 8M20 20l-7 13M20 20l13 10"/>
    <g fill="#ECE5DA"><circle cx="8" cy="10" r="3.4"/><circle cx="20" cy="20" r="4.2"/><circle cx="32" cy="8" r="3.4"/><circle cx="13" cy="33" r="3.4"/><circle cx="33" cy="30" r="3.4"/></g></g>
    <g font-family="'Inter Tight',Inter,'Segoe UI',sans-serif"><text x="46" y="18" fill="#29241F" font-size="17" font-weight="800">Domain Expansion</text><text x="46" y="34" fill="#675D53" font-size="11">Cross-Domain AI Discovery Engine</text></g></svg>""",
    size="large",
)

state = st.session_state
# Streamlit drops widget values when a page without that widget is shown; re-assigning keeps them.
for key, default in {"problem": "", "context": "", "target": None, "source": None}.items():
    state[key] = state.get(key, default)

pages = {
    "discover": st.Page(views.discover_page, title="Discovery Workspace", icon=":material/home:", default=True),
    "evaluation": st.Page(views.evaluation_page, title="Baseline Comparison", icon=":material/compare_arrows:", url_path="evaluation"),
    "library": st.Page(views.library_page, title="Knowledge Corpus", icon=":material/table_rows:", url_path="library"),
    "history": st.Page(views.history_page, title="Discovery History", icon=":material/history:", url_path="history"),
    "saved": st.Page(views.saved_page, title="Saved Mechanisms", icon=":material/bookmark:", url_path="saved"),
    "settings": st.Page(views.settings_page, title="Settings", icon=":material/settings:", url_path="settings"),
    "about": st.Page(views.about_page, title="About Project", icon=":material/info:", url_path="about"),
}
state.pages = pages
legal = [
    st.Page(views.terms_page, title="Terms of service", url_path="terms", visibility="hidden"),
    st.Page(views.privacy_page, title="Privacy policy", url_path="privacy", visibility="hidden"),
]
page = st.navigation([*pages.values(), *legal], expanded=True)

if views.use_added_domain():
    st.switch_page(pages["discover"])

with st.sidebar:
    if st.button("New discovery", width="stretch", key="new_discovery"):
        views.new_discovery()
        st.switch_page(pages["discover"])
    with st.container(gap=None, key="sidebar_domains"):
        st.caption("Domain Library")
        for i, d in enumerate(domains()):
            if st.button(md(label(d)), key=f"domain_link_{i}", type="tertiary", width="stretch", icon=f":material/{ICONS.get(d, 'category')}:"):
                state.domain_library = d
                st.switch_page(pages["library"])
    if st.button("Add a domain", width="stretch", key="add_domain", icon=":material/add:"):
        views.add_domain_dialog()
    recent = store.load("history", [])[:8]
    with st.container(gap=None, key="recent"):
        st.caption("Recent")
        if not recent:
            st.caption("Completed discoveries appear here.")
        for entry in recent:
            current = state.get("current", {}).get("id") == entry["id"]
            with st.container(key=f"recent_{'current' if current else 'item'}_{entry['id']}", gap=None):
                if st.button(md(shorten(entry["problem"], 58)), key=f"recent_open_{entry['id']}", type="tertiary", wrap=True):
                    views.open_discovery(entry)
                    st.switch_page(pages["discover"])
                st.caption(when(entry["created"]))
    with st.container(horizontal=True, key="legal"):
        for p in legal:
            st.page_link(p)

page.run()
views.prepare()  # after the page is drawn, so a cold start never shows a blank screen
