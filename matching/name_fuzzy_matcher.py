"""Typo-squatting detection via Levenshtein distance and pattern analysis."""

from __future__ import annotations

import re


def levenshtein_distance(s1: str, s2: str) -> int:
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)
    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr = [i + 1]
        for j, c2 in enumerate(s2):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (c1 != c2)))
        prev = curr
    return prev[-1]


TYPO_PATTERNS = [
    (r"([a-z])\1{2,}", "repeated_char"),
    (r"0", "zero_for_o"),
    (r"1", "one_for_l"),
    (r"[@$]", "symbol_substitution"),
]


class NameFuzzyMatcher:
    def __init__(self, typo_max_distance: int = 3) -> None:
        self.typo_max_distance = typo_max_distance

    def score_name_manipulation(self, listing_name: str, brand_name: str) -> tuple[float, list[str]]:
        """Return risk score 0-100 and flags."""
        flags = []
        name_lower = listing_name.lower()
        brand_lower = brand_name.lower()

        dist = levenshtein_distance(name_lower[: len(brand_lower) + 5], brand_lower)
        if 1 <= dist <= self.typo_max_distance:
            flags.append(f"typo_squatting_distance_{dist}")
        elif dist == 0 and brand_lower not in name_lower:
            flags.append("brand_name_fragment_match")

        for pattern, flag in TYPO_PATTERNS:
            if re.search(pattern, listing_name, re.I):
                flags.append(flag)

        # Homoglyph-style substitutions
        substitutions = [("nuetrogena", "neutrogena"), ("pume", "puma"), ("adiddas", "adidas"), ("nikee", "nike")]
        for wrong, correct in substitutions:
            if wrong in name_lower and correct in brand_lower:
                flags.append(f"known_typo_variant_{wrong}")

        if not flags:
            return 0.0, []
        risk = min(100.0, 25.0 * len(flags) + (15.0 if dist <= 2 else 0))
        return risk, flags

    def brand_in_name(self, listing_name: str, brand_name: str) -> bool:
        return brand_name.lower() in listing_name.lower()
