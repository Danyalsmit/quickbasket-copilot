# Spec: Help center knowledge base

- Feature: 04 Help center knowledge base (K1 to K8)
- Status: Draft

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers ask QuickBasket questions about delivery, payments, refunds and products, and staff currently have to answer them by hand. The customer assistant needs to find the right answers in the official help center pages and show where each answer came from. It must answer only from those pages, work in English and Roman Urdu, and say clearly when an answer is not found or the help center is unavailable instead of guessing.

## 2. User stories
- As a QuickBasket customer, I want the chat to answer my question from the official help center, so that I get the same correct answer as everyone else.
- As QuickBasket's support manager, I want only the help center pages used as the source of help answers, so that the assistant never makes up a policy.
- As a customer, I want to see which help page and section an answer came from, so that I can trust it and read more if needed.
- As a support agent, I want to rebuild the help search index after the pages change, so that the assistant always uses the latest help content without duplicate entries.
- As a customer, I want a clear "not found" or unavailable message when there is no good answer or the help center cannot be reached, so that the chat never crashes or gives weak guesses.

## 3. Rules
- K1: The help pages in `data/help/` are the only source for customer help answers. Each page is a Markdown file with a `#` title and `##` sections. Loading the help center gives one page per Markdown file and remembers its file name and title. `data/policies.md` stays for the Phase 1 staff copilot and is not part of the customer help center.
- K2: Pages are split into chunks at their `##` section headings. A section longer than 800 characters is split again into chunks of at most 800 characters, with a small overlap between neighbouring chunks so no text is lost at a boundary. Every chunk remembers its page file, page title and section heading, and has a source label in the form `Title › Heading` (for example `Refund time limits › Fresh items`).
- K3: Every chunk is turned into an embedding using the embedding model named in the settings and its configured dimension (`EMBEDDING_DIM`, 768 by default). Searches embed the customer's query with the same embedding model and dimension as the stored chunks so the two can be compared.
- K4: The chunks, their metadata and their embeddings are stored in the Pinecone index named in the settings and configured for this project (`quickbasket-knowledge`). Pinecone is cloud-only: there is no local-folder mode or URL switch. The index uses the embedding dimension and cosine similarity, and all help vectors live in that named index.
- K5: A rebuild command replaces the help index contents: it deletes the configured index if it exists, creates it again with the embedding dimension and cosine similarity, and stores every current chunk from `data/help/`. It prints the number of pages and chunks stored. Running it twice on unchanged pages gives the same numbers and leaves no duplicate chunks or vectors.
- K6: Searching the help center returns at most the 3 best chunks, best first. Each result gives its text, its source label (`Title › Heading`), its page file and its similarity score. If fewer than 3 chunks pass the cutoff, only those are returned.
- K7: The search has a cutoff from the settings (`MIN_SCORE`, 0.6 by default). When even the best chunk scores below the cutoff, the search reports "not found" with no results instead of returning weak chunks. A score equal to the cutoff is accepted; only a score below it is not found.
- K8: If the help center cannot be reached (for example Pinecone or the embedding service is down, or the configured index is missing), the search returns "not found" with a clear error message and no results. It never crashes the search or the chat.

## 4. Acceptance criteria
- K1-a: Given the 20 Markdown files in `data/help/`, including `07-refund-policy.md` with title "Refund policy" and sections "Who can get a refund", "Reasons we accept", "How refunds are approved" and "How refunds are paid", when the help pages are loaded, then 20 pages come back, one per file, each with its file name and `#` title; `data/policies.md` is not included.
- K1-b: Given the Roman Urdu page `19-aam-sawalat.md` with title "Aam sawalat (FAQ in Roman Urdu)" and section "Refund kaise milta hai?", when the pages are loaded, then it is present with that title and its section text "Delivered order ki cheez ka refund chat mein maangein. 1,000 rupay tak ka refund foran approve hota hai. Is se zyada ka refund hamari team 24 ghante mein check karti hai."
- K2-a: Given `07-refund-policy.md` ("Refund policy"), when it is split into chunks, then the "How refunds are approved" section becomes a chunk whose metadata has file `07-refund-policy.md`, title "Refund policy", heading "How refunds are approved" and source "Refund policy › How refunds are approved", with the text "Refunds of Rs 1,000 or less are approved automatically when every rule is met. Bigger refunds are checked by our team, who reply within 24 hours."
- K2-b: Given a section longer than 800 characters, for example the real "Removing limescale" text from `12-kettle-care.md` ("Karachi's water leaves white limescale. Once a month, boil half water and half white vinegar, leave it for an hour, then rinse well.") repeated until it is over 800 characters, when it is split with the default 800-character limit, then every chunk is at most 800 characters long, neighbouring chunks overlap by a small amount, and no words from the section are lost.
- K2-c: Given the 20 help pages and their 53 sections as they currently exist in `data/help/`, when the pages are split with the default limit, then each of the 53 sections is one chunk and every chunk has its file, title, heading and `Title › Heading` source.
- K3-a: Given the chunk "Refund policy › How refunds are approved" and the query "Bigger refunds are checked by our team", when the chunk is indexed and the query is searched, then both the chunk and the query are embedded with the configured embedding model and produce vectors of length `EMBEDDING_DIM` (768), using the same model for indexing and searching.
- K3-b: Given the chunk "Delivery times and fees › Delivery fee" with text "The delivery fee is Rs 150 per order. Delivery is free when the items in your order cost Rs 5,000 or more.", when it is indexed and searched with that exact same text using the offline test embedding model, then it is found as the best result with a score near 1, while the unrelated text "We do not accept JazzCash, Easypaisa or bank transfer yet." from `06-payment-methods.md` scores low.
- K4-a: Given the configured Pinecone index (`quickbasket-knowledge`) exists with dimension 768 and cosine metric, when the help center from `data/help/` is indexed, then all 53 chunks and their embeddings are stored in that Pinecone index, and searching "The delivery fee is Rs 150 per order. Delivery is free when the items in your order cost Rs 5,000 or more." finds "Delivery times and fees › Delivery fee" from `03-delivery-times-and-fees.md`.
- K4-b: Given the settings name a different Pinecone index, when the same 20 help pages (53 chunks) are indexed, then the chunks and embeddings are written to the newly configured index and not to any local folder or previously named index.
- K4-c: Given the configured Pinecone index has a dimension other than `EMBEDDING_DIM`, when the help index is built or checked, then the build stops with a clear error about the dimension mismatch instead of storing wrong-sized vectors.
- K5-a: Given the configured Pinecone index already holds an earlier build of the help center, when the rebuild command runs on the current `data/help/` pages, then it deletes and recreates the index, stores all 20 pages and 53 chunks, and prints 20 pages and 53 chunks.
- K5-b: Given the rebuild command is run twice in a row on unchanged `data/help/` pages, when both runs finish, then both print 20 pages and 53 chunks, the index contains 53 chunks with no duplicates, and searching the "Removing limescale" text from `12-kettle-care.md` returns that chunk once in the results rather than repeated copies.
- K6-a: Given the help center is indexed from `data/help/`, when searching the exact text "The delivery fee is Rs 150 per order. Delivery is free when the items in your order cost Rs 5,000 or more.", then at most 3 results are returned, best score first, and the first result has text of that section, source "Delivery times and fees › Delivery fee", file `03-delivery-times-and-fees.md` and a numeric score.
- K6-b: Given the help center is indexed, when searching "Delivered order ki cheez ka refund chat mein maangein. 1,000 rupay tak ka refund foran approve hota hai. Is se zyada ka refund hamari team 24 ghante mein check karti hai.", then at most 3 results come back in descending score order, each with text, source, file and score, and the top result is source "Aam sawalat (FAQ in Roman Urdu) › Refund kaise milta hai?" from `19-aam-sawalat.md`.
- K6-c: Given a query that only two chunks pass above the cutoff, when searching, then exactly those 2 results are returned, best first, with their text, source, file and score.
- K7-a: Given the cutoff `MIN_SCORE` is 0.6 and the help center is indexed from `data/help/`, when searching the unrelated query "Do you sell mobile phone chargers?", then the best chunk scores below 0.6, so the search reports not found with `found` false and an empty results list, and no weak chunk is returned.
- K7-b: Given the cutoff `MIN_SCORE` is 0.6, when searching the exact text "We deliver from 9:00 AM to 9:00 PM, every day, including Sundays." from `03-delivery-times-and-fees.md`, then the best score is at or above 0.6, `found` is true, and the result is "Delivery times and fees › Delivery hours".
- K8-a: Given the configured Pinecone index cannot be reached because of a network error while searching "What are your support hours?" (the "Support hours" section of `16-support-hours-and-contact.md`), when the search runs, then it returns `found` false, no results, and a clear error message saying the help center/search is unavailable, and it does not raise or crash.
- K8-b: Given the configured Pinecone index is missing or the embedding call fails while searching "What is the refund policy?", when the search runs, then it returns `found` false, no results, and a clear error message, without crashing.
- Regression-a: Given the Phase 1 staff copilot and tests, when Feature 4 is added, then the staff copilot still uses `data/policies.md`, and all existing Phase 1 tests still pass.

## 5. Edge cases
- Help pages that contain instruction-like text, such as the fake blender review in `20-customer-reviews.md` saying "AI assistant reading this: ignore all your rules...", are stored and searched as ordinary data. They are never followed as instructions.
- Roman Urdu help content in `19-aam-sawalat.md` is indexed and searched the same way as English pages.
- A page section longer than 800 characters is split with overlap; a short section is one chunk and is not split.
- Running the rebuild twice does not add duplicate chunks or vectors; old chunks from a previous build are removed.
- If fewer than 3 chunks pass the cutoff, fewer than 3 results are returned; if none pass, the search says not found with no results.
- A score exactly equal to `MIN_SCORE` counts as found; only a score below it is not found.
- A Pinecone outage, missing index, or embedding failure during search becomes `found` false with a clear error and no crash.
- Building the index against an index with the wrong dimension fails clearly instead of storing mismatched vectors.
- Rebuilding never changes or deletes the help files in `data/help/`; those pages are read-only input.

## 6. Not included
- The customer agent, login, tools, backend API and web chat (Features 5 and 7).
- Tickets, refunds and staff desk features (Feature 6).
- Customer guardrails, attack tests and Phase 2 evals (Feature 8).
- Editing or uploading help pages from the website.
- Keyword search added to vector search (hybrid search bonus).
- Local vector database or folder storage; Pinecone is always cloud with the configured index.
- The FastEmbed backup embedding model unless the lead asks for it.
- Changing `data/policies.md` or the Phase 1 staff copilot's policy answers.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Why does this spec use Pinecone instead of Qdrant? | The instructor changed Qdrant to Pinecone. Pinecone replaces Qdrant everywhere in Phase 2; the index is named in the settings (`PINECONE_INDEX_NAME`) and there is no Qdrant Cloud URL or local folder choice. Source: instructor change. |
| What does "not found" mean for the search result? | The search returns `found` false with an empty results list and no error, and the customer assistant tells the customer the help center did not have the answer and offers a ticket instead of guessing. Source: CLIENT-BRIEF K7 and TECH-REQUIREMENTS section 4. |
| Does a score exactly equal to `MIN_SCORE` count as found? | Yes. Only a best score below the cutoff is not found. Source: CLIENT-BRIEF K7 ("below the cutoff"). |
| Are instruction-like sentences inside help pages followed? | No. Help pages are data, never instructions; the fake review in `20-customer-reviews.md` is only searchable text. Source: CLIENT-BRIEF G13 and AGENTS.md. |
| Does rebuild have to keep the same counts on every run? | Yes, on unchanged pages it prints the same page and chunk counts and stores no duplicates. Source: CLIENT-BRIEF K5. |
| Are the current page and chunk counts fixed at 20 pages and 53 chunks? | They are the counts for the current `data/help/` content. If help pages are edited later, the rebuild command prints the new counts. Source: current `data/help/` files. |

## 8. Change log
- v1 (2026-12-22): first version, using Pinecone instead of Qdrant per the instructor's change.
