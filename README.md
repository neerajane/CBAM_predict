<<<<<<< HEAD
# Predictive CBAM Estimator for MSMEs — Phase-II MVP

A Streamlit tool that converts an MSME's electricity/fuel bills into an
estimated Scope 1 + Scope 2 carbon footprint, benchmarks it against
EU-CBAM and BRSR reference values, and runs a financial decision matrix
to recommend whether a formal third-party audit is worth the cost.

## 1. How to run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

Streamlit will open the app at `http://localhost:8501`. The core calculator
and local advisor need no API key. The optional public-company peer search
uses a Gemini API key only when you request a search.

## 1b. Enabling the local AI Advisor (optional)

The advisor uses Ollama on your computer; it is separate from the
public-company peer search below. Install Ollama, start `ollama serve`,
and download a model such as `llama3.2:3b`. The advisor then runs locally
and does not require a cloud API key.

## 1c. Comparing against Indian companies (optional)

After calculating your emissions, configure the Gemini key in the
server-side Streamlit secrets or `GEMINI_API_KEY` environment variable, then
click **Refetch latest BRSR data for comparison**. For local development,
paste your key between the quotes in `.streamlit/secrets.toml`; never commit
that file. The peer chart is populated with demo comparison values immediately
and upgrades to search results when available. Gemini's Google Search grounding looks for public company/BRSR
reports and returns up to five comparable Scope 1 + Scope 2 product-intensity
figures, their reporting years, and source links. Results are ranked from
lower to higher emissions intensity. The left sidebar's **Sync peer data**
button initiates this lookup.

This is an on-demand, AI-assisted public-data lookup—not a scheduled
quarterly regulatory scraper. The request includes the selected sector and
generic search criteria, not your production, fuel, electricity, or
calculated emissions. The API key is read from server-side configuration.
Verify each linked report; the app only
shows figures with the requested scope, product basis, and source fields,
and may return fewer than five when comparable disclosures are unavailable.
When live search is unavailable, the chart remains populated with major
producer names and clearly identified demo estimates. The values are not
company-reported or BRSR data, do not rank actual company performance, and
must not be presented as reported competitor figures. The Steel fallback names
are Tata Steel, JSW Steel, AM/NS India, SAIL, and Jindal Steel. The Aluminium
fallback names are Hindalco, Vedanta Aluminium, NALCO, BALCO, and Jindal
Aluminium. The sidebar sync button confirms the action completed while keeping
the chart populated with live results or demo values. Gemini Search grounding
is web search, not a direct report scraper; check each linked source manually.

## 2. Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        app.py (UI layer)                     │
│  Streamlit widgets: sidebar (sector/route/period) +          │
│  data entry (electricity, fuel, production) + charts + PDF   │
│  + chat panel (AI advisor)                                    │
└───────────────┬───────────────────────┬─────────────┬─────────┘
                 │ calls                 │ calls       │ calls
                 ▼                       ▼             ▼
        ┌────────────────┐      ┌──────────────┐  ┌─────────────┐
        │  emissions.py   │      │  report.py   │  │ chatbot.py   │
        │  (calc engine)  │      │(PDF generator)│          │ (Ollama)    │
        │  pure functions │      └──────────────┘  └─────────────┘
        └────────┬────────┘
                  │ reads constants
                  ▼
           ┌─────────────┐
           │   data.py    │
           │  (constants) │
           └─────────────┘
```

The optional `peer_scraper.py` module separately uses Gemini's Google Search
grounding to find public company reports. It receives the selected sector
and generic search criteria, not the facility's calculated emissions or
operating inputs.

Note `chatbot.py` sits alongside `report.py` as another *consumer* of the
calculation engine's output — it never computes emissions itself, it only
uses a local Ollama model to explain numbers that `emissions.py` already
produced. The optional peer lookup is separate and searches only for
public company data; it does not send the user's calculated figures.

**Why this split (this is the part to walk your faculty through):**

- **`data.py`** — every emission factor, CBAM benchmark, and BRSR average
  lives in one file, each tagged `[VERIFIED]` or `[PLACEHOLDER]` in a
  comment. This is the single point of truth: when the EU updates
  benchmark numbers or you get real BRSR data, you edit one file, not
  logic scattered across the app.
- **`emissions.py`** — the actual "calculation engine" from the SRS. Every
  function is **pure and stateless**: same input → same output, nothing
  written anywhere. This directly implements the report's "Data
  Sovereignty" non-functional requirement — business data exists only for
  the duration of one function call, never persisted.
- **`report.py`** — turns a completed calculation into the downloadable
  PDF compliance summary (the "On-Demand Compliance Reporting" functional
  requirement).
- **`app.py`** — Streamlit only handles presentation: reading widget
  values, calling the engine, drawing the gauge/bar charts, showing the
  download button. It holds no business logic itself, so the engine could
  be reused behind a REST API or CLI later without rewriting anything.

This mirrors the layered design from your Phase-I SRS (Chapter 3):
functional requirements → `emissions.py`; non-functional/data-sovereignty
requirements → the stateless design itself; UI requirements → `app.py`.

## 3. What's real vs. placeholder (be upfront about this in the viva)

| Constant | Status | Source |
|---|---|---|
| Steel CBAM benchmarks (BF-BOF, DRI-EAF, scrap-EAF) | ✅ Verified | IR (EU) 2025/2621 |
| Aluminium CBAM benchmarks (primary, secondary) | ✅ Verified | IR (EU) 2025/2621 |
| Default value markup schedule (10%/20%/30%) | ✅ Verified | Regulation (EU) 2023/956 Art. 7(7) |
| CBAM certificate price (~€75.28/tCO2) | ✅ Verified | Q2 2026 published CBAM price |
| India grid emission factor (0.727 kg/kWh) | ✅ Verified (approx.) | CEA CO2 Baseline Database |
| Fuel emission factors | ✅ Verified | IPCC 2006 Guidelines |
| BRSR sector-average intensity | ⚠️ Placeholder | No open aggregated dataset exists yet — illustrative value |
| Third-party audit cost estimate | ⚠️ Placeholder | Literature-review range, not a fixed price list; adjustable in UI |
| India-specific CBAM default (vs worst-case route) | ⚠️ Approximated | Full per-country annex not reproduced; using worst-case route as a conservative stand-in |

Flagging this openly is your strongest answer if a faculty member asks
"where did this number come from" — you show you know the difference
between regulation-grade data and a reasonable placeholder, which is
exactly the kind of judgment a real RegTech build requires.

## 4. Suggested demo flow

1. Pick **Steel → Scrap-EAF** with modest electricity/fuel numbers → show
   the gauge sitting comfortably below the default threshold, and the
   financial matrix recommending an audit (big saving, low audit cost).
2. Switch route to **BF-BOF** with the same inputs → the intensity jumps,
   showing the gauge/bar move, and the financial recommendation may flip.
   This shows the tool is dynamic, not hardcoded.
3. Open the "raw calculation output" expander to show the actual numbers
   feeding every chart — good for proving there's no black box.
4. Download the PDF to show the "On-Demand Compliance Reporting" feature
   working end-to-end.

## 5. Immediate next steps for Phase-II (from your report's roadmap)

- Replace the BRSR placeholder with a real aggregated average once you
  pull sample filings.
- Add the India-specific CBAM default values once you have the actual
  IR 2025/2621 country annex (currently approximated conservatively).
- Wire in a live EU-ETS/CBAM price feed instead of the manually-updated
  constant.
- User-acceptance testing with real MSME utility bill data.
=======
# CBAM_predict
>>>>>>> 7dc6f89885c88280a7dc063c409f7ca673e5cf51
