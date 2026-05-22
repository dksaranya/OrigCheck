"""LLM verdict generation with RAG-grounded evidence — Groq primary."""

from __future__ import annotations

import json
import logging
import re

from config.settings import get_settings
from rag.retriever import AuthenticRetriever
from origcheck.types import FakeRiskResult, LLMVerdict, ProductListing

logger = logging.getLogger(__name__)


VERDICT_SYSTEM = """You are OrigCheck, an academic research tool that analyzes e-commerce listing anomalies.
NEVER state a product is definitively fake. Use language like "shows suspicious signals", "anomaly detected", "risk indicators suggest".
Always cite specific evidence from the provided data. Be concise and consumer-friendly.
Respond with valid JSON only."""


class LLMAnalyzer:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.retriever = AuthenticRetriever()

    def _llm_configured(self) -> bool:
        if self.settings.llm_provider == "groq":
            return bool(self.settings.groq_api_key)
        return bool(self.settings.openai_api_key)

    def _build_prompt(
        self,
        listing: ProductListing,
        risk: FakeRiskResult,
        authentic_profile: dict | None,
    ) -> str:
        auth_text = json.dumps(authentic_profile, indent=2, default=str) if authentic_profile else "No authentic profile found."
        signals_text = json.dumps(risk.to_dict(), indent=2)
        listing_text = json.dumps(listing.to_dict(), indent=2, default=str)

        return f"""Compare this marketplace listing against the authentic product profile.

AUTHENTIC PROFILE:
{auth_text}

SUSPICIOUS LISTING:
{listing_text}

RISK SIGNALS:
{signals_text}

Write a plain-English anomaly report (2-4 sentences) citing specific evidence.
Return JSON with keys: verdict_text, verdict_label (Verified Authentic/Suspicious/Likely Anomaly/Insufficient Data),
confidence (0-1), evidence_points (list of 3 strings), recommended_action."""

    def analyze(
        self,
        listing: ProductListing,
        risk: FakeRiskResult,
        authentic: dict | None = None,
    ) -> LLMVerdict:
        if not authentic:
            profiles = self.retriever.retrieve(listing.name, listing.category, n_results=1)
            authentic = profiles[0] if profiles else None

        if not self._llm_configured():
            return self._fallback_verdict(listing, risk, authentic)

        try:
            if self.settings.llm_provider == "groq":
                return self._groq_verdict(listing, risk, authentic, mode="search")
            return self._openai_verdict(listing, risk, authentic)
        except Exception as e:
            logger.warning("LLM call failed, using fallback: %s", e)
            return self._fallback_verdict(listing, risk, authentic)

    def analyze_url_comparison(
        self,
        listing: ProductListing,
        reference: ProductListing,
        risk: FakeRiskResult,
        classification: dict,
        authentic: dict | None = None,
    ) -> LLMVerdict:
        if not self._llm_configured():
            return self._fallback_url_verdict(listing, reference, risk, classification)

        try:
            prompt = self._build_url_comparison_prompt(listing, reference, risk, classification)
            if self.settings.llm_provider == "groq":
                from groq import Groq
                client = Groq(api_key=self.settings.groq_api_key)
                response = client.chat.completions.create(
                    model=self.settings.llm_model,
                    messages=[
                        {"role": "system", "content": VERDICT_SYSTEM},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.2,
                    max_tokens=1024,
                )
                raw = response.choices[0].message.content or "{}"
                data = self._parse_json_response(raw)
                return self._verdict_from_data(data)
            return self._fallback_url_verdict(listing, reference, risk, classification)
        except Exception as e:
            logger.warning("URL comparison LLM failed: %s", e)
            return self._fallback_url_verdict(listing, reference, risk, classification)

    def _build_url_comparison_prompt(
        self,
        listing: ProductListing,
        reference: ProductListing,
        risk: FakeRiskResult,
        classification: dict,
    ) -> str:
        return f"""The user pasted this REFERENCE product link as the authentic baseline:
{json.dumps(reference.to_dict(), indent=2, default=str)}

Compare this OTHER marketplace listing:
{json.dumps(listing.to_dict(), indent=2, default=str)}

Risk signals: {json.dumps(risk.to_dict(), indent=2)}
Pre-classification: {json.dumps(classification, indent=2)}

Explain whether this other listing is likely the SAME genuine product (possibly on sale), or a suspicious/fake listing.
If price is lower, distinguish a legitimate sale (official seller, matching MRP, sale badges) from a counterfeit.
NEVER say "definitely fake" — use "likely", "suggests", "risk indicators".

Return JSON: verdict_text, verdict_label (Likely Authentic / Likely Authentic - On Sale / Suspicious / Likely Fake / Reference),
confidence (0-1), evidence_points (3 strings), recommended_action"""

    def _fallback_url_verdict(
        self,
        listing: ProductListing,
        reference: ProductListing,
        risk: FakeRiskResult,
        classification: dict,
    ) -> LLMVerdict:
        label = classification.get("authenticity_display", "Suspicious")
        reason = classification.get("authenticity_reason", "")
        evidence = risk.triggered_flags[:3] or [reason]
        if classification.get("is_likely_sale"):
            evidence = classification.get("sale_flags", [])[:3] + evidence

        return LLMVerdict(
            verdict_text=reason,
            verdict_label=label,
            confidence=0.7 if classification.get("authenticity_label") == "likely_authentic" else 0.5,
            evidence_points=evidence[:3],
            recommended_action=(
                "Safe to consider if seller is official and packaging matches."
                if classification.get("authenticity_label") in ("likely_authentic", "likely_authentic_sale")
                else "Verify seller reviews, MRP label, and ingredient list before purchasing."
            ),
            structured={"classification": classification, "fallback": True},
        )

    def _groq_verdict(self, listing: ProductListing, risk: FakeRiskResult, authentic: dict | None, mode: str = "search") -> LLMVerdict:
        from groq import Groq

        client = Groq(api_key=self.settings.groq_api_key)
        prompt = self._build_prompt(listing, risk, authentic)
        response = client.chat.completions.create(
            model=self.settings.llm_model,
            messages=[
                {"role": "system", "content": VERDICT_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=1024,
        )
        raw = response.choices[0].message.content or "{}"
        data = self._parse_json_response(raw)
        return self._verdict_from_data(data)

    def _openai_verdict(self, listing: ProductListing, risk: FakeRiskResult, authentic: dict | None) -> LLMVerdict:
        from openai import OpenAI

        client = OpenAI(api_key=self.settings.openai_api_key)
        prompt = self._build_prompt(listing, risk, authentic)
        response = client.chat.completions.create(
            model=self.settings.llm_model,
            messages=[
                {"role": "system", "content": VERDICT_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        data = json.loads(response.choices[0].message.content or "{}")
        return self._verdict_from_data(data)

    @staticmethod
    def _parse_json_response(raw: str) -> dict:
        raw = raw.strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                return json.loads(match.group())
            raise

    @staticmethod
    def _verdict_from_data(data: dict) -> LLMVerdict:
        return LLMVerdict(
            verdict_text=data.get("verdict_text", ""),
            verdict_label=data.get("verdict_label", "Suspicious"),
            confidence=float(data.get("confidence", 0.5)),
            evidence_points=data.get("evidence_points", []),
            recommended_action=data.get(
                "recommended_action",
                "Verify seller and compare with brand official site.",
            ),
            structured=data,
        )

    def _fallback_verdict(self, listing: ProductListing, risk: FakeRiskResult, authentic: dict | None) -> LLMVerdict:
        flag_count = len(risk.triggered_flags)
        label_map = {
            "Low": "Verified Authentic",
            "Medium": "Suspicious",
            "High": "Likely Anomaly",
            "Critical": "Likely Anomaly",
        }
        evidence = risk.triggered_flags[:3] or ["No strong signals detected"]

        text_parts = [
            f"This listing on {listing.platform} shows {flag_count} anomaly signal(s) "
            f"with an overall risk score of {risk.overall_score:.0f}/100.",
        ]
        if risk.triggered_flags:
            text_parts.append(f"Key indicators: {', '.join(risk.triggered_flags[:5])}.")
        text_parts.append("This is a risk assessment, not a legal determination of authenticity.")

        return LLMVerdict(
            verdict_text=" ".join(text_parts),
            verdict_label=label_map.get(risk.risk_label, "Suspicious"),
            confidence=min(0.9, risk.overall_score / 100),
            evidence_points=evidence,
            recommended_action="Compare with brand official website and check seller credentials before purchasing.",
            structured={"fallback": True, "risk_label": risk.risk_label},
        )
