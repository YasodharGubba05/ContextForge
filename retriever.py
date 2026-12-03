"""Lightweight hybrid retriever for the synthetic ERP knowledge base."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from models import KBDocument, RetrievedChunk

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "could", "do", "does", "for", "from", "had", "has", "have", "if", "in",
    "into", "is", "it", "its", "may", "must", "not", "of", "on", "or", "should",
    "so", "such", "than", "that", "the", "their", "them", "then", "there",
    "these", "they", "this", "to", "was", "were", "when", "where", "which",
    "while", "will", "with", "would",
}

# Lightweight ERP domain term normalization / expansion for better recall without embeddings.
_ERP_SYNONYMS: dict[str, set[str]] = {
    "inventory": {"stock", "atp", "onhand", "available", "shortage", "warehouse"},
    "stock": {"inventory", "atp", "onhand", "available"},
    "available": {"atp", "net_atp", "unrestricted", "inventory"},
    "quantity": {"qty", "quantities", "units", "amount"},
    "quantities": {"qty", "quantity", "units"},
    "approve": {"approval", "approved", "approving", "release"},
    "approved": {"approval", "approve", "approving", "release"},
    "approval": {"approve", "approved", "workflow", "hold"},
    "sales": {"order", "orders", "otc", "zor", "zre", "zedi"},
    "order": {"orders", "sales", "otc", "backorder", "line"},
    "orders": {"order", "sales", "otc", "backorder"},
    "backorder": {"partial", "shortage", "split", "reschedule"},
    "warehouse": {"plant", "allocation", "storage", "sloc", "dc"},
    "prevent": {"block", "blocking", "hold", "validation", "reject"},
    "exceed": {"exceeds", "shortage", "greater", "insufficient"},
    "exceeds": {"exceed", "shortage", "insufficient"},
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]


def _expand_query_tokens(tokens: Iterable[str]) -> set[str]:
    expanded = set(tokens)
    for tok in list(expanded):
        expanded.update(_ERP_SYNONYMS.get(tok, set()))
    return expanded


def _parse_frontmatter(raw_text: str) -> tuple[dict[str, str], str]:
    if not raw_text.startswith("---"):
        return {}, raw_text
    parts = raw_text.split("---", 2)
    if len(parts) < 3:
        return {}, raw_text
    meta_block, body = parts[1], parts[2].strip()
    meta: dict[str, str] = {}
    for line in meta_block.strip().splitlines():
        if ":" in line:
            key, val = line.split(":", 1)
            meta[key.strip().lower()] = val.strip()
    return meta, body


def load_knowledge_base(kb_dir: str | Path) -> list[KBDocument]:
    """Load all Markdown documents from the KB directory."""
    kb_path = Path(kb_dir)
    if not kb_path.exists():
        raise FileNotFoundError(f"Knowledge base directory not found: {kb_path}")

    docs: list[KBDocument] = []
    for file_path in sorted(kb_path.glob("*.md")):
        raw = file_path.read_text(encoding="utf-8")
        meta, body = _parse_frontmatter(raw)
        tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
        docs.append(
            KBDocument(
                doc_id=meta.get("id", file_path.stem),
                title=meta.get("title", file_path.stem),
                domain=meta.get("domain", "General ERP"),
                system=meta.get("system", "Core ERP"),
                owner=meta.get("owner", "ERP Operations"),
                last_updated=meta.get("last_updated", "Unknown"),
                doc_type=meta.get("doc_type", "Document"),
                tags=tags,
                file_path=str(file_path),
                content=body,
            )
        )
    return docs


def _split_sections(doc: KBDocument) -> list[tuple[str, str]]:
    """Split a Markdown document into (section_heading, section_text) pairs."""
    sections: list[tuple[str, str]] = []
    current_heading = doc.title
    current_lines: list[str] = []

    for line in doc.content.splitlines():
        if line.startswith("## "):
            if current_lines:
                body = "\n".join(current_lines).strip()
                if body:
                    sections.append((current_heading, body))
            current_heading = line.lstrip("#").strip()
            current_lines = [line]
        elif line.startswith("# "):
            continue
        else:
            current_lines.append(line)

    if current_lines:
        body = "\n".join(current_lines).strip()
        if body:
            sections.append((current_heading, body))

    return sections or [(doc.title, doc.content)]


class ERPKnowledgeRetriever:
    """Hybrid TF-IDF + ERP-keyword retriever over synthetic ERP documents."""

    def __init__(self, kb_dir: str | Path = "kb") -> None:
        self.kb_dir = Path(kb_dir)
        self.documents = load_knowledge_base(self.kb_dir)
        self._chunk_records: list[dict] = []
        self._corpus_texts: list[str] = []

        for doc in self.documents:
            for heading, body in _split_sections(doc):
                searchable = (
                    f"{doc.doc_id} {doc.title} {doc.domain} {' '.join(doc.tags)} "
                    f"{heading}\n{body}"
                )
                self._chunk_records.append(
                    {
                        "doc": doc,
                        "heading": heading,
                        "body": body,
                        "tokens": set(_tokenize(searchable)),
                        "tag_tokens": set(_tokenize(" ".join(doc.tags) + " " + doc.title)),
                    }
                )
                self._corpus_texts.append(searchable)

        self._vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            stop_words="english",
            lowercase=True,
        )
        self._matrix = self._vectorizer.fit_transform(self._corpus_texts)

    def retrieve(
        self,
        query: str,
        top_k: int = 6,
        min_score: float = 0.20,
        one_per_doc: bool = True,
    ) -> list[RetrievedChunk]:
        """Retrieve relevant ERP context chunks ranked by hybrid relevance."""
        if not query.strip() or not self._chunk_records:
            return []

        query_tokens = _tokenize(query)
        expanded_query_tokens = _expand_query_tokens(query_tokens)
        expanded_query_text = query + " " + " ".join(sorted(expanded_query_tokens))

        q_vec = self._vectorizer.transform([expanded_query_text])
        tfidf_scores = cosine_similarity(q_vec, self._matrix).flatten()

        scored: list[RetrievedChunk] = []
        for idx, rec in enumerate(self._chunk_records):
            doc: KBDocument = rec["doc"]
            chunk_tokens: set[str] = rec["tokens"]
            tag_tokens: set[str] = rec["tag_tokens"]

            direct_matches = sorted(set(query_tokens) & chunk_tokens)
            expanded_matches = sorted(expanded_query_tokens & chunk_tokens)
            tag_matches = sorted(expanded_query_tokens & tag_tokens)

            direct_ratio = len(direct_matches) / max(len(set(query_tokens)), 1)
            expanded_ratio = len(expanded_matches) / max(len(expanded_query_tokens), 1)
            tag_bonus = min(0.25, 0.06 * len(tag_matches))

            raw_score = (
                0.55 * float(tfidf_scores[idx])
                + 0.25 * direct_ratio
                + 0.20 * expanded_ratio
                + tag_bonus
            )
            score = round(min(0.99, raw_score), 3)

            if score < min_score:
                continue

            matched = direct_matches or expanded_matches[:6]
            scored.append(
                RetrievedChunk(
                    doc_id=doc.doc_id,
                    title=doc.title,
                    domain=doc.domain,
                    system=doc.system,
                    owner=doc.owner,
                    doc_type=doc.doc_type,
                    last_updated=doc.last_updated,
                    section_heading=rec["heading"],
                    excerpt=rec["body"],
                    score=score,
                    matched_terms=matched[:8],
                )
            )

        scored.sort(key=lambda c: c.score, reverse=True)

        if not one_per_doc:
            return scored[:top_k]

        # Keep the best-matching section per document while merging top matched excerpts
        by_doc: dict[str, RetrievedChunk] = {}
        doc_extra_sections: dict[str, list[str]] = {}
        for chunk in scored:
            if chunk.doc_id not in by_doc:
                by_doc[chunk.doc_id] = chunk
                doc_extra_sections[chunk.doc_id] = [chunk.excerpt]
            else:
                if len(doc_extra_sections[chunk.doc_id]) < 3:
                    doc_extra_sections[chunk.doc_id].append(chunk.excerpt)

        results: list[RetrievedChunk] = []
        for doc_id, primary in by_doc.items():
            combined_excerpt = "\n\n---\n\n".join(doc_extra_sections[doc_id])
            results.append(primary.model_copy(update={"excerpt": combined_excerpt}))
        results.sort(key=lambda c: c.score, reverse=True)
        return results[:top_k]
