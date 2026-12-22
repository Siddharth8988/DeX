import streamlit as st

import store
import views
from components import shorten, md, when
from ingest import ROOT

st.set_page_config(page_title="Domain Expansion", page_icon=":material/account_tree:", layout="wide")
st.html(ROOT / "style.css")
with st.container(key="theme_wipe"):
    st.html(ROOT / "theme_wipe.html", unsafe_allow_javascript=True)
st.logo(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 190 28"><rect x="1" y="5" width="12" height="12" fill="none" stroke="#2B2A27" stroke-width="2"/>
    <rect x="8" y="12" width="12" height="12" fill="#2F5D8C"/><text x="30" y="20" fill="#2B2A27" font-family="'IBM Plex Sans','Segoe UI',sans-serif" font-size="17" font-weight="600">Domain Expansion</text></svg>""",
    size="medium",
)

state = st.session_state
# Streamlit drops widget values when a page without that widget is shown; re-assigning keeps them.
for key, default in {"problem": "", "context": "", "target": None, "source": None}.items():
    state[key] = state.get(key, default)

pages = {
    "discover": st.Page(views.discover_page, title="Discover", default=True),
    "history": st.Page(views.history_page, title="Discovery history", url_path="history"),
    "library": st.Page(views.library_page, title="Mechanism library", url_path="library"),
    "saved": st.Page(views.saved_page, title="Saved mechanisms", url_path="saved"),
    "evaluation": st.Page(views.evaluation_page, title="Evaluation", url_path="evaluation"),
    "settings": st.Page(views.settings_page, title="Settings", url_path="settings"),
}
state.pages = pages
legal = [
    st.Page(views.terms_page, title="Terms of service", url_path="terms", visibility="hidden"),
    st.Page(views.privacy_page, title="Privacy policy", url_path="privacy", visibility="hidden"),
]
page = st.navigation([*pages.values(), *legal], expanded=True)

with st.sidebar:
    if st.button("New discovery", width="stretch", key="new_discovery"):
        views.new_discovery()
        st.switch_page(pages["discover"])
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
