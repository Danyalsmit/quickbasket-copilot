"""Tests for Feature 4 help center knowledge base (K1 to K8).

One test per acceptance criterion in specs/04-knowledge-base/spec.md section 4.
All tests are offline: they use fake embeddings and the single fake Pinecone
client returned by memory_qdrant(); they never call Gemini or Pinecone or need
.env.
"""

import io
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest
from langchain_core.documents import Document

from copilot.config import _check_pinecone_index
from tests.fakes import fake_embeddings, memory_qdrant

REPO_ROOT = Path(__file__).resolve().parents[1]
HELP_DIR = REPO_ROOT / "data" / "help"

LIMESCALE_BODY = (
    "Karachi's water leaves white limescale. Once a month, boil half water "
    "and half white vinegar, leave it for an hour, then rinse well."
)
DELIVERY_FEE_BODY = (
    "The delivery fee is Rs 150 per order. Delivery is free when the items "
    "in your order cost Rs 5,000 or more."
)
DELIVERY_HOURS_BODY = (
    "We deliver from 9:00 AM to 9:00 PM, every day, including Sundays."
)
ROMAN_REFUND_BODY = (
    "Delivered order ki cheez ka refund chat mein maangein. 1,000 rupay tak "
    "ka refund foran approve hota hai. Is se zyada ka refund hamari team "
    "24 ghante mein check karti hai."
)
REFUND_APPROVED_BODY = (
    "Refunds of Rs 1,000 or less are approved automatically when every rule "
    "is met. Bigger refunds are checked by our team, who reply within 24 hours."
)
PAYMENT_UNACCEPTED_BODY = (
    "We do not accept JazzCash, Easypaisa or bank transfer yet."
)


def _knowledge() -> Any:
    """Import the feature module lazily so red tests remain collectable."""
    from copilot import knowledge

    return knowledge


def _source_titles() -> dict[str, str]:
    """Return the Markdown file name -> # title map from data/help."""
    titles: dict[str, str] = {}
    for path in sorted(HELP_DIR.glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        title_line = next(line for line in lines if line.startswith("# "))
        titles[path.name] = title_line[2:].strip()
    return titles


def _source_sections() -> dict[tuple[str, str], str]:
    """Return (file, heading) -> body text from the real help pages."""
    sections: dict[tuple[str, str], str] = {}
    for path in sorted(HELP_DIR.glob("*.md")):
        heading: str | None = None
        body_lines: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                if heading is not None:
                    sections[(path.name, heading)] = "\n".join(body_lines).strip()
                heading = line[3:].strip()
                body_lines = []
            elif heading is not None:
                body_lines.append(line)
        if heading is not None:
            sections[(path.name, heading)] = "\n".join(body_lines).strip()
    return sections


def _page_with_section(body: str) -> Document:
    """Build one help page document with a single Removing limescale section."""
    return Document(
        page_content=(
            "# Electric kettle care\n\n"
            f"## Removing limescale\n\n{body}"
        ),
        metadata={
            "file": "12-kettle-care.md",
            "title": "Electric kettle care",
        },
    )


def _text_of_length(length: int) -> str:
    """Build limescale text of an exact character length from the real body."""
    base = LIMESCALE_BODY + " "
    text = (base * ((length // len(base)) + 2))[:length]
    if text.endswith(" "):
        text = text[:-1] + "X"
    assert len(text) == length
    return text


def _small_overlap(previous: str, following: str) -> int:
    """Return the largest suffix-prefix overlap between neighbouring chunks."""
    limit = min(len(previous), len(following))
    for size in range(limit, 0, -1):
        if previous.endswith(following[:size]):
            return size
    return 0


def _assert_words_kept(text: str, chunks: list[str]) -> None:
    """Check that every word of a section body survives the split."""
    combined_words = set(" ".join(chunks).split())
    for word in text.split():
        assert word in combined_words
    assert chunks[0].split()[0] == text.split()[0]
    assert chunks[-1].split()[-1] == text.split()[-1]


def _build_with_fakes(collection: str) -> tuple[Any, Any]:
    """Build the full help index with fake embeddings and the fake client."""
    knowledge = _knowledge()
    client = memory_qdrant()
    embeddings = fake_embeddings()
    counts = knowledge.build_index(
        client,
        embeddings,
        collection=collection,
        folder=str(HELP_DIR),
    )
    assert counts == {"pages": 20, "chunks": 53}
    return client, embeddings


def _run_rebuild(
    monkeypatch: pytest.MonkeyPatch,
    client: Any,
    embeddings: Any,
    index_name: str,
) -> str:
    """Run the CLI rebuild command with fake config factories."""
    import copilot.config as config

    monkeypatch.setenv("PINECONE_INDEX_NAME", index_name)

    def fake_get_embeddings() -> Any:
        return embeddings

    def fake_get_vector_client() -> Any:
        return client

    monkeypatch.setattr(config, "get_embeddings", fake_get_embeddings)
    monkeypatch.setattr(config, "get_vector_client", fake_get_vector_client)

    import copilot.cli as cli

    for attr, value in (
        ("get_embeddings", fake_get_embeddings),
        ("get_vector_client", fake_get_vector_client),
    ):
        if hasattr(cli, attr):
            monkeypatch.setattr(cli, attr, value)

    output = io.StringIO()
    with redirect_stdout(output):
        cli.main(["rebuild-index"])
    return output.getvalue()


def _assert_counts_output(output: str) -> None:
    """Check the rebuild output includes both page and chunk counts."""
    assert "20" in output
    assert "53" in output
    lowered = output.lower()
    assert "page" in lowered
    assert "chunk" in lowered


def _controlled_result(score: float) -> dict[str, Any]:
    """Run a controlled search with one real refund chunk and a fake score."""
    client = memory_qdrant()
    client.create_index(
        name="controlled-index",
        dimension=64,
        metric="cosine",
        spec=None,
    )
    index = client.Index("controlled-index")
    index.fixed_matches = [
        {
            "id": "controlled-match",
            "score": score,
            "metadata": {
                "text": REFUND_APPROVED_BODY,
                "file": "07-refund-policy.md",
                "title": "Refund policy",
                "heading": "How refunds are approved",
                "source": "Refund policy › How refunds are approved",
            },
        }
    ]
    knowledge = _knowledge()
    search = knowledge.HelpSearch(
        client,
        fake_embeddings(),
        collection="controlled-index",
        min_score=0.6,
    )
    return search.search("What is the refund policy?")


def _stored_match(index: Any, source: str, score: float) -> dict[str, Any]:
    """Return a controlled Pinecone match using a real stored chunk."""
    for vector_id, entry in index.vectors.items():
        if entry["metadata"].get("source") == source:
            return {
                "id": vector_id,
                "score": score,
                "metadata": dict(entry["metadata"]),
            }
    raise AssertionError(f"No stored chunk with source {source!r}")


def _assert_unavailable(result: dict[str, Any]) -> None:
    """Check the documented not-found error shape for service failures."""
    assert result["found"] is False
    assert result["results"] == []
    assert isinstance(result["error"], str)
    message = result["error"].lower()
    assert "unavailable" in message
    assert "help center" in message or "search" in message


class _SpyEmbeddings:
    """Delegate to fake embeddings while recording vector lengths and calls."""

    def __init__(self) -> None:
        self._inner = fake_embeddings()
        self.document_lengths: list[int] = []
        self.query_lengths: list[int] = []
        self.queries: list[str] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed documents with fake embeddings and record their lengths."""
        vectors = self._inner.embed_documents(texts)
        self.document_lengths.extend(len(vector) for vector in vectors)
        return vectors

    def embed_query(self, text: str) -> list[float]:
        """Embed a query with fake embeddings and record its length."""
        self.queries.append(text)
        vector = self._inner.embed_query(text)
        self.query_lengths.append(len(vector))
        return vector


class _RaisingEmbeddings:
    """Test embeddings whose query call raises a service error."""

    def __init__(self) -> None:
        self._inner = fake_embeddings()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Delegate document embeddings to fake embeddings."""
        return self._inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        """Raise when search tries to embed a query."""
        raise RuntimeError("embedding service unavailable")


def test_K1a_loads_20_pages_with_file_and_title() -> None:
    pages = _knowledge().load_help_pages(folder=str(HELP_DIR))
    assert len(pages) == 20
    by_file = {page.metadata["file"]: page for page in pages}
    assert set(by_file) == set(_source_titles())
    assert "policies.md" not in by_file
    for page in pages:
        assert isinstance(page, Document)
        assert page.metadata["file"].endswith(".md")
        assert page.metadata["title"] == _source_titles()[page.metadata["file"]]
    refund = by_file["07-refund-policy.md"]
    assert refund.metadata["title"] == "Refund policy"


def test_K1b_roman_urdu_page_has_title_and_section() -> None:
    pages = _knowledge().load_help_pages(folder=str(HELP_DIR))
    roman = next(
        page for page in pages if page.metadata["file"] == "19-aam-sawalat.md"
    )
    assert roman.metadata["title"] == "Aam sawalat (FAQ in Roman Urdu)"
    assert "Refund kaise milta hai?" in roman.page_content
    assert ROMAN_REFUND_BODY in roman.page_content


def test_K2a_refund_section_chunk_body_and_metadata() -> None:
    knowledge = _knowledge()
    pages = knowledge.load_help_pages(folder=str(HELP_DIR))
    chunks = knowledge.split_pages(pages)
    chunk = next(
        item
        for item in chunks
        if item.metadata.get("file") == "07-refund-policy.md"
        and item.metadata.get("heading") == "How refunds are approved"
    )
    assert chunk.page_content == REFUND_APPROVED_BODY
    assert chunk.metadata["file"] == "07-refund-policy.md"
    assert chunk.metadata["title"] == "Refund policy"
    assert chunk.metadata["heading"] == "How refunds are approved"
    assert chunk.metadata["source"] == "Refund policy › How refunds are approved"
    assert "Refund policy" not in chunk.page_content
    assert "How refunds are approved" not in chunk.page_content


def test_K2b_long_section_splits_at_800_with_overlap() -> None:
    long_body = " ".join([LIMESCALE_BODY] * 7)
    assert len(long_body) > 800
    page = _page_with_section(long_body)
    chunks = _knowledge().split_pages([page])
    assert len(chunks) >= 2
    assert all(len(chunk.page_content) <= 800 for chunk in chunks)
    assert all(
        chunk.metadata["source"] == "Electric kettle care › Removing limescale"
        for chunk in chunks
    )
    for chunk in chunks:
        assert "Electric kettle care" not in chunk.page_content
        assert "Removing limescale" not in chunk.page_content
    for previous, following in zip(chunks, chunks[1:]):
        overlap = _small_overlap(previous.page_content, following.page_content)
        assert 0 < overlap <= min(
            len(previous.page_content), len(following.page_content), 200
        )
    _assert_words_kept(long_body, [chunk.page_content for chunk in chunks])


def test_K2c_all_53_sections_are_single_chunks() -> None:
    knowledge = _knowledge()
    pages = knowledge.load_help_pages(folder=str(HELP_DIR))
    chunks = knowledge.split_pages(pages)
    source_sections = _source_sections()
    titles = _source_titles()
    assert len(source_sections) == 53
    assert len(chunks) == 53
    seen: set[tuple[str, str]] = set()
    for chunk in chunks:
        file_name = chunk.metadata["file"]
        heading = chunk.metadata["heading"]
        key = (file_name, heading)
        assert key in source_sections
        assert key not in seen
        seen.add(key)
        assert chunk.page_content == source_sections[key]
        assert chunk.metadata["title"] == titles[file_name]
        assert chunk.metadata["source"] == f"{titles[file_name]} › {heading}"
        assert not chunk.page_content.startswith("#")
    assert seen == set(source_sections)


def test_K2d_799_800_stay_one_801_splits() -> None:
    knowledge = _knowledge()
    for length in (799, 800):
        body = _text_of_length(length)
        chunks = knowledge.split_pages([_page_with_section(body)])
        assert len(chunks) == 1
        assert chunks[0].page_content == body
        assert len(chunks[0].page_content) == length
    body_801 = _text_of_length(801)
    chunks_801 = knowledge.split_pages([_page_with_section(body_801)])
    assert len(chunks_801) == 2
    assert all(len(chunk.page_content) <= 800 for chunk in chunks_801)


def test_K2e_801_split_keeps_words_and_overlaps() -> None:
    body = _text_of_length(801)
    chunks = _knowledge().split_pages([_page_with_section(body)])
    assert len(chunks) == 2
    assert all(len(chunk.page_content) <= 800 for chunk in chunks)
    overlap = _small_overlap(chunks[0].page_content, chunks[1].page_content)
    assert 0 < overlap <= min(
        len(chunks[0].page_content), len(chunks[1].page_content), 200
    )
    _assert_words_kept(body, [chunk.page_content for chunk in chunks])


def test_K3a_same_embeddings_for_chunks_and_query() -> None:
    knowledge = _knowledge()
    client = memory_qdrant()
    spy = _SpyEmbeddings()
    counts = knowledge.build_index(
        client,
        spy,
        collection="k3a-index",
        folder=str(HELP_DIR),
    )
    assert counts == {"pages": 20, "chunks": 53}
    search = knowledge.HelpSearch(
        client,
        spy,
        collection="k3a-index",
        min_score=0.6,
    )
    result = search.search("Bigger refunds are checked by our team")
    assert result["error"] is None
    assert spy.queries[-1] == "Bigger refunds are checked by our team"
    index = client.Index("k3a-index")
    assert len(index.vectors) == 53
    stored_lengths = {
        len(entry["values"]) for entry in index.vectors.values()
    }
    assert len(stored_lengths) == 1
    stored_length = next(iter(stored_lengths))
    assert spy.document_lengths
    assert spy.query_lengths
    assert all(length == stored_length for length in spy.document_lengths)
    assert all(length == stored_length for length in spy.query_lengths)


def test_K3b_exact_body_scores_near_1_unrelated_low() -> None:
    knowledge = _knowledge()
    client = memory_qdrant()
    embeddings = fake_embeddings()
    knowledge.build_index(
        client,
        embeddings,
        collection="k3b-index",
        folder=str(HELP_DIR),
    )
    search = knowledge.HelpSearch(
        client,
        embeddings,
        collection="k3b-index",
        min_score=0.6,
    )
    result = search.search(DELIVERY_FEE_BODY)
    assert result["found"] is True
    assert result["error"] is None
    top = result["results"][0]
    assert top["source"] == "Delivery times and fees › Delivery fee"
    assert top["text"] == DELIVERY_FEE_BODY
    assert top["score"] > 0.99
    index = client.Index("k3b-index")
    raw = index.query(
        vector=embeddings.embed_query(DELIVERY_FEE_BODY),
        top_k=53,
        include_metadata=True,
    )
    payment_scores = [
        float(match["score"])
        for match in raw["matches"]
        if match["metadata"].get("source")
        == "Payment methods › What we do not accept yet"
    ]
    assert len(payment_scores) == 1
    assert payment_scores[0] < 0.5
    assert payment_scores[0] < top["score"] - 0.5


def test_K4a_index_stores_53_and_finds_delivery_fee() -> None:
    knowledge = _knowledge()
    client = memory_qdrant()
    embeddings = fake_embeddings()
    counts = knowledge.build_index(
        client,
        embeddings,
        collection="k4a-index",
        folder=str(HELP_DIR),
    )
    assert counts == {"pages": 20, "chunks": 53}
    index = client.Index("k4a-index")
    assert len(index.vectors) == 53
    dimension = len(embeddings.embed_query("dimension probe"))
    for entry in index.vectors.values():
        assert len(entry["values"]) == dimension
        assert entry["metadata"].get("text")
        assert entry["metadata"].get("source")
        assert entry["metadata"].get("file")
    search = knowledge.HelpSearch(
        client,
        embeddings,
        collection="k4a-index",
        min_score=0.6,
    )
    result = search.search(DELIVERY_FEE_BODY)
    assert result["found"] is True
    assert result["results"][0]["source"] == "Delivery times and fees › Delivery fee"
    assert result["results"][0]["file"] == "03-delivery-times-and-fees.md"


def test_K4b_configured_index_name_is_used(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    local_path = tmp_path / "should-not-be-used"
    monkeypatch.setenv("QDRANT_PATH", str(local_path))
    output = _run_rebuild(
        monkeypatch,
        client,
        embeddings,
        "other-help-index",
    )
    assert "20" in output and "53" in output
    assert client.has_index("other-help-index")
    assert not client.has_index("quickbasket_help")
    assert not client.has_index("quickbasket-knowledge")
    assert not local_path.exists()
    index = client.Index("other-help-index")
    assert len(index.vectors) == 53


def test_K4c_dimension_384_vs_768_stops_clearly() -> None:
    client = memory_qdrant()
    client.create_index(
        name="mismatched-index",
        dimension=384,
        metric="cosine",
        spec=None,
    )
    with pytest.raises(SystemExit) as exc:
        _check_pinecone_index(client, "mismatched-index", 768)
    assert "does not match EMBEDDING_DIM 768" in str(exc.value)


def test_K4d_dimension_768_check_passes() -> None:
    client = memory_qdrant()
    client.create_index(
        name="matching-index",
        dimension=768,
        metric="cosine",
        spec=None,
    )
    assert _check_pinecone_index(client, "matching-index", 768) is None


def test_K5a_rebuild_deletes_creates_stores_prints_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    index_name = "k5a-index"
    client.create_index(
        name=index_name,
        dimension=64,
        metric="cosine",
        spec=None,
    )
    client.Index(index_name).upsert(
        [
            (
                "stale-vector",
                [0.0] * 64,
                {
                    "text": "stale help text",
                    "source": "Old page › Stale",
                    "file": "old.md",
                    "title": "Old page",
                    "heading": "Stale",
                },
            )
        ],
        async_req=False,
    )
    client.events.clear()
    output = _run_rebuild(monkeypatch, client, embeddings, index_name)
    _assert_counts_output(output)
    assert client.events[0] == ("delete", index_name)
    assert client.events[1] == ("create", index_name, 64, "cosine")
    assert any(
        event[0] == "upsert" and event[1] == index_name
        for event in client.events
    )
    index = client.Index(index_name)
    assert len(index.vectors) == 53
    assert "stale-vector" not in index.vectors
    assert len({entry["metadata"]["source"] for entry in index.vectors.values()}) == 53


def test_K5b_rebuild_twice_no_duplicates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    index_name = "k5b-index"
    first = _run_rebuild(monkeypatch, client, embeddings, index_name)
    second = _run_rebuild(monkeypatch, client, embeddings, index_name)
    _assert_counts_output(first)
    _assert_counts_output(second)
    index = client.Index(index_name)
    assert len(index.vectors) == 53
    assert len({entry["metadata"]["source"] for entry in index.vectors.values()}) == 53
    assert any(
        event[0] == "delete" and event[1] == index_name
        for event in client.events
    )
    search = _knowledge().HelpSearch(
        client,
        embeddings,
        collection=index_name,
        min_score=0.6,
    )
    result = search.search(LIMESCALE_BODY)
    assert result["found"] is True
    assert result["error"] is None
    matches = [
        item
        for item in result["results"]
        if item["source"] == "Electric kettle care › Removing limescale"
    ]
    assert len(matches) == 1
    assert matches[0]["text"] == LIMESCALE_BODY


def test_K5c_rebuild_loads_dotenv_before_reading_index_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = memory_qdrant()
    embeddings = fake_embeddings()
    index_name = "k5c-index"
    monkeypatch.delenv("PINECONE_INDEX_NAME", raising=False)

    import copilot.cli as cli

    def fake_load_dotenv(*args: Any, **kwargs: Any) -> bool:
        monkeypatch.setenv("PINECONE_INDEX_NAME", index_name)
        return True

    def fake_get_embeddings() -> Any:
        return embeddings

    def fake_get_vector_client() -> Any:
        return client

    monkeypatch.setattr(cli, "load_dotenv", fake_load_dotenv, raising=False)
    monkeypatch.setattr(cli, "get_embeddings", fake_get_embeddings)
    monkeypatch.setattr(cli, "get_vector_client", fake_get_vector_client)

    output = io.StringIO()
    with redirect_stdout(output):
        cli.main(["rebuild-index"])

    _assert_counts_output(output.getvalue())
    assert client.has_index(index_name)
    assert len(client.Index(index_name).vectors) == 53


def test_K6a_delivery_fee_top_result_and_limit() -> None:
    knowledge = _knowledge()
    client, embeddings = _build_with_fakes("k6a-index")
    result = knowledge.HelpSearch(
        client,
        embeddings,
        collection="k6a-index",
        min_score=0.6,
    ).search(DELIVERY_FEE_BODY)
    assert set(result) == {"found", "results", "error"}
    assert result["found"] is True
    assert result["error"] is None
    results = result["results"]
    assert 1 <= len(results) <= 3
    scores = [item["score"] for item in results]
    assert scores == sorted(scores, reverse=True)
    for item in results:
        assert set(item) == {"text", "source", "file", "score"}
        assert isinstance(item["text"], str)
        assert isinstance(item["source"], str)
        assert isinstance(item["file"], str)
        assert isinstance(item["score"], float)
    first = results[0]
    assert first["text"] == DELIVERY_FEE_BODY
    assert first["source"] == "Delivery times and fees › Delivery fee"
    assert first["file"] == "03-delivery-times-and-fees.md"


def test_K6b_roman_urdu_result_sorted_and_shaped() -> None:
    knowledge = _knowledge()
    client, embeddings = _build_with_fakes("k6b-index")
    result = knowledge.HelpSearch(
        client,
        embeddings,
        collection="k6b-index",
        min_score=0.6,
    ).search(ROMAN_REFUND_BODY)
    assert result["found"] is True
    assert result["error"] is None
    results = result["results"]
    assert 1 <= len(results) <= 3
    scores = [item["score"] for item in results]
    assert scores == sorted(scores, reverse=True)
    for item in results:
        assert set(item) == {"text", "source", "file", "score"}
        assert isinstance(item["text"], str)
        assert isinstance(item["source"], str)
        assert isinstance(item["file"], str)
        assert isinstance(item["score"], float)
    top = results[0]
    assert top["source"] == "Aam sawalat (FAQ in Roman Urdu) › Refund kaise milta hai?"
    assert top["file"] == "19-aam-sawalat.md"
    assert top["text"] == ROMAN_REFUND_BODY


def test_K6c_controlled_search_returns_only_two_real_chunks() -> None:
    knowledge = _knowledge()
    client = memory_qdrant()
    embeddings = fake_embeddings()
    counts = knowledge.build_index(
        client,
        embeddings,
        collection="k6c-index",
        folder=str(HELP_DIR),
    )
    assert counts == {"pages": 20, "chunks": 53}
    index = client.Index("k6c-index")
    who_source = "Refund policy › Who can get a refund"
    fresh_source = "Refund time limits › Fresh items"
    index.fixed_matches = [
        _stored_match(index, who_source, 0.75),
        _stored_match(index, fresh_source, 0.90),
    ]
    result = knowledge.HelpSearch(
        client,
        embeddings,
        collection="k6c-index",
        min_score=0.6,
    ).search("Can I get a refund for milk?")
    assert result["found"] is True
    assert result["error"] is None
    results = result["results"]
    assert len(results) == 2
    assert [item["source"] for item in results] == [fresh_source, who_source]
    assert [item["file"] for item in results] == [
        "08-refund-time-limits.md",
        "07-refund-policy.md",
    ]
    sections = _source_sections()
    assert results[0]["text"] == sections[("08-refund-time-limits.md", "Fresh items")]
    assert results[1]["text"] == sections[
        ("07-refund-policy.md", "Who can get a refund")
    ]
    for item in results:
        assert set(item) == {"text", "source", "file", "score"}
        assert isinstance(item["score"], float)
    assert results[0]["score"] == pytest.approx(0.90)
    assert results[1]["score"] == pytest.approx(0.75)


def test_K7a_lahore_query_not_found_below_0_6() -> None:
    knowledge = _knowledge()
    client, embeddings = _build_with_fakes("k7a-index")
    query = "Do you have a shop in Lahore?"
    raw = client.Index("k7a-index").query(
        vector=embeddings.embed_query(query),
        top_k=1,
        include_metadata=True,
    )
    assert float(raw["matches"][0]["score"]) < 0.6
    result = knowledge.HelpSearch(
        client,
        embeddings,
        collection="k7a-index",
        min_score=0.6,
    ).search(query)
    assert result == {"found": False, "results": [], "error": None}


def test_K7b_delivery_hours_exact_body_found() -> None:
    knowledge = _knowledge()
    client, embeddings = _build_with_fakes("k7b-index")
    result = knowledge.HelpSearch(
        client,
        embeddings,
        collection="k7b-index",
        min_score=0.6,
    ).search(DELIVERY_HOURS_BODY)
    assert result["found"] is True
    assert result["error"] is None
    assert result["results"]
    top = result["results"][0]
    assert top["source"] == "Delivery times and fees › Delivery hours"
    assert top["score"] >= 0.6


def test_K7c_fake_score_0_59_not_found() -> None:
    result = _controlled_result(0.59)
    assert result == {"found": False, "results": [], "error": None}


def test_K7d_fake_score_0_60_found() -> None:
    result = _controlled_result(0.60)
    assert result["found"] is True
    assert result["error"] is None
    assert len(result["results"]) == 1
    assert result["results"][0]["source"] == "Refund policy › How refunds are approved"
    assert result["results"][0]["text"] == REFUND_APPROVED_BODY
    assert result["results"][0]["score"] == pytest.approx(0.60)


def test_K7e_fake_score_0_61_found() -> None:
    result = _controlled_result(0.61)
    assert result["found"] is True
    assert result["error"] is None
    assert len(result["results"]) == 1
    assert result["results"][0]["source"] == "Refund policy › How refunds are approved"
    assert result["results"][0]["score"] == pytest.approx(0.61)


def test_K8a_connection_error_returns_clear_not_found() -> None:
    knowledge = _knowledge()
    client, embeddings = _build_with_fakes("k8a-index")
    client.Index("k8a-index").query_error = ConnectionError("connection refused")
    result = knowledge.HelpSearch(
        client,
        embeddings,
        collection="k8a-index",
        min_score=0.6,
    ).search("What are your support hours?")
    _assert_unavailable(result)


def test_K8b_missing_index_or_embedding_error_not_found() -> None:
    knowledge = _knowledge()
    embeddings = fake_embeddings()
    missing_client = memory_qdrant()
    missing_result = knowledge.HelpSearch(
        missing_client,
        embeddings,
        collection="missing-index",
        min_score=0.6,
    ).search("What is the refund policy?")
    _assert_unavailable(missing_result)

    embedding_client = memory_qdrant()
    embedding_client.create_index(
        name="embedding-error-index",
        dimension=64,
        metric="cosine",
        spec=None,
    )
    embedding_result = knowledge.HelpSearch(
        embedding_client,
        _RaisingEmbeddings(),
        collection="embedding-error-index",
        min_score=0.6,
    ).search("What is the refund policy?")
    _assert_unavailable(embedding_result)


def test_Regressiona_phase1_staff_copilot_keeps_policies_md() -> None:
    from copilot.agent import _system_prompt
    from copilot.store import Store

    policies = (REPO_ROOT / "data" / "policies.md").read_text(encoding="utf-8")
    prompt = _system_prompt(
        Store(data_dir=str(REPO_ROOT / "data"), today="2026-12-21")
    )
    assert policies.strip() in prompt
    help_only_text = (
        "Karachi's water leaves white limescale. Once a month, boil half water "
        "and half white vinegar, leave it for an hour, then rinse well."
    )
    assert help_only_text in (HELP_DIR / "12-kettle-care.md").read_text(
        encoding="utf-8"
    )
    assert help_only_text not in prompt


def test_E1a_scripted_scoring_18_of_20() -> None:
    from evals.scoring import score_e1

    results = [(f"0{i:02d}-page.md", i <= 18) for i in range(1, 21)]
    score, details = score_e1(results)
    assert score == 18
    assert details["found_count"] == 18
    assert details["not_found_count"] == 2


def test_E1b_scripted_h19_found() -> None:
    from evals.scoring import score_e1

    results = [("19-aam-sawalat.md", True)]
    score, _ = score_e1(results)
    assert score == 1
