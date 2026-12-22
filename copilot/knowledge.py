"""Help center knowledge base helpers.

Loads help pages from `data/help/` and splits them into body-only chunks at
their `##` section headings.
"""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_pinecone import PineconeVectorStore
from pinecone import ServerlessSpec


def _title_from_page(content: str, fallback: str) -> str:
    """Return the text after the first `# ` heading, or the fallback."""
    for line in content.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
            if title:
                return title
    return fallback


def _sections_from_page(content: str) -> list[tuple[str, str]]:
    """Return (heading, body) pairs for every `## ` section in a page."""
    sections: list[tuple[str, str]] = []
    heading: str | None = None
    body_lines: list[str] = []

    for line in content.splitlines():
        if line.startswith("## "):
            if heading is not None:
                sections.append((heading, "\n".join(body_lines).strip()))
            heading = line[3:].strip()
            body_lines = []
        elif heading is not None:
            body_lines.append(line)

    if heading is not None:
        sections.append((heading, "\n".join(body_lines).strip()))
    return sections


def _split_long_body(body: str, max_chars: int) -> list[str]:
    """Split a body longer than max_chars at word boundaries with overlap."""
    if len(body) <= max_chars:
        return [body]

    overlap = min(50, max(1, max_chars // 4))
    chunks: list[str] = []
    start = 0
    length = len(body)

    while start < length:
        limit = min(start + max_chars, length)
        if limit < length:
            break_at = body.rfind(" ", start + 1, limit + 1)
            end = break_at if break_at > start else limit
        else:
            end = limit

        chunk = body[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= length:
            break

        target = max(start + 1, end - overlap)
        space = body.find(" ", target, end)
        if space != -1:
            next_start = space + 1
        else:
            earlier = body.rfind(" ", start + 1, end)
            next_start = earlier + 1 if earlier > start else end
        if next_start <= start:
            next_start = max(start + 1, end)
        if next_start >= end:
            earlier = body.rfind(" ", start + 1, end)
            next_start = earlier + 1 if earlier > start else end
        if next_start <= start:
            next_start = end
        start = next_start

    return chunks


def load_help_pages(folder: str | Path = "data/help") -> list[Document]:
    """Load the Markdown help pages from a folder.

    Returns one LangChain Document per `.md` file in sorted order, with
    metadata `file` (the file name) and `title` (the `# ` heading).
    """
    help_folder = Path(folder)
    pages: list[Document] = []
    for path in sorted(help_folder.glob("*.md")):
        if path.name == "policies.md":
            continue
        content = path.read_text(encoding="utf-8")
        pages.append(
            Document(
                page_content=content,
                metadata={
                    "file": path.name,
                    "title": _title_from_page(content, path.stem),
                },
            )
        )
    return pages


def split_pages(
    pages: Iterable[Document],
    max_chars: int = 800,
) -> list[Document]:
    """Split help pages into body-only chunks at `## ` section headings.

    Each chunk has `file`, `title`, `heading` and `source` metadata, where
    `source` is `"Title › Heading"`. Sections up to `max_chars` characters
    stay as one chunk; longer sections are split at word boundaries into
    chunks of at most `max_chars` characters with a small overlap.
    """
    chunks: list[Document] = []
    for page in pages:
        title = str(
            page.metadata.get("title")
            or _title_from_page(page.page_content, "Help page")
        )
        file_name = str(page.metadata.get("file", ""))
        for heading, body in _sections_from_page(page.page_content):
            metadata = {
                "file": file_name,
                "title": title,
                "heading": heading,
                "source": f"{title} › {heading}",
            }
            for text in _split_long_body(body, max_chars):
                chunks.append(Document(page_content=text, metadata=dict(metadata)))
    return chunks


def build_index(
    client: Any,
    embeddings: Any,
    collection: str = "quickbasket_help",
    folder: str | Path = "data/help",
) -> dict[str, int]:
    """Rebuild a Pinecone help index and store all help chunks in it.

    Measures the supplied embedding size, deletes the named index when it
    exists, creates it again with that dimension and cosine similarity, and
    stores every chunk through `PineconeVectorStore` with `async_req=False`.
    Returns the number of pages and chunks stored.
    """
    pages = load_help_pages(folder)
    chunks = split_pages(pages)
    dimension = len(embeddings.embed_query("dimension probe"))

    if client.has_index(collection):
        client.delete_index(collection)

    client.create_index(
        name=collection,
        dimension=dimension,
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-east-1"),
    )

    index = client.Index(collection)
    vector_store = PineconeVectorStore(index=index, embedding=embeddings)
    vector_store.add_documents(chunks, async_req=False)
    return {"pages": len(pages), "chunks": len(chunks)}


def _unavailable_search_result() -> dict[str, Any]:
    """Return the safe not-found shape when help search cannot run."""
    return {
        "found": False,
        "results": [],
        "error": "Help center search is unavailable.",
    }


class HelpSearch:
    """Search the help center index with the supplied embeddings and cutoff."""

    def __init__(
        self,
        client: Any,
        embeddings: Any,
        collection: str = "quickbasket_help",
        min_score: float = 0.6,
    ) -> None:
        """Keep the supplied client, embeddings, index name and cutoff."""
        self._client = client
        self._embeddings = embeddings
        self._collection = collection
        self._min_score = float(min_score)

    def search(self, query: str) -> dict[str, Any]:
        """Embed the query and return up to three passing help chunks."""
        try:
            if not self._client.has_index(self._collection):
                return _unavailable_search_result()
            index = self._client.Index(self._collection)
            vector_store = PineconeVectorStore(
                index=index,
                embedding=self._embeddings,
            )
            matches = vector_store.similarity_search_with_score(query, k=3)
            results = [
                {
                    "text": document.page_content,
                    "source": str(document.metadata.get("source", "")),
                    "file": str(document.metadata.get("file", "")),
                    "score": float(score),
                }
                for document, score in matches
            ]
            passing = [
                result for result in results if result["score"] >= self._min_score
            ]
            passing.sort(key=lambda item: item["score"], reverse=True)
            if not passing:
                return {"found": False, "results": [], "error": None}
            return {"found": True, "results": passing[:3], "error": None}
        except Exception:
            return _unavailable_search_result()
