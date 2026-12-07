"""
data.py - Regulatory benchmarks, emission factors, and constants loaded via JSON.
"""
import json
import os

# Path for the local regulatory definitions file
DEFINITIONS_FILE = os.path.join(os.path.dirname(__file__), "cbam_current.json")

# Fallback dictionary to ensure the app never crashes if the JSON is missing
DEFAULT_DATA = {
    "GRID_EMISSION_FACTOR": 0.727,
    "FUEL_EMISSION_FACTORS": {
        "Diesel (L)": 2.68,
        "Furnace Oil (L)": 3.11,
        "Coal (kg)": 2.40,
        "Natural Gas (scm)": 2.02,
        "LPG (kg)": 2.98
    },
    "CBAM_BENCHMARKS": {
        "Steel": {
            "BF-BOF": 1.370,
            "DRI-EAF": 0.481,
            "Scrap-EAF": 0.072
        },
        "Aluminium": {
            "Primary": 1.464,
            "Secondary": 0.139
        }
    },
    "BRSR_AVERAGES": {
        "Steel": 2.35,  
        "Aluminium": 18.50  
    },
    "MARKUP_SCHEDULE": {
        "2026": 0.10,
        "2027": 0.20,
        "2028": 0.30
    },
    "CBAM_CERT_PRICE_EUR": 75.28,
    "EUR_TO_INR": 90.0
}

def load_definitions():
    """Loads the regulatory data locally without outbound network calls."""
    if os.path.exists(DEFINITIONS_FILE):
        try:
            with open(DEFINITIONS_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return DEFAULT_DATA
    return DEFAULT_DATA

_data = load_definitions()

# Export variables for emissions.py to consume natively
GRID_EMISSION_FACTOR = _data.get("GRID_EMISSION_FACTOR", 0.727)
FUEL_EMISSION_FACTORS = _data.get("FUEL_EMISSION_FACTORS", {})
CBAM_BENCHMARKS = _data.get("CBAM_BENCHMARKS", {})
BRSR_AVERAGES = _data.get("BRSR_AVERAGES", {})

# JSON keys are always strings; convert markup years back to integers for the engine
MARKUP_SCHEDULE = {int(k): v for k, v in _data.get("MARKUP_SCHEDULE", {}).items()}

CBAM_CERT_PRICE_EUR = _data.get("CBAM_CERT_PRICE_EUR", 75.28)
EUR_TO_INR = _data.get("EUR_TO_INR", 90.0)