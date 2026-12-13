# Evaluation evidence and how to extend it

## Recorded checks

These results were obtained on the working tree for the session-persistence and
jacket-alternative changes, using Python 3.11 and the pinned dependencies.
The configured live model was openai/gpt-4o-mini through OpenRouter.

| Check | Result | What it measures |
|---|---|---|
| Supplied retrieval queries | 19/20 before, 20/20 after | One exact-code bonus change; TORQMAX is the before failure |
| Practical retrieval | 22/22 | Expected top product or no result |
| Decision cases | 41/41 | Decision status and the corresponding products |
| Offline tests | 28/28 | State, quantities, concurrency, commands, and process restart |
| Main live conversations | 31/31 turns | Replies, selected IDs, and shortlist quantities |
| Fresh author-written chats | 4/4 turns on first run | Additional wording for exclusion, maximum power, pipe length, and vest alternatives |

The fresh cases were written after the behavioral changes and before their live
run. The code was not tuned in response to those four results. The same author
wrote the software and expectations, so independent validation remains open.
The tests assert specific reply facts and state. Passing them leaves other
wording and untested attributes open to evaluation.

The real CLI was also stopped and restarted in two Python processes. A saved
two-unit gland shortlist returned with RM2.60. Bare clear preserved it. Clear
shortlist emptied it, and new chat began a separate empty session. The offline
restart test verifies saved messages, IDs, quantities, and stale-write detection.

## Reproduce the checks

Run from the repository directory with the virtual environment's Python.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe verify_catalog.py
.\.venv\Scripts\python.exe evaluate.py
.\.venv\Scripts\python.exe evaluate_real_world.py
.\.venv\Scripts\python.exe evaluate_chats.py
.\.venv\Scripts\python.exe evaluate_chats.py eval/fresh_buyer_chats.json
```

The last two commands make live API requests using the reviewer's OpenRouter key.
Their wording can vary between runs. Each script returns a failing exit code
when its assertions fail, except evaluate.py which prints before/after results
for inspection. The offline retrieval tests independently check its current ranking.

## Independent buyer review procedure

1. Freeze a commit with git rev-parse HEAD. Record the model setting and test date.
2. Ask another person to write buyer questions and expected outcomes using the
   catalog, without showing them the vocabulary rules or existing test questions.
3. Put the cases in a separate JSON file using the buyer_chats.json structure.
   Each scenario has a name and turns. Each turn specifies ask, answer patterns,
   shortlist ID-to-quantity mappings, and optionally selected and exact RM amounts.
4. Run evaluate_chats.py with that file path. Keep the first output, including
   failures, before making any changes. Manually check the full replies too.
5. Report the number of scenarios, turns, incorrect selections, incorrect saved
   quantities, and exceptions. If code is changed using those failures, keep the
   cases as regression tests and obtain new independent questions for the next run.

## Supported scope and limits

The catalog has 63 products. The parser supports documented English measurement,
price, and material patterns. It can miss unfamiliar wording. Semantic fallback
uses a heuristic threshold. Session persistence restores completed turns and
does not resume partially executed model work. The local database contains chat
text and is excluded from Git. Use one terminal per named session.
