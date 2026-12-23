# DOMAIN EXPANSION

*Discover beyond boundaries.*

Describe a problem in one field and get mechanisms from other fields that might solve it. Each result has a mapping, concrete steps, values, limits and a cited source. All results are **proposed**, never proven.

## Set up (Windows, Python 3.11 or later)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Put your Gemini API key in `.env`, then start the app:

```powershell
streamlit run app.py --server.address localhost
```

The first start downloads an embedding model of about 90 MB.

## How it works

| File | Job |
|---|---|
| `corpus/mechanisms.json` | 25 mechanism cards in five domains, each with a source and quote |
| `ingest.py` | Validates cards and builds the embeddings |
| `baseline.py` | Plain text similarity, for comparison |
| `retriever.py` | Finds the closest mechanisms outside the target domain |
| `reasoner.py` | Gemini scores and explains; Python checks values and calculates the total |
| `app.py` | Starts the interface: navigation and recent discoveries |
| `views.py` | One function per page |
| `components.py` | Result cards, the mapping dialog and labels |
| `domain_corpus.py` | Builds cited cards for any added domain from Wikipedia |
| `store.py` | Saves history, saved mechanisms and settings in `data/` |
| `style.css`, `.streamlit/config.toml` | Layout details and the theme |
| `theme_wipe.html` | Dark/light button with the water-drop wipe |
| `discovery_animation.html` | Animation shown while a discovery runs |
| `content/` | About page, terms of service and privacy policy |
| `archive/` | The two earlier interfaces, not used |
| `eval/rubric.md` | Scoring rubric, benchmark method and limits |

## Checks

```powershell
python tests/test_pipeline.py
python eval/check_citations.py
python eval/run_eval.py
```

The benchmark makes about 120 Gemini calls the first time, which takes several minutes on the free tier. If some calls fail, run it again; finished ones are saved.

## Adding a domain

Select **Add a domain** in the sidebar and type any field, such as aviation safety. Gemini names well-known mechanisms, the articles are fetched from Wikipedia, and Gemini fills in the cards. Python keeps a card only if its quote is found in the article. If a problem is already in the form, the new domain is searched for it straight away.

This uses two Gemini calls, plus up to six for the discovery. Remove an added domain in **Settings**. Remove added domains before running the benchmark, because it searches the whole corpus.

## Demo

1. In **Discovery Workspace**, select **Load example**, then **Run Discovery**. Open **View mapping** to read the fit, assessment, pilot values, limits and source.
2. Ask a judge to name a field, then select **Add a domain**. The same problem is searched in the new field.
3. Open **Baseline Comparison** to see what plain similarity missed.
4. Try a problem from the judges.
5. In **Knowledge Corpus**, open **Add or replace mechanisms**, upload a card and run again.
6. Reopen an earlier run from **Recent** or **Discovery History**.

Run the examples once beforehand on the demo machine: results are saved, so they load without calling Gemini. A new problem uses up to six calls, and the free tier limits calls per minute, so leave a short gap between new problems.

## Deploying

On Streamlit Community Cloud, set `GEMINI_API_KEY` and `GEMINI_MODEL` as secrets. Uploaded cards, added domains, discovery history and saved mechanisms are files on the server: all visitors share them, and they are lost on restart. Anyone with the link can upload cards and use your Gemini quota, so keep the app private.

Quotes from Wikipedia are used under CC BY-SA 4.0; each card links to its page.
