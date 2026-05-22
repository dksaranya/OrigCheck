"""CLIP image similarity — optional, skipped if unavailable."""

from __future__ import annotations

import logging
from io import BytesIO

import requests

from config.settings import get_settings
from origcheck.types import ProductListing

logger = logging.getLogger(__name__)

_clip_model = None
_clip_processor = None
_clip_failed = False


def _load_clip():
    global _clip_model, _clip_processor, _clip_failed
    if _clip_failed:
        return None, None
    if _clip_model is None:
        try:
            from transformers import CLIPModel, CLIPProcessor
            settings = get_settings()
            _clip_processor = CLIPProcessor.from_pretrained(settings.clip_model)
            _clip_model = CLIPModel.from_pretrained(settings.clip_model)
        except Exception as e:
            logger.warning("CLIP unavailable, skipping image matching: %s", e)
            _clip_failed = True
            return None, None
    return _clip_model, _clip_processor


def _fetch_image(url: str):
    try:
        from PIL import Image
        resp = requests.get(url, timeout=10, headers={"User-Agent": "OrigCheck/1.0"})
        resp.raise_for_status()
        return Image.open(BytesIO(resp.content)).convert("RGB")
    except Exception:
        return None


class ImageMatcher:
    def __init__(self) -> None:
        self.settings = get_settings()

    def embed_image(self, image_url: str):
        model, processor = _load_clip()
        if model is None:
            return None
        img = _fetch_image(image_url)
        if img is None:
            return None
        import numpy as np
        inputs = processor(images=img, return_tensors="pt")
        features = model.get_image_features(**inputs)
        if hasattr(features, "detach"):
            tensor = features
        elif hasattr(features, "pooler_output"):
            tensor = features.pooler_output
        else:
            return None
        vec = tensor.detach().cpu().numpy().flatten()
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    def compare(self, listing: ProductListing, authentic_images: list[str]) -> float | None:
        if not listing.images or not authentic_images:
            return None
        import numpy as np
        listing_vec = self.embed_image(listing.images[0])
        if listing_vec is None:
            return None
        best = 0.0
        for auth_url in authentic_images[:3]:
            auth_vec = self.embed_image(auth_url)
            if auth_vec is None:
                continue
            sim = float(np.dot(listing_vec, auth_vec))
            best = max(best, sim)
        return best
