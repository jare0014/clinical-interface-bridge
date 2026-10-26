"""
Clinical Interface Bridge: Local Vector Indexer & Referral Search Harness
Offline-first semantic vector retrieval layer for clinical C-CDA narratives.
Supports local Ollama embeddings (qwen2.5-coder:7b / nomic-embed-text) with an
in-process deterministic TF-IDF cosine-similarity fallback when Ollama is offline.
Guarantees ZERO cloud PHI egress (strictly localhost / SQLite persistence).
"""

import math
import os
import re
import sqlite3
import json
import urllib.request
import urllib.error
import urllib.parse
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from scripts.ccda_parser import CCDADocument, CCDASection


@dataclass
class SemanticChunk:
    chunk_id: str
    text: str
    metadata: Dict[str, Any]
    vector: Optional[List[float]] = None
    similarity_score: float = 0.0


class LocalVectorIndexer:
    """
    Local zero-cloud-PHI semantic search indexer backed by SQLite.
    """

    def __init__(
        self,
        db_path: str = ":memory:",
        ollama_url: str = "http://localhost:11434",
        model_name: str = "qwen2.5-coder:7b"
    ):
        # Strict firewall check (CIB-EGRESS-20261004): validate parsed scheme & exact loopback hostname
        parsed = urllib.parse.urlparse(ollama_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or host not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError(f"Security Violation: Vector indexer must only target localhost (got {ollama_url})")

        self.db_path = db_path
        self.ollama_url = ollama_url.rstrip("/")
        self.model_name = model_name
        self.use_ollama = True

        # In-process vocabulary for fallback vectorization
        self._vocab: Dict[str, int] = {}
        self._idf: Dict[str, float] = {}

        self._init_db()

    def _init_db(self):
        self.conn = sqlite3.connect(self.db_path)
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS chunks (
                    chunk_id TEXT PRIMARY KEY,
                    doc_id TEXT,
                    patient_id TEXT,
                    section_type TEXT,
                    section_title TEXT,
                    text TEXT,
                    metadata_json TEXT,
                    vector_json TEXT
                )
            """)

    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r"\b[a-zA-Z0-9_\-]{2,}\b", text.lower())

    def _build_fallback_vector(self, text: str, dim: int = 128) -> List[float]:
        """
        Deterministic, bounded TF-IDF term-frequency vector fallback.
        Ensures consistent cosine similarity ranking even with no external daemon.
        """
        tokens = self._tokenize(text)
        if not tokens:
            return [0.0] * dim

        tf = {}
        for t in tokens:
            tf[t] = tf.get(t, 0) + 1

        vec = [0.0] * dim
        for t, count in tf.items():
            # Hash token deterministically to bucket index
            h = sum(ord(c) * (31 ** i) for i, c in enumerate(t[:8])) % dim
            weight = count * self._idf.get(t, 1.5)
            vec[h] += weight

        # Normalize vector to unit length
        norm = math.sqrt(sum(x * x for x in vec))
        if norm > 0:
            vec = [x / norm for x in vec]
        return vec

    def _get_ollama_embedding(self, text: str) -> Optional[List[float]]:
        if not self.use_ollama:
            return None

        url = f"{self.ollama_url}/api/embeddings"
        payload = json.dumps({
            "model": self.model_name,
            "prompt": text
        }).encode("utf-8")

        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"}
        )

        try:
            with urllib.request.urlopen(req, timeout=1.0) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    return data.get("embedding")
        except Exception:
            # Fallback gracefully to offline math embedder
            self.use_ollama = False
            return None

    def embed_text(self, text: str) -> List[float]:
        emb = self._get_ollama_embedding(text)
        if emb is not None:
            return emb
        return self._build_fallback_vector(text)

    def chunk_document(
        self,
        doc: CCDADocument,
        chunk_words: int = 80,
        overlap_words: int = 20
    ) -> List[SemanticChunk]:
        """
        Chunks C-CDA sections into semantic segments with provenance metadata.
        """
        chunks = []
        chunk_idx = 0

        for sec in doc.sections:
            raw_text = sec.text_content.strip()
            if not raw_text:
                continue

            words = raw_text.split()
            if len(words) <= chunk_words:
                chunks_text = [raw_text]
            else:
                chunks_text = []
                start = 0
                while start < len(words):
                    end = min(start + chunk_words, len(words))
                    chunk_slice = " ".join(words[start:end])
                    chunks_text.append(chunk_slice)
                    if end >= len(words):
                        break
                    start += (chunk_words - overlap_words)

            for part_idx, c_text in enumerate(chunks_text):
                chunk_id = f"{doc.document_id}_{sec.section_type}_{chunk_idx}"
                metadata = {
                    "doc_id": doc.document_id,
                    "patient_id": doc.patient_id,
                    "patient_name": doc.patient_name,
                    "effective_time": doc.effective_time,
                    "section_type": sec.section_type,
                    "section_title": sec.title,
                    "part_index": part_idx
                }
                chunks.append(SemanticChunk(chunk_id=chunk_id, text=c_text, metadata=metadata))
                chunk_idx += 1

        return chunks

    def index_document(self, doc: CCDADocument) -> int:
        """
        Chunks and stores document sections in SQLite.
        """
        chunks = self.chunk_document(doc)
        # Update corpus IDF frequencies
        for chunk in chunks:
            for token in set(self._tokenize(chunk.text)):
                self._idf[token] = self._idf.get(token, 0.0) + 1.0

        with self.conn:
            for chunk in chunks:
                vec = self.embed_text(chunk.text)
                chunk.vector = vec
                self.conn.execute("""
                    INSERT OR REPLACE INTO chunks 
                    (chunk_id, doc_id, patient_id, section_type, section_title, text, metadata_json, vector_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    chunk.chunk_id,
                    chunk.metadata.get("doc_id", ""),
                    chunk.metadata.get("patient_id", ""),
                    chunk.metadata.get("section_type", ""),
                    chunk.metadata.get("section_title", ""),
                    chunk.text,
                    json.dumps(chunk.metadata),
                    json.dumps(vec)
                ))
        return len(chunks)

    def _cosine_similarity(self, v1: List[float], v2: List[float]) -> float:
        if len(v1) != len(v2):
            return 0.0
        dot = sum(a * b for a, b in zip(v1, v2))
        norm1 = math.sqrt(sum(a * a for a in v1))
        norm2 = math.sqrt(sum(b * b for b in v2))
        if norm1 == 0.0 or norm2 == 0.0:
            return 0.0
        return dot / (norm1 * norm2)

    def search_referral(
        self,
        referral_text: str,
        top_k: int = 3,
        section_filter: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Searches the local vector index for clinical sections matching a referral reason.
        """
        query_vec = self.embed_text(referral_text)
        cursor = self.conn.cursor()

        if section_filter:
            cursor.execute(
                "SELECT chunk_id, section_type, section_title, text, metadata_json, vector_json FROM chunks WHERE section_type = ?",
                (section_filter,)
            )
        else:
            cursor.execute("SELECT chunk_id, section_type, section_title, text, metadata_json, vector_json FROM chunks")

        rows = cursor.fetchall()
        scored_results = []

        for row in rows:
            chunk_id, sec_type, sec_title, text, meta_json, vec_json = row
            target_vec = json.loads(vec_json)
            score = self._cosine_similarity(query_vec, target_vec)

            # Query keyword term bonus for high-specificity clinical terms (e.g. "aneurysm", "migraine", "oligoclonal")
            q_tokens = set(self._tokenize(referral_text))
            doc_tokens = set(self._tokenize(text))
            overlap_count = len(q_tokens.intersection(doc_tokens))
            adjusted_score = score + (overlap_count * 0.05)

            scored_results.append({
                "chunk_id": chunk_id,
                "score": round(adjusted_score, 4),
                "section_type": sec_type,
                "section_title": sec_title,
                "text": text,
                "metadata": json.loads(meta_json)
            })

        # Rank descending
        scored_results.sort(key=lambda r: r["score"], reverse=True)
        return scored_results[:top_k]
