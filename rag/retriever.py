"""Retrieve authentic product profiles from ChromaDB or memory fallback."""

from __future__ import annotations

from difflib import SequenceMatcher

from rag.indexer import _memory_store, get_chroma_collection


class AuthenticRetriever:
    def __init__(self) -> None:
        self.collection = get_chroma_collection()

    def retrieve(self, query: str, category: str | None = None, n_results: int = 3) -> list[dict]:
        if self.collection:
            where = {"category": category} if category and category != "general" else None
            try:
                results = self.collection.query(
                    query_texts=[query],
                    n_results=n_results,
                    where=where,
                )
            except Exception:
                results = self.collection.query(query_texts=[query], n_results=n_results)
            return self._parse_chroma_results(results)

        return self._memory_search(query, n_results)

    def _memory_search(self, query: str, n_results: int) -> list[dict]:
        scored = []
        for doc_id, entry in _memory_store.items():
            doc = entry.get("document", "")
            score = SequenceMatcher(None, query.lower(), doc.lower()).ratio()
            scored.append((score, doc_id, entry))
        scored.sort(reverse=True)
        return [
            {
                "chroma_id": doc_id,
                "metadata": entry.get("metadata", {}),
                "document": entry.get("document", ""),
                "similarity": score,
            }
            for score, doc_id, entry in scored[:n_results]
        ]

    @staticmethod
    def _parse_chroma_results(results: dict) -> list[dict]:
        profiles = []
        if not results or not results.get("ids"):
            return profiles
        for i, doc_id in enumerate(results["ids"][0]):
            meta = results["metadatas"][0][i] if results.get("metadatas") else {}
            doc = results["documents"][0][i] if results.get("documents") else ""
            distance = results["distances"][0][i] if results.get("distances") else 0
            profiles.append({
                "chroma_id": doc_id,
                "metadata": meta,
                "document": doc,
                "similarity": 1 - distance,
            })
        return profiles

    def get_by_brand(self, brand_id: str, n_results: int = 20) -> list[dict]:
        if self.collection:
            try:
                results = self.collection.get(where={"brand_id": brand_id}, limit=n_results)
            except Exception:
                return []
            profiles = []
            for i, doc_id in enumerate(results.get("ids", [])):
                profiles.append({
                    "chroma_id": doc_id,
                    "metadata": results["metadatas"][i] if results.get("metadatas") else {},
                    "document": results["documents"][i] if results.get("documents") else "",
                })
            return profiles
        return [
            {"chroma_id": k, "metadata": v.get("metadata", {}), "document": v.get("document", "")}
            for k, v in _memory_store.items()
            if v.get("metadata", {}).get("brand_id") == brand_id
        ][:n_results]
