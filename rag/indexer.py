"""Embed authentic products into ChromaDB with in-memory fallback."""

from __future__ import annotations

import logging
from typing import Any

from config.settings import get_settings

logger = logging.getLogger(__name__)

_collection = None
_client = None
_chroma_failed = False
_memory_store: dict[str, dict] = {}


def get_chroma_collection():
    global _client, _collection, _chroma_failed
    if _chroma_failed:
        return None
    if _collection is None:
        try:
            import chromadb
            from chromadb.config import Settings as ChromaSettings
            settings = get_settings()
            _client = chromadb.PersistentClient(
                path=settings.chroma_persist_dir,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            _collection = _client.get_or_create_collection(
                name="authentic_products",
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as e:
            logger.warning("ChromaDB unavailable, using in-memory store: %s", e)
            _chroma_failed = True
            return None
    return _collection


class AuthenticIndexer:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.collection = get_chroma_collection()

    def index_product(self, product: dict[str, Any]) -> str:
        doc_text = self._build_document(product)
        chroma_id = f"auth_{product['id']}"
        if self.collection:
            self.collection.upsert(
                ids=[chroma_id],
                documents=[doc_text],
                metadatas=[{
                    "brand_id": product.get("brand_id", ""),
                    "category": product.get("category", ""),
                    "name": product.get("name", "")[:200],
                    "price": float(product.get("price") or 0),
                    "mrp": float(product.get("mrp") or 0),
                }],
            )
        else:
            _memory_store[chroma_id] = {"document": doc_text, "metadata": product}
        return chroma_id

    def index_batch(self, products: list[dict[str, Any]]) -> list[str]:
        return [self.index_product(p) for p in products]

    @staticmethod
    def _build_document(product: dict) -> str:
        parts = [
            product.get("name", ""),
            product.get("brand_id", ""),
            product.get("description", ""),
            product.get("ingredients", ""),
            f"Price: {product.get('price', '')} MRP: {product.get('mrp', '')}",
        ]
        return " | ".join(p for p in parts if p)
