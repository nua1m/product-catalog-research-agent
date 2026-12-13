# Product Catalog Research Agent — write-up

## 1. Search, scoring, and confidence

I rank the 63 rows with TF-IDF cosine similarity over names, categories, and descriptions, plus keyword coverage of names and SKUs. Both use case folding, unit normalization (`6.0mm` = `6mm`), and stop-word removal. A small, inspectable vocabulary expands trade terms: “jacket” adds “high visibility vest.” These are search terms, never product-ID mappings.

The score is `0.55 × TF-IDF + 0.45 × keyword + 0.50 exact-name-or-code + 0.50 extra exact-code + 0.08 both-strategies`. It ranks candidates; it is **not a probability**. A unique exact match auto-selects. Otherwise auto-selection needs score ≥ 0.68 and a gap ≥ 0.16 over the runner-up. Below 0.25 means no result. Close matches return up to five IDs with the tool’s clarification question. “Jacket” and “jackets” offer the vest as an alternative requiring buyer agreement; “hex bolt” asks which bolt.

When local search is weak (top score < 0.55), the async tool can use OpenRouter embeddings. A similarity ≥ 0.50 can suggest alternatives, but **never auto-selects** them. The user may say “none.” This helps with unfamiliar wording such as “orange protective clothing.” If the API fails, local search still works. Clear local matches avoid this extra network call.

Exact ID lookups preserve leading zeros. Category queries use catalog labels. For a constrained product search, the agent ranks product terms, checks relevant candidates against the buyer’s limits, then makes a confidence decision. This lets the RM1.30 PG16 gland surface when the higher-ranked RM1.55 gland exceeds a budget. Unit prices, sizes, metric lengths and electrical ratings support comparisons. For example, 36 W satisfies “at least 30 watts.” Missing evidence leads to clarification or an alternative. The shortlist tool checks requirements again when adding an item.

Every tool result fits within 2,000 characters. Search returns compact rows; details truncate descriptions to 450 characters because one supplied description is 3,635 characters. Receipts use decimal catalog prices. The displayed shortlist reads the merged state after concurrent tool calls and distinguishes a priced subtotal from a full total. Middleware renders every clarification choice and category item directly, preventing the model from omitting one.

## 2. What I verified about the supplied service

`verify_catalog.py` checks row and category counts, known and missing IDs, sync and async search, and strict pagination. Two prices and one stock value are null. `sw-2g-13a` occurs in two rows after case folding, so an exact code is not always unique.

I found a service bug: `search("cable", category="Fasteners")` returns cable rows. It builds a filtered list but ranks the unfiltered index. I left the supplied service and data unchanged and do not expose that filter.

## 3. Measurement and limitations

The initial submission ranked 11/20 supplied queries correctly. After normalizing units and adding the visible trade vocabulary, the current formula scored 19/20. I then made **one scoring change**: increased the extra exact-code bonus from `0.00` to `0.50`. This corrected `TORQMAX`, where the expected product has that exact SKU but another row has it as a name.

| Run | Top-1 correct | Failed query names |
|---|---:|---|
| Before code-bonus change | 19/20 | `TORQMAX` |
| After code-bonus change | 20/20 | None |

The practical suite scores 22/22 for retrieval and 41/41 on labeled decisions. In fourteen live buyer conversations, 31/31 turns passed reply and state checks, including an exact RM2.60 receipt and a mixed shortlist with an unknown price. Comparing two panels returned both prices and left the choice open. Excluding brass found the nylon gland. A 25 mm bore could not satisfy a limit on the length of a 3 m pipe. An offline fixture also places the only affordable product eighth to check filtering before the five-choice display limit.

The project author supplied the regression and live chat scenarios. Independent buyer validation remains open. I inspected the supplied failures when curating vocabulary, and I wrote the practical cases during development. The 20/20 score proves regression coverage on known queries, not future accuracy. A real estimate needs unseen buyer searches and human-checked labels. The embedding threshold is a heuristic, not a calibrated confidence probability.

## 4. Invented IDs, state, and next improvement

`search_products` records the IDs offered in the latest search step. Parallel calls combine their offered IDs and clear the selection if they disagree. `get_product_details` and additions reject IDs outside that list and check the real catalog. Removal uses an ID already on the shortlist, so it needs no new catalog search. The prompt reinforces the rule, but the tool check is the guard. `add_to_shortlist` rejects zero, negative, fractional, and nonnumeric quantities. Its custom reducer merges repeated IDs by summing quantities and supports a replace signal and removal updates. The existing add tool accepts an optional removal action for whole rows or positive quantities. The graph checkpoints in memory while running. The CLI saves completed turns to SQLite and restores them on restart. Named sessions separate conversations. Bare “clear” asks for clarification. Explicit CLI commands clear the screen or shortlist, or start a new chat.

With more time, I would collect real, unseen buyer queries, label them independently, then tune the no-result and auto-select thresholds against wrong selections as well as top-1 accuracy. That would test whether the vocabulary and embedding fallback generalize beyond these known cases.
