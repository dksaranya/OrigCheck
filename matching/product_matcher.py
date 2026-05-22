"""Semantic text matching with sentence-transformers fallback."""

from __future__ import annotations

import logging
import re
from difflib import SequenceMatcher

import numpy as np

from config.settings import get_settings
from origcheck.types import MatchResult, ProductListing

logger = logging.getLogger(__name__)

_model = None
_model_failed = False


def _get_model():
    global _model, _model_failed
    if _model_failed:
        return None
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer
            settings = get_settings()
            logger.info("Loading text embedding model: %s", settings.text_embedding_model)
            _model = SentenceTransformer(settings.text_embedding_model)
        except Exception as e:
            logger.warning("sentence-transformers unavailable, using fuzzy fallback: %s", e)
            _model_failed = True
            return None
    return _model


def _token_set(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def fuzzy_similarity(a: str, b: str) -> float:
    seq = SequenceMatcher(None, a.lower(), b.lower()).ratio()
    tokens_a, tokens_b = _token_set(a), _token_set(b)
    jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b) if tokens_a | tokens_b else 0
    return 0.5 * seq + 0.5 * jaccard


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


class ProductMatcher:
    def __init__(self) -> None:
        self.settings = get_settings()

    def embed(self, text: str) -> np.ndarray | None:
        model = _get_model()
        if model is None:
            return None
        return model.encode(text, normalize_embeddings=True)

    def similarity(self, a: str, b: str) -> float:
        vec_a, vec_b = self.embed(a), self.embed(b)
        if vec_a is not None and vec_b is not None:
            return cosine_similarity(vec_a, vec_b)
        return fuzzy_similarity(a, b)

    def match(
        self,
        listing: ProductListing,
        authentic_products: list[dict],
    ) -> MatchResult:
        if not authentic_products:
            return MatchResult(None, None, 0.0, None, 999, 0.0, False)

        best_sim = 0.0
        best_product = None

        for auth in authentic_products:
            sim = self.similarity(listing.name, auth["name"])
            if sim > best_sim:
                best_sim = sim
                best_product = auth

        from matching.name_fuzzy_matcher import levenshtein_distance

        brand_name = listing.brand or (best_product.get("brand_id", "") if best_product else "")
        edit_dist = levenshtein_distance(
            listing.name.lower()[: len(brand_name) + 20],
            brand_name.lower(),
        ) if brand_name else 99

        threshold = self.settings.text_similarity_threshold
        is_match = best_sim >= threshold

        return MatchResult(
            matched_authentic_id=best_product["id"] if best_product else None,
            matched_authentic_name=best_product["name"] if best_product else None,
            text_similarity=round(best_sim, 4),
            image_similarity=None,
            name_edit_distance=edit_dist,
            combined_confidence=best_sim,
            is_likely_match=is_match,
        )
