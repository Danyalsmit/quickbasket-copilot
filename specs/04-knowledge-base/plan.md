# Plan: Help center knowledge base

- Spec: specs/04-knowledge-base/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Build Feature 4 in `copilot/knowledge.py` using LangChain documents and Pinecone (not Qdrant), reusing the existing contract names `get_embeddings()` and `get_vector_client()` from `copilot/config.py` and creating no model elsewhere. Write all 26 criterion tests first in `tests/test_knowledge.py`, using `fake_embeddings()` and the single offline fake Pinecone client returned by `memory_qdrant()` in `tests/fakes.py` so no test calls Gemini, Pinecone or `.env`. Make the fake client's index compatible with `PineconeVectorStore` (`config.host`, `config.api_key`, `upsert`, `query`, `describe_index_stats`), so `build_index(memory_qdrant(), fake_embeddings())` works without a second fake helper. Load one document per help file with `file` and `title`, then split at `##` headings into body-only chunks with `file`, `title`, `heading` and `source`; sections over 800 characters split into at most 800-character overlapping chunks with no words lost. `build_index` measures the supplied embedding size, deletes and recreates the named Pinecone index with cosine similarity, stores all chunks through `PineconeVectorStore`, and returns page/chunk counts; the `rebuild-index` CLI command reads `PINECONE_INDEX_NAME` through config, polls index stats briefly for Pinecone visibility, and prints those counts. `HelpSearch` embeds queries with the same supplied model, fetches at most three scored Pinecone matches, applies the `score < min_score` cutoff with equality accepted, returns body-only results with source/file/float score, and converts missing-index or service failures into not-found with a clear error. Reference checked: LangChain Pinecone integration page (`https://docs.langchain.com/oss/python/integrations/vectorstores/pinecone`).

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/knowledge.py | new | `load_help_pages`, `split_pages`, `build_index`, `HelpSearch` and its `search`, including Pinecone index delete/create/store, metadata, cutoff and error handling |
| copilot/cli.py | changed | Adds the `rebuild-index` command that reads settings, calls `build_index`, polls readiness with short bounded retries, and prints the page and chunk counts |
| tests/fakes.py | changed | Replaces `memory_qdrant()` so it returns the single offline fake Pinecone client/index (no second fake), compatible with `PineconeVectorStore` and usable as `build_index(memory_qdrant(), fake_embeddings())`; keeps existing `FakeChatModel` and `fake_embeddings()` |
| tests/test_setup.py | changed | Updates the two existing setup tests that used the old `memory_qdrant()` store shape or a local `_FakePineconeClient` to use the single `memory_qdrant()` fake Pinecone client |
| tests/test_knowledge.py | new | One test for every acceptance criterion K1-a to K8-b and Regression-a (26 tests), all offline |

Existing `copilot/config.py` supplies `get_embeddings()`, `get_vector_client()` and the Pinecone index-dimension check; its contract names are reused unchanged.

## 3. Data
```
Page Document (one per .md file):
Document(
  page_content="# Refund policy\n\n## How refunds are approved\n...",
  metadata={"file": "07-refund-policy.md", "title": "Refund policy"},
)

Chunk Document:
Document(
  page_content="Refunds of Rs 1,000 or less are approved automatically when every rule is met. Bigger refunds are checked by our team, who reply within 24 hours.",
  metadata={
    "file": "07-refund-policy.md",
    "title": "Refund policy",
    "heading": "How refunds are approved",
    "source": "Refund policy › How refunds are approved",
  },
)

Stored vector (Pinecone index name from collection argument; 768 real / 64 test embeddings):
{"id": "<generated id>", "values": [/* embedding vector */],
 "metadata": {"text": "<section body only>", "file": "...", "title": "...",
              "heading": "...", "source": "Title › Heading"}}

Fake client index for tests (the object returned by memory_qdrant().Index(name)):
{"config.host": "fake-host", "config.api_key": "test-key-not-real",
 "vectors": {"<id>": {"values": [/* vector */], "metadata": {..., "text": "..."}}},
 "upsert(vectors=..., async_req=False)": stores vectors,
 "query(vector=..., top_k=..., include_metadata=True)": returns {"matches": [...]},
 "describe_index_stats()": {"total_vector_count": int}}

Search result:
{"found": True,
 "results": [{"text": "<section body only>", "source": "Delivery times and fees › Delivery fee",
              "file": "03-delivery-times-and-fees.md", "score": 0.99}],
 "error": None}

Not found or unavailable:
{"found": False, "results": [], "error": None}   # below cutoff or no matches
{"found": False, "results": [], "error": "Help center search is unavailable."}
```

The configured Pinecone index name comes from `PINECONE_INDEX_NAME` (for example `quickbasket-knowledge`); helpers use the supplied `collection` argument and never a hard-coded index name or local folder.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `get_embeddings()` | none (existing config factory) | Embedding model from settings; configured dimension 768 in production | K3 |
| `get_vector_client()` | none (existing config factory) | Pinecone client from `PINECONE_API_KEY`; no local-folder mode | K4 |
| `load_help_pages(folder="data/help")` | Help folder path | List of LangChain `Document`s, one per `.md` file, each with `file` and `title` metadata; `data/policies.md` excluded | K1 |
| `split_pages(pages, max_chars=800)` | Page documents and limit | Chunk `Document`s split at `##` headings; body-only text; metadata `file`, `title`, `heading`, `source` = `"Title › Heading"`; sections <=800 stay one chunk, longer sections split into <=800 chunks with small overlap and no word loss; 799/800 stay one, 801 becomes two | K2 |
| `build_index(client, embeddings, collection="quickbasket_help", folder="data/help")` | Pinecone client (or `memory_qdrant()` fake), embeddings, index name, help folder | Deletes existing named index if present, creates it with the supplied embedding dimension and cosine similarity, stores every chunk through `PineconeVectorStore` with `async_req=False`, returns `{"pages": int, "chunks": int}` | K4, K5 |
| `HelpSearch(client, embeddings, collection="quickbasket_help", min_score=0.6)` | Pinecone client (or `memory_qdrant()` fake), embeddings, index name, cutoff | Search object holding the supplied name, same embeddings and cutoff for queries | K3, K4, K6, K7, K8 |
| `HelpSearch.search(query)` | Query text | `{"found": bool, "results": [{"text": str, "source": str, "file": str, "score": float}], "error": str or None}`; at most 3 best first; found false below cutoff with empty results; missing index/service/embedding failure gives found false, empty results and clear error, never raises | K6, K7, K8 |

Private helpers inside `copilot/knowledge.py` parse page headings, split long section bodies at word boundaries with a small overlap, convert Pinecone matches to result dicts (casting scores to `float`), and build the safe error result; only the names in TECH-REQUIREMENTS section 4 are contract names.

## 5. Screens
No new web or GUI screens. The terminal adds `uv run python -m copilot.cli rebuild-index`, which runs the rebuild, waits briefly for Pinecone's newly upserted vectors to become visible by polling the index vector count with short bounded retries, and prints the page and chunk counts clearly (for example `Pages: 20` and `Chunks: 53`); the fake client reports ready immediately so tests do not sleep. Search output is library-only and is consumed later by the customer assistant; the Phase 1 staff chat is unchanged.

## 6. Test plan
All 26 new tests live in `tests/test_knowledge.py`; every test is offline, uses `fake_embeddings()` and the single `memory_qdrant()` fake Pinecone client/index, a fresh fixture/store per test, and never needs `.env`, Gemini or Pinecone. Existing `tests/test_setup.py` P4 fake-store test and P3 dimension-check test are updated to use `memory_qdrant()` and remove the local second fake; the other setup tests stay unchanged.

| Test name | Checks criterion | Test file |
|---|---|---|
| test_K1a_loads_20_pages_with_file_and_title | K1-a | tests/test_knowledge.py |
| test_K1b_roman_urdu_page_has_title_and_section | K1-b | tests/test_knowledge.py |
| test_K2a_refund_section_chunk_body_and_metadata | K2-a | tests/test_knowledge.py |
| test_K2b_long_section_splits_at_800_with_overlap | K2-b | tests/test_knowledge.py |
| test_K2c_all_53_sections_are_single_chunks | K2-c | tests/test_knowledge.py |
| test_K2d_799_800_stay_one_801_splits | K2-d | tests/test_knowledge.py |
| test_K2e_801_split_keeps_words_and_overlaps | K2-e | tests/test_knowledge.py |
| test_K3a_same_embeddings_for_chunks_and_query | K3-a | tests/test_knowledge.py |
| test_K3b_exact_body_scores_near_1_unrelated_low | K3-b | tests/test_knowledge.py |
| test_K4a_index_stores_53_and_finds_delivery_fee | K4-a | tests/test_knowledge.py |
| test_K4b_configured_index_name_is_used | K4-b | tests/test_knowledge.py |
| test_K4c_dimension_384_vs_768_stops_clearly | K4-c | tests/test_knowledge.py |
| test_K4d_dimension_768_check_passes | K4-d | tests/test_knowledge.py |
| test_K5a_rebuild_deletes_creates_stores_prints_counts | K5-a | tests/test_knowledge.py |
| test_K5b_rebuild_twice_no_duplicates | K5-b | tests/test_knowledge.py |
| test_K6a_delivery_fee_top_result_and_limit | K6-a | tests/test_knowledge.py |
| test_K6b_roman_urdu_result_sorted_and_shaped | K6-b | tests/test_knowledge.py |
| test_K6c_controlled_search_returns_only_two_real_chunks | K6-c | tests/test_knowledge.py |
| test_K7a_lahore_query_not_found_below_0_6 | K7-a | tests/test_knowledge.py |
| test_K7b_delivery_hours_exact_body_found | K7-b | tests/test_knowledge.py |
| test_K7c_fake_score_0_59_not_found | K7-c | tests/test_knowledge.py |
| test_K7d_fake_score_0_60_found | K7-d | tests/test_knowledge.py |
| test_K7e_fake_score_0_61_found | K7-e | tests/test_knowledge.py |
| test_K8a_connection_error_returns_clear_not_found | K8-a | tests/test_knowledge.py |
| test_K8b_missing_index_or_embedding_error_not_found | K8-b | tests/test_knowledge.py |
| test_Regressiona_phase1_staff_copilot_keeps_policies_md | Regression-a | tests/test_knowledge.py |

## 7. Risks
- Pinecone `create_index` needs a serverless cloud/region spec, but the settings define only the API key and index name; use one fixed serverless spec for creation, keep fake tests independent of the cloud, and confirm the real index by hand with the configuration check.
- Real Pinecone can take a few seconds after upsert before new vectors are searchable. After `build_index` stores chunks, the `rebuild-index` command polls `client.Index(name).describe_index_stats()` with short bounded retries (for example up to 10 seconds) until the vector count reaches the chunk count before printing the stored counts; if the timeout expires it still prints the stored counts and a clear "wait a few seconds and retry search" note. The fake client reports ready immediately so tests never sleep.
- Score boundary mistakes (`<=` instead of `<`): tests use controlled scores 0.59, 0.60 and 0.61 with cutoff 0.6, and check that only below-cutoff results are dropped.
- Deterministic fake embeddings could make the Lahore query score unexpectedly near the cutoff across 53 chunks; the test checks the real indexed corpus, while controlled fake scores isolate the cutoff rule.
- Splitting off by one at 799/800/801 or dropping words at overlap boundaries; tests build exact-length limescale bodies, verify every chunk is <=800, overlap is small and all words remain, and body text never includes title or heading.
- `PineconeVectorStore` compatibility with the fake: its constructor reads `index.config.host` and `index.config.api_key`, and its add/search methods call `index.upsert(..., async_req=False)` and `index.query(...)` expecting Pinecone's match shape; the single fake index returned by `memory_qdrant()` supplies these plus `describe_index_stats()`, so no second fake is needed and no test touches `.env` or the network.
- Error paths could crash the search or expose details; catch missing index, connection and embedding errors, return the documented not-found shape with a clear generic error, and verify K8 error tests never raise.
- Phase 1 regression or secret leakage; keep `Store`, Phase 1 tools and `data/policies.md` untouched, run the full suite, and verify Regression-a and existing Phase 1 tests stay green.
