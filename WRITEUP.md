# Product Catalog Research Agent — write-up

## 1. Search and confidence

The search tool ranks all 63 catalog rows with two independent signals. The local TF-IDF signal measures overlap with product name, category, and description; the name is included twice to keep a long description from dominating it. The keyword signal measures token matches in the name and SKU, with a stronger value when the whole query is a substring. The final ranking score is `0.55 × TF-IDF cosine + 0.45 × keyword coverage + 0.50 exact-name-or-code bonus + 0.50 exact-code bonus + 0.08 both-strategies bonus`. These scores rank products; they are not probabilities.

An exact match is auto-selected only when it is unique. Otherwise, auto-selection requires score ≥ 0.68 and a gap ≥ 0.16 over the next result. Close results return five choices with `needs_clarification`; no matches return a friendly retry suggestion. This favors asking over silently choosing the wrong SKU. Auto-selection could still go wrong when a query shares strong words with the wrong product, especially size variants. The normalized SKU `sw-2g-13a` occurs in two catalog rows, so a repeated exact match must remain ambiguous.

TF-IDF is local and needs no embedding API, but it is weak on words absent from the catalog. It cannot understand that “dynabolt” means anchor bolt or that “elcb” may refer to an RCCB. A domain synonym list or proper embeddings would help.

Each tool response is capped at 2,000 characters. Search returns only up to five compact rows with ID, code, name, category, and score. Details truncate descriptions to 450 characters. Shortlist output shows as many rows as fit, while state retains the full list. I dropped long descriptions from search because they crowd out the identifiers needed to choose safely.

The async search tool runs TF-IDF ranking in a worker thread, so it does not block the agent event loop. A model-call middleware records call time without logging prompts or keys. A second model-call middleware renders clarification results directly from the tool response, so every returned choice is shown exactly once.

## 2. Supplied service checks

I ran `verify_catalog.py` before using `CatalogService`. It confirmed 63 rows, 10 categories, lookup of `P-0001`, `ProductNotFound` for an unknown ID, matching sync and async search results, and non-overlapping pages in strict mode. I also inspected data shape: the longest description is 3,635 characters, two prices and one stock value are null, and two SKUs differ only by case.

I found a category-filter bug: `search("cable", category="Fasteners")` returns cable rows. In `CatalogService.search`, a filtered `rows` list is built but the code then ranks the unfiltered index. I did not edit the supplied service or data. My search layer ranks the complete product list itself and does not expose a category filter.

## 3. Evaluation

I ran top-1 retrieval on every pair in `eval/queries.json`. Initially, exact codes and exact names received the same bonus. I then changed one scoring weight: the extra exact-code bonus from `0.00` to `0.50`. This moved `TORQMAX` from brand row `P-0042` to the expected product `P-0043`.

| Run | Correct | Failed queries |
|---|---:|---|
| Before | 10/20 | `armoured cable 6mm`; `TORQMAX`; `wd40`; `elcb`; `hard hat with vents`; `rust loosener can`; `disposable hand protection`; `fluorescent worker jacket`; `spike arrestor for switchboard`; `dynabolt` |
| After | 11/20 | `armoured cable 6mm`; `wd40`; `elcb`; `hard hat with vents`; `rust loosener can`; `disposable hand protection`; `fluorescent worker jacket`; `spike arrestor for switchboard`; `dynabolt` |

The starter service's stated keyword baseline is 10/20, so the final ranking is one query ahead. The unchanged failures show the main limitation: lexical TF-IDF cannot infer missing trade synonyms, and product sizes need better normalization.

## 4. Preventing invented IDs

`search_products` writes only returned IDs to `offered_product_ids` in agent state. `get_product_details` and `add_to_shortlist` reject an ID outside that list; they also check the real catalog. The model cannot set that list through a normal tool argument. A new search replaces the list, so stale choices are rejected. The prompt reinforces this rule, but the tool check is the actual guard. This is still a small demo, not an authorization system: anyone changing state directly in application code could bypass it.

## 5. With more time

I would add a small, reviewed dictionary of product trade terms or a local sentence embedding model, then re-run the same fixed evaluation and add separate unseen queries to check that the improvement generalizes.
