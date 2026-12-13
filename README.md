# Product Catalog Research Agent

A terminal chat agent that searches a 63-product catalog, lists products by category, asks for clarification when results are close, gives product details, and keeps a shortlist across turns. This is my solution to the [SuDu AI pre-task](https://aserious.sg.larksuite.com/wiki/QHfOwNb3piODiFkysMRlJhklgFf). The `catalog/` and `data/` files came from the [starter kit](https://github.com/aseriousco/product-catalog-kit) and were not changed.

Search combines local TF-IDF, keyword matching, unit and SKU normalization, and a small product vocabulary. Weak local matches can use [OpenRouter embeddings](https://openrouter.ai/docs/api/api-reference/embeddings/create-embeddings) to suggest alternatives. An embedding-only match never auto-selects a product.

## Requirements

- Python 3.10 or newer (tested with Python 3.11)
- An OpenRouter API key and a model that supports tool calling

## Setup and run

From the project directory, run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and replace the placeholder with your key from [OpenRouter Keys](https://openrouter.ai/settings/keys). Keep `.env` private; Git ignores it. The default model is `openai/gpt-4o-mini`. Change `OPENROUTER_MODEL` in `.env` to use another OpenRouter model that supports tool calling.

```powershell
.\.venv\Scripts\python.exe chat.py
```

On macOS or Linux, activate the virtual environment with `source .venv/bin/activate`, install with `python -m pip install -r requirements.txt`, copy `.env.example` to `.env`, then run `python chat.py`.

Try: `Do you have electrical items?` (lists all nine products in the catalog's `Electrical` and `Electricals` categories), `What items do u have?` (lists categories and counts, then lets you choose one), `Find a jacket` (offers a high visibility vest as an alternative), or `Find a hex bolt`, choose an ID from the list, `Add 2 of P-0001`, `Add 3 more of P-0001`, and `Show my shortlist`. Type `exit` to quit. The default terminal session resumes its saved messages and shortlist after a restart. Completed turns are saved locally in .sessions/chats.sqlite3. To remove a whole row, ask `Remove P-0001 from my shortlist`. To reduce its quantity, ask `Remove one of P-0001`. The existing `add_to_shortlist` tool accepts `action="remove"` for these edits.

## Saved sessions and clear commands

Run `python chat.py --session workshop` to start or resume a named chat.
Run `python chat.py --new` to start a separate empty chat. The app prints its name.
Within the terminal, `clear` asks what you mean. `clear screen` clears the display,
`clear shortlist` empties the saved shortlist, and `new chat` starts a fresh session.
Resume an older chat using its printed name and --session. Completed turns are
saved after every successful answer. Failed or interrupted work can be retried
from the last saved turn. Use one terminal per session.

## Verification

To try the size check, ask `Do you have size 11 safety boots?`. The chat offers the catalog's size 7 boots and waits for your choice. Start a fresh chat and ask `How much is 0090013?` to try an exact ID with leading zeros.

```powershell
.\.venv\Scripts\python.exe verify_catalog.py
.\.venv\Scripts\python.exe evaluate.py
.\.venv\Scripts\python.exe evaluate_real_world.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

`verify_catalog.py` checks the supplied service. `evaluate.py` runs the 20 supplied queries before and after one scoring change. `evaluate_real_world.py` reports two scores: retrieval on 22 practical queries and decisions on 41 additional questions. A decision passes when both the action and its product IDs or categories match the label. Failures print the query and return a nonzero exit code. The offline tests also exercise all 63 IDs and a shortlist request for an incompatible size. These are development checks. Independent buyer evaluation is still open.

Run the live buyer checks with an OpenRouter key:

```powershell
.\.venv\Scripts\python.exe evaluate_chats.py
```

The fourteen conversations in `eval/buyer_chats.json` check reply text and shortlist contents after every turn, plus the selected ID where relevant. They include panel comparisons, material exclusions, pipe length ranges, RM receipts and missing prices. A mixed shortlist shows the priced subtotal and identifies items whose prices are unavailable. For example, ask "Compare P-0032 and P-0033 on wattage and price", then "Add one of the cheaper panel". To try independently written questions, pass another JSON file with the same structure. Each run makes live API calls and can incur charges.

Additional author-written questions can be run with
`python evaluate_chats.py eval/fresh_buyer_chats.json`.
See EVALUATION.md for provenance, results, and an independent review procedure.
See INTERVIEW_GUIDE.md for the architecture walkthrough and AI-assistance disclosure.

## Files

| Path | Purpose |
|---|---|
| `app/search.py` | TF-IDF plus keyword ranking and confidence decisions |
| `app/vocabulary.py`, `app/semantic.py` | Trade terms, normalization, optional embedding fallback |
| `app/state.py` | LangGraph state and custom shortlist reducer |
| `app/tools.py` | Four model-facing tools and compact responses |
| `app/agent.py` | LangChain `create_agent`, OpenRouter model, middleware |
| `chat.py` | Interactive terminal chat |
| `record_demos.py` | Recreate the three live transcripts (uses OpenRouter) |
| `evaluate.py`, `evaluate_real_world.py`, `verify_catalog.py` | Retrieval and behavior evaluation; service contract check |
| `WRITEUP.md` | Design choices, findings, and results |
| `demos/` | Three short example transcripts |

This project uses `langchain==1.0.4` and `langgraph==1.0.3` as required. `langgraph-prebuilt==1.0.2` is also pinned because a newer prebuilt release failed to import with LangGraph 1.0.3 in this environment. The OpenRouter connection uses LangChain's OpenAI-compatible client and the OpenRouter base URL.
