"""Local RAG vector store powered by ChromaDB with deterministic offline embeddings.

Uses ChromaDB as the primary local vector database (Python 3.12 / Docker / CI),
and falls back transparently to an in-memory cosine similarity vector engine if
ChromaDB is not installed in the current runtime.
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from typing import Any

from app.domain.models import KnowledgeDocument, RetrievedRunbook

try:
    import chromadb  # type: ignore[import-not-found]
except Exception:  # pragma: no cover - optional fallback for runtimes without chromadb wheels
    chromadb = None

EMBEDDING_DIM = 384

# Redaction placeholders & common EN/FR stopwords excluded from RAG embeddings
_STOPWORDS: frozenset[str] = frozenset(
    {
        "redacted",
        "hostname",
        "ipv4",
        "ipv6",
        "email",
        "phone",
        "username",
        "person",
        "financial",
        "mac",
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "into",
        "without",
        "are",
        "not",
        "all",
        "les",
        "des",
        "une",
        "pour",
        "avec",
        "dans",
        "sur",
        "par",
        "plus",
        "pas",
        "est",
        "sont",
        "depuis",
        "bonjour",
        "merci",
        "cordialement",
        "support",
        "contact",
        "place",
        "urgent",
        "lexicon",
        "expansion",
    }
)

# Bilingual technical & field synonym expansion aligned with the ITSM workbook
_BILINGUAL_SYNONYMS: dict[str, tuple[str, ...]] = {
    "caisse": ("pos", "revelation", "terminal", "lbr", "tpv"),
    "caisses": ("pos", "revelation", "terminal", "lbr", "tpv"),
    "tpe": ("tpe", "monetique", "pax", "q30", "a920", "paiement", "cb"),
    "q30": ("tpe", "monetique", "pax", "filaire", "paiement"),
    "a920": ("tpe", "monetique", "pax", "wifi", "tablette"),
    "monetique": ("tpe", "paiement", "cb", "pax"),
    "paiement": ("tpe", "monetique", "cb", "carte"),
    "kiosk": ("kiosk", "ux12", "borne", "a35", "unserviceable"),
    "ux12": ("kiosk", "ux12", "borne", "a35"),
    "borne": ("kiosk", "ux12", "a35"),
    "tablette": ("tablette", "bluetooth", "wifi", "epson", "socle", "a920"),
    "tablettes": ("tablette", "wifi", "multi-tablettes", "bluetooth", "epson"),
    "bluetooth": ("tablette", "bluetooth", "epson", "imprimante", "appairage"),
    "bitlocker": ("bitlocker", "mbam", "recovery", "key", "chiffrement", "bleu"),
    "mbam": ("bitlocker", "mbam", "recovery", "key", "48"),
    "recovery": ("bitlocker", "mbam", "key", "bleu"),
    "generique": ("generique", "generic", "ad", "active", "directory", "myid", "password"),
    "reinitialisation": ("reset", "password", "mot", "passe", "myid", "ad"),
    "myid": ("myid", "iam", "ad", "password", "mfa", "okta"),
    "vpn": ("vpn", "big-ip", "bigip", "edge", "teletravail"),
    "big": ("vpn", "big-ip", "bigip", "edge"),
    "bigip": ("vpn", "big-ip", "edge"),
    "wifi": ("wifi", "wi-fi", "certificat", "tablette", "reseau"),
    "opera": ("opera", "pms", "hotel", "cisa", "chrome"),
    "pms": ("opera", "pms", "hotel"),
    "guestpass": ("guestpass", "b-macs", "f/o", "r/c", "hotel"),
    "nod": ("nod", "ticketing", "portillon", "tourniquet"),
    "lana": ("lana", "appnet", "bureautique", "office"),
    "displaylink": ("displaylink", "dock", "lenovo", "ecran", "bureautique"),
    "outlook": ("outlook", "office", "bureautique", "f3", "e5"),
    "phishing": ("social", "engineering", "soc", "security", "mfa"),
    "ingenierie": ("social", "engineering", "soc", "security"),
    "sociale": ("social", "engineering", "soc", "security"),
    "reactiver": ("reactivation", "ad", "active", "directory", "iam"),
    "reactivation": ("reactivation", "ad", "active", "directory", "iam"),
}


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"\[[A-Z0-9_]+_REDACTED\]", " ", text)
    decomposed = unicodedata.normalize("NFKD", cleaned.lower())
    ascii_text = decomposed.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9\s._/-]", " ", ascii_text)


def compute_local_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Compute a deterministic L2-normalized hashed token + trigram embedding vector."""
    normalized = _normalize_text(text)
    raw_tokens = [
        tok
        for tok in re.split(r"[\s._-]+", normalized)
        if len(tok) >= 2 and tok not in _STOPWORDS
    ]

    features: list[tuple[str, float]] = []
    for tok in raw_tokens:
        features.append((f"w:{tok}", 2.5))
        if tok in _BILINGUAL_SYNONYMS:
            for syn in _BILINGUAL_SYNONYMS[tok]:
                features.append((f"w:{syn}", 2.0))
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append((f"g:{tok[i : i + 3]}", 0.35))

    vector = [0.0] * dim
    for feat, weight in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        bucket = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vector[bucket] += sign * weight

    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0.0:
        return vector
    return [v / norm for v in vector]


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=False))
    return max(0.0, min(1.0, dot))


class LocalRAGVectorStore:
    """ChromaDB-backed local vector store with pure-Python cosine fallback."""

    def __init__(
        self,
        persist_dir: str | None = None,
        collection_name: str = "itsm_resortops_runbooks",
    ) -> None:
        self._documents: dict[str, KnowledgeDocument] = {}
        self._memory_vectors: dict[str, list[float]] = {}
        self._collection: Any = None
        self._backend_name = "in-memory-cosine-fallback"

        if chromadb is not None:
            try:
                client = (
                    chromadb.PersistentClient(path=persist_dir)
                    if persist_dir
                    else chromadb.EphemeralClient()
                )
                self._collection = client.get_or_create_collection(
                    name=collection_name,
                    metadata={"hnsw:space": "cosine"},
                )
                self._backend_name = "chromadb"
            except Exception:
                self._collection = None
                self._backend_name = "in-memory-cosine-fallback"

    @property
    def backend_name(self) -> str:
        return self._backend_name

    @property
    def document_count(self) -> int:
        return len(self._documents)

    def index_documents(self, documents: list[KnowledgeDocument]) -> int:
        """Index KnowledgeDocument objects into ChromaDB (or memory fallback)."""
        self._documents.clear()
        self._memory_vectors.clear()

        if not documents:
            return 0

        ids: list[str] = []
        embeddings: list[list[float]] = []
        metadatas: list[dict[str, str]] = []
        raw_texts: list[str] = []

        for doc in documents:
            tags_str = " ".join(doc.tags)
            searchable = (
                f"{doc.title}\n{doc.title}\n{doc.domain}\n{doc.category}\n"
                f"{tags_str}\n{tags_str}\n{tags_str}\n{doc.content}"
            )
            vec = compute_local_embedding(searchable)
            self._documents[doc.doc_id] = doc
            self._memory_vectors[doc.doc_id] = vec

            ids.append(doc.doc_id)
            embeddings.append(vec)
            raw_texts.append(doc.content)
            metadatas.append(
                {
                    "kb_reference": doc.kb_reference,
                    "title": doc.title,
                    "domain": doc.domain,
                    "category": doc.category,
                    "ci_to_use": doc.ci_to_use,
                    "escalation_group": doc.escalation_group,
                    "script_reference": doc.script_reference or "",
                }
            )

        if self._collection is not None:
            self._collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=raw_texts,
                metadatas=metadatas,
            )

        return len(documents)

    def search(self, query: str, top_k: int = 3) -> list[RetrievedRunbook]:
        """Return top-k relevant ITSM runbooks ranked by semantic cosine similarity."""
        if not self._documents:
            return []

        query_vec = compute_local_embedding(query)
        limit = min(top_k, len(self._documents))
        scored: list[tuple[str, float]] = []

        if self._collection is not None:
            results = self._collection.query(
                query_embeddings=[query_vec],
                n_results=limit,
                include=["distances"],
            )
            ids_list = results.get("ids", [[]])[0]
            distances = results.get("distances", [[]])[0]
            for doc_id, dist in zip(ids_list, distances, strict=False):
                sim = max(0.0, min(1.0, 1.0 - float(dist)))
                scored.append((doc_id, sim))
        else:
            for doc_id, vec in self._memory_vectors.items():
                scored.append((doc_id, _cosine_similarity(query_vec, vec)))
            scored.sort(key=lambda item: item[1], reverse=True)
            scored = scored[:limit]

        retrieved: list[RetrievedRunbook] = []
        for doc_id, sim in scored:
            doc = self._documents.get(doc_id)
            if not doc:
                continue
            excerpt = " ".join(doc.content.splitlines()[:6]).strip()
            if len(excerpt) > 260:
                excerpt = excerpt[:257] + "..."
            retrieved.append(
                RetrievedRunbook(
                    doc_id=doc.doc_id,
                    kb_reference=doc.kb_reference,
                    title=doc.title,
                    domain=doc.domain,
                    category=doc.category,
                    ci_to_use=doc.ci_to_use,
                    escalation_group=doc.escalation_group,
                    similarity_score=round(sim, 3),
                    script_reference=doc.script_reference,
                    excerpt=excerpt,
                )
            )
        return retrieved

    def list_documents(self) -> list[KnowledgeDocument]:
        return list(self._documents.values())
