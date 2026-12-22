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
| `components.py` | Result rows, the mechanism inspector and labels |
| `store.py` | Saves history, saved mechanisms and settings in `data/` |
| `style.css`, `.streamlit/config.toml` | Layout details and the theme |
| `theme_wipe.html` | Dark/light button with the water-drop wipe |
| `content/` | Terms of service and privacy policy |
| `archive/stitch_ui/` | The earlier Stitch interface, not used |
| `eval/rubric.md` | Scoring rubric, benchmark method and limits |

## Checks

```powershell
python tests/test_pipeline.py
python eval/check_citations.py
python eval/run_eval.py
```

The benchmark makes about 120 Gemini calls the first time, which takes several minutes on the free tier. If some calls fail, run it again; finished ones are saved.

## Demo

1. In **Discover**, choose the emergency room example and select **Discover mechanisms**. Select a result to read its fit, assessment, pilot values, limits and source in the inspector.
2. Select **Edit problem**, set **Look for mechanisms in** to one unrelated domain and run again.
3. Open **Evaluation** to see what plain similarity missed.
4. Try the other two examples, then a problem from the judges.
5. In **Mechanism library**, open **Add or replace mechanisms**, upload a card and run again.
6. Reopen an earlier run from **Recent** or **Discovery history**.

Run the examples once beforehand on the demo machine: results are saved, so they load without calling Gemini. A new problem uses up to six calls, and the free tier limits calls per minute, so leave a short gap between new problems.

## Deploying

On Streamlit Community Cloud, set `GEMINI_API_KEY` and `GEMINI_MODEL` as secrets. Uploaded cards, discovery history and saved mechanisms are files on the server: all visitors share them, and they are lost on restart. Anyone with the link can upload cards and use your Gemini quota, so keep the app private.

Quotes from Wikipedia are used under CC BY-SA 4.0; each card links to its page.
