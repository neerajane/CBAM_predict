"""Grounded public-web lookup for comparable Indian CBAM-sector companies."""
from dataclasses import dataclass
from datetime import date
import json
import math
from typing import Any
from urllib.parse import urlparse

import requests


GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
GEMINI_MODEL = "gemini-3.8-flash"
SUPPORTED_SECTORS = {"Steel", "Aluminium"}

# Demo estimates are not values disclosed by these companies.
FALLBACK_PEERS = {
    "Steel": [
        ("Tata Steel", 2.10, "crude steel"),
        ("JSW Steel", 2.20, "crude steel"),
        ("AM/NS India", 2.36, "crude steel"),
        ("Steel Authority of India (SAIL)", 2.50, "crude steel"),
        ("Jindal Steel", 2.70, "crude steel"),
    ],
    "Aluminium": [
        ("Hindalco Industries", 8.0, "aluminium products"),
        ("Vedanta Aluminium", 10.0, "aluminium products"),
        ("National Aluminium Company (NALCO)", 12.0, "aluminium products"),
        ("Bharat Aluminium Company (BALCO)", 14.0, "aluminium products"),
        ("Jindal Aluminium", 16.0, "aluminium products"),
    ],
}


class PeerSearchError(RuntimeError):
    """Raised when grounded peer data cannot be safely retrieved or validated."""


@dataclass(frozen=True)
class PeerCompany:
    company: str
    intensity_tco2e_per_tonne: float
    reporting_year: int
    product: str
    source_url: str


def search_top_indian_peers(
    api_key: str, sector: str
) -> tuple[list[PeerCompany], list[dict[str, str]]]:
    """Search for up to five lowest-intensity peers using public, cited sources.

    Only public-search criteria and the selected sector are sent to Gemini.
    Facility inputs and calculated emissions are intentionally not accepted.
    """
    if not api_key.strip():
        raise ValueError("A Gemini API key is required.")
    if sector not in SUPPORTED_SECTORS:
        raise ValueError(f"Unsupported sector: {sector}")

    prompt = f"""Use Google Search to find up to five Indian {sector} producers with the
lowest publicly reported greenhouse-gas emissions intensity. Use the latest
available published annual data, preferably FY2024-25 or FY2025-26.

Only include a company when an official company sustainability/annual report,
BRSR filing, or regulator-hosted filing provides comparable product intensity
for Scope 1 plus Scope 2 emissions. The denominator must be tonnes of
{sector.lower()} product. Do not mix absolute emissions, other scopes,
different product denominators, estimates, or unrelated companies. Convert
units to tCO2e per tonne only when the source gives enough information to do so.
Return fewer than five rather than guessing. Each row must include a direct
public source URL for the reported figure.

Return only a valid JSON object in this exact shape:
{{
  "peers": [
    {{
      "company": "Company name",
      "intensity_tco2e_per_tonne": 0.123,
      "reporting_year": 2025,
      "product": "crude steel",
      "scope": "Scope 1 + Scope 2",
      "source_url": "https://..."
    }}
  ]
}}
Do not include markdown or explanatory text. Sort rows from lowest intensity to
highest. Never invent missing values or sources."""

    try:
        response = requests.post(
            GEMINI_INTERACTIONS_URL,
            headers={
                "x-goog-api-key": api_key.strip(),
                "Content-Type": "application/json",
            },
            json={
                "model": GEMINI_MODEL,
                "input": prompt,
                "tools": [{"type": "google_search"}],
            },
            timeout=90,
        )
    except requests.RequestException as exc:
        raise PeerSearchError(
            "Could not reach Gemini. Check your internet connection and try again."
        ) from exc

    if not response.ok:
        detail = response.text.strip()[:500]
        raise PeerSearchError(
            f"Gemini returned HTTP {response.status_code}. {detail or 'No error details provided.'}"
        )

    try:
        response_data = response.json()
    except ValueError as exc:
        raise PeerSearchError("Gemini returned a response that was not valid JSON.") from exc

    result_text, citations = _extract_grounded_text(response_data)
    if not citations:
        raise PeerSearchError(
            "Gemini returned no Google Search citations, so the peer results were not shown."
        )

    json_text = result_text
    if json_text.startswith("```"):
        lines = json_text.splitlines()
        if len(lines) >= 3 and lines[-1].strip() == "```":
            json_text = "\n".join(lines[1:-1]).strip()

    try:
        result_data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise PeerSearchError(
            "Gemini's response did not match the required peer-data format. Try again."
        ) from exc

    peers = _validate_peers(
        result_data,
        sector,
        {citation["url"] for citation in citations},
    )
    if not peers:
        raise PeerSearchError(
            "No comparable, cited company intensity figures were returned. "
            "The search will not substitute estimates or mismatched metrics."
        )
    return peers, citations


def fallback_peer_rows(sector: str) -> list[dict[str, Any]]:
    """Return major producer names with hardcoded, non-reported demo estimates."""
    if sector not in FALLBACK_PEERS:
        raise ValueError(f"Unsupported sector: {sector}")
    return [
        {
            "company": company,
            "intensity_tco2e_per_tonne": intensity,
            "reporting_year": None,
            "product": f"{product} · demo estimate, not company-reported",
            "source_url": "",
            "type": "Demo estimate",
        }
        for company, intensity, product in FALLBACK_PEERS[sector]
    ]


def _extract_grounded_text(response_data: dict[str, Any]) -> tuple[str, list[dict[str, str]]]:
    if not isinstance(response_data, dict):
        raise PeerSearchError("Gemini returned an unexpected response shape.")

    text_parts: list[str] = []
    citations: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    steps = response_data.get("steps", [])
    if not isinstance(steps, list):
        raise PeerSearchError("Gemini returned an unexpected response shape.")

    for step in steps:
        if not isinstance(step, dict) or step.get("type") != "model_output":
            continue
        blocks = step.get("content", [])
        if not isinstance(blocks, list):
            continue
        for block in blocks:
            if not isinstance(block, dict) or block.get("type") != "text":
                continue
            text = block.get("text")
            if isinstance(text, str):
                text_parts.append(text)
            annotations = block.get("annotations", [])
            if not isinstance(annotations, list):
                continue
            for annotation in annotations:
                if not isinstance(annotation, dict) or annotation.get("type") != "url_citation":
                    continue
                url = annotation.get("url")
                if not _is_http_url(url) or url in seen_urls:
                    continue
                seen_urls.add(url)
                citations.append(
                    {
                        "title": str(annotation.get("title") or urlparse(url).netloc),
                        "url": url,
                    }
                )

    if not text_parts:
        raise PeerSearchError("Gemini returned no peer-search result.")
    return "\n".join(text_parts).strip(), citations


def _validate_peers(
    result_data: Any,
    sector: str,
    cited_urls: set[str],
) -> list[PeerCompany]:
    if not isinstance(result_data, dict) or not isinstance(result_data.get("peers"), list):
        raise PeerSearchError("Gemini's response is missing the peer list.")

    peers: list[PeerCompany] = []
    seen_companies: set[str] = set()
    current_year = date.today().year
    product_keyword = "steel" if sector == "Steel" else ("aluminium", "aluminum")

    for item in result_data["peers"]:
        if not isinstance(item, dict):
            continue
        company = item.get("company")
        product = item.get("product")
        scope = item.get("scope")
        source_url = item.get("source_url")
        value = item.get("intensity_tco2e_per_tonne")
        reporting_year = item.get("reporting_year")

        if not all(isinstance(field, str) and field.strip() for field in (company, product, scope)):
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        try:
            intensity = float(value)
        except (OverflowError, ValueError):
            continue
        if not math.isfinite(intensity) or intensity <= 0:
            continue
        if isinstance(reporting_year, bool) or not isinstance(reporting_year, int):
            continue
        if not 2015 <= reporting_year <= current_year:
            continue
        if not _is_http_url(source_url) or source_url not in cited_urls:
            continue
        if not all(f"scope {number}" in scope.casefold() for number in (1, 2)):
            continue

        normalized_product = product.casefold()
        if isinstance(product_keyword, tuple):
            product_matches_sector = any(word in normalized_product for word in product_keyword)
        else:
            product_matches_sector = product_keyword in normalized_product
        if not product_matches_sector:
            continue

        company_key = company.strip().casefold()
        if company_key in seen_companies:
            continue
        seen_companies.add(company_key)
        peers.append(
            PeerCompany(
                company=company.strip(),
                intensity_tco2e_per_tonne=intensity,
                reporting_year=reporting_year,
                product=product.strip(),
                source_url=source_url,
            )
        )

    peers.sort(key=lambda peer: peer.intensity_tco2e_per_tonne)
    return peers[:5]


def _is_http_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
