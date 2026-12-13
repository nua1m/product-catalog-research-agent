# Understanding this project

## A short explanation in your own words

“I built a product catalog assistant around a supplied 63-product catalog.
The external language model interprets a buyer’s request and calls tools.
My Python search combines TF-IDF with keyword and exact-code matching.
The tools check requirements and update a shortlist. I tested the search,
the stored state, and live conversations.”

Use this as a starting point. Explain the decisions you understand and be clear
about the parts you are still learning.

## What SuDu AI supplied

The starter includes catalog/service.py, catalog/__init__.py, data/products.json,
and eval/queries.json. The catalog contains product facts. The service reads them
and provides basic lookups, search, categories, and pagination. The 20 supplied
evaluation queries specify expected IDs. The brief requires four tools, hybrid
retrieval, async work, middleware, a custom state reducer and replace signal,
pinned LangChain and LangGraph versions, evaluations, demos, and a short write-up.

## Follow one request

1. Run chat.py. It loads settings, the catalog, and a local saved session.
2. Type “Do u have any jackets?” The agent receives history, instructions,
   and tool schemas. A schema describes a tool’s name and inputs.
3. GPT-4o-mini, reached through OpenRouter, requests search_products.
   The exact query can vary. The tool also reads the buyer’s message.
4. Our vocabulary normalizes jackets to jacket and adds high visibility vest.
   We wrote this relationship as an explicit rule.
5. TF-IDF weights words using how often they occur in each product and across
   the catalog. Cosine similarity compares query and product vectors.
   Keyword coverage and exact code/name bonuses contribute to the ranking.
6. The vest ranks highly. The decision layer labels it an alternative and
   asks the buyer to choose. The shortlist is still empty.
7. If the buyer accepts the vest and asks for one, the model calls the shortlist
   tool. Python validates the ID and quantity and updates state.
8. Python formats a receipt from catalog prices using decimal arithmetic.
   The terminal saves the completed turn locally.

## Which technology does what?

| Component | Responsibility |
|---|---|
| OpenRouter | API access to the configured external models |
| GPT-4o-mini | Conversation interpretation, tool calls, ordinary replies |
| LangChain create_agent | Connects model, tools, instructions, middleware |
| LangGraph | Runs the workflow and carries state between turns |
| TF-IDF | Local statistical word-based retrieval |
| Keywords and SKUs | Term coverage and precise product-code handling |
| Embedding fallback | External numerical representations for weak matches |
| Python requirement checks | Supported price, material, size, rating rules |
| SQLite session store | Saves completed terminal turns across restarts |

Building the TF-IDF index calculates catalog word weights. We use pretrained
external models for language and embeddings. We have done no GPT fine-tuning.
The optional embedding fallback suggests choices for the buyer.

## Tools and state

search_products searches, browses categories, and compares IDs.
get_product_details returns catalog facts. add_to_shortlist adds quantities
and accepts a removal action. get_shortlist returns items and known totals.

State holds messages, offered IDs, a selected product, and shortlist rows.
A reducer defines how updates combine. Repeated additions sum quantities.
Removal changes one row. A replace update resets the list. Concurrent searches
combine their offered IDs. Conflicting selections clear the chosen product.

Middleware runs around model calls. Ours times calls, renders clarification
choices, asks what clear means, and formats receipts using tool facts.
Async functions can await external work without blocking the event loop.

## Explain the tests honestly

The supplied evaluation measures top-ranked IDs before and after one exact-code
scoring change. Practical checks also evaluate decisions. Scripted-model tests
force known tool calls to check Python behavior reproducibly. Live tests exercise
actual model decisions and inspect reply text and saved state.

The author used the main cases during development. The fresh buyer file contains
additional author-written wording. Independent evidence requires another person’s
questions and labels. Record the commit, model, date, and first-run failures
before changing code in response.

## Explain AI assistance

A candid account for this project is:

“I used Codex extensively to help design, write, review, and test the implementation.
I manually exercised the app and reported failures. I studied the architecture,
reviewed changes, and can demonstrate the behavior and explain its limits.”

Only claim understanding you can demonstrate. Practice reading a tool result and
predicting the resulting shortlist. Be ready to change a test and explain why.

## Practice before the interview

Explain why the RM1.30 gland can beat the RM1.55 gland under a budget.
Explain why one pipe length must satisfy both range bounds.
Explain why the vest needs buyer acceptance for a jacket request.
Demonstrate adding two glands, removing one, restarting, and reading the saved list.
Explain why an unknown price prevents a full total.

## Remaining limits

Requirement parsing covers supported English patterns and catalog evidence.
Unfamiliar wording and attributes can still fail. Sessions restore completed turns.
Interrupted model work restarts from the last saved turn. The local session
database contains conversation text and is excluded from Git. Use one terminal
per session. Revision checks detect stale writes. Independent evaluation remains open.
