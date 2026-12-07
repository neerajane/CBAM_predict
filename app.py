import logging
import os

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from streamlit.errors import StreamlitSecretNotFoundError

from data import FUEL_EMISSION_FACTORS, CBAM_BENCHMARKS
from emissions import compute_emissions, benchmark_against_cbam, financial_decision_matrix
from report import generate_pdf_report
from chatbot import check_ollama_status, generate_chat, build_system_prompt
from peer_scraper import PeerSearchError, fallback_peer_rows, search_top_indian_peers

st.set_page_config(page_title="CBAM Estimator", layout="wide", initial_sidebar_state="expanded")

logger = logging.getLogger(__name__)


def configured_gemini_api_key() -> str:
    """Read the search key from server-side environment or Streamlit secrets."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        return api_key
    try:
        secret = st.secrets.get("GEMINI_API_KEY", "")
    except StreamlitSecretNotFoundError:
        return ""
    return secret.strip() if isinstance(secret, str) else ""


# --- HEADER & OLLAMA STATUS ---
st.title("🌍 Predictive CBAM Estimator for MSMEs")
st.markdown("Calculate carbon intensity, benchmark against EU standards, and determine if an audit is financially viable.")

ollama_up, models = check_ollama_status()
if not ollama_up:
    st.caption("The local AI advisor is optional; emissions calculations and peer comparisons are ready.")

# --- STEP 1: INPUTS WIZARD ---
with st.container(border=True):
    st.subheader("📝 Step 1: Enterprise Data")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        sector = st.selectbox(
            "Sector",
            list(CBAM_BENCHMARKS.keys()),
            key="selected_sector",
        )
        route = st.selectbox("Production Route", list(CBAM_BENCHMARKS[sector].keys()))
    with c2:
        year = st.selectbox("Reporting Year", [2026, 2027, 2028])
        audit_cost = st.number_input("Audit Cost (₹)", value=250000)
    with c3:
        production = st.number_input("Production (Tonnes)", value=1000.0)
        electricity = st.number_input("Grid Electricity (kWh)", value=150000.0)
    with c4:
        fuel_type = st.selectbox("Primary Fuel", list(FUEL_EMISSION_FACTORS.keys()))
        fuel_qty = st.number_input("Fuel Quantity", value=5000.0)

    # Optional Operational Profile for Local Decarbonization Memory
    with st.expander("🏭 Factory Operational Profile (Optional — Tailors Local AI Advice)"):
        p1, p2 = st.columns(2)
        with p1:
            lighting = st.selectbox(
                "Factory Lighting",
                ["Not Specified", "Legacy Metal Halide / HPS", "Fluorescent (T5 / T8)", "LED High-Bay", "Mixed / Partial Retrofit"]
            )
            shifts = st.selectbox(
                "Operating Schedule",
                ["Not Specified", "Single Shift (8h Day)", "Double Shift (16h)", "Continuous Operation (24/7)"]
            )
        with p2:
            equipment = st.text_input(
                "Heating / Furnace / Key Machinery",
                placeholder="e.g., 5-tonne Induction Furnace (2014)"
            )
            solar = st.selectbox(
                "On-Site Rooftop Solar",
                ["None", "Evaluating / Planned", "Active Rooftop Solar (< 25% of load)", "Active Rooftop Solar (> 25% of load)"]
            )

        plant_profile = {
            "lighting": lighting,
            "shifts": shifts,
            "equipment": equipment.strip(),
            "solar": solar
        }

# --- CALCULATION TRIGGER ---
if st.button("Calculate My Exposure", type="primary", width="stretch"):
    em_res = compute_emissions(electricity, fuel_type, fuel_qty, production)
    bench_res = benchmark_against_cbam(sector, route, em_res["carbon_intensity"], year)
    fin_res = financial_decision_matrix(em_res["carbon_intensity"], bench_res["default_with_markup"], production, audit_cost)
    
    st.session_state.update({
        "em": em_res,
        "bench": bench_res,
        "fin": fin_res,
        "prod": production,
        "sector": sector,
        "route": route,
        "plant_profile": plant_profile
    })
    if (
        "peer_comparison" not in st.session_state
        or st.session_state.peer_comparison["sector"] != sector
    ):
        st.session_state["peer_comparison"] = {
            "sector": sector,
            "rows": fallback_peer_rows(sector),
            "citations": [],
            "data_source": "fallback",
        }

# --- STEP 2: VISUALIZATIONS & RESULTS ---
if "em" in st.session_state:
    em, bench, fin = st.session_state.em, st.session_state.bench, st.session_state.fin
    st.divider()
    
    st.subheader("📊 Step 2: Benchmarking & Financials")
    colA, colB, colC = st.columns(3)
    
    colA.metric("Your Intensity", f"{em['carbon_intensity']:.3f} tCO2/t")
    colB.metric("Gross Tax Savings (if verified)", f"₹ {fin['gross_savings_inr']:,.0f}")
    if fin["recommend_audit"]:
        colC.metric("Audit Recommendation", "PROCEED", f"Net Benefit: ₹{fin['net_benefit_inr']:,.0f}")
    else:
        colC.metric("Audit Recommendation", "DO NOT AUDIT", f"Net Loss: ₹{fin['net_benefit_inr']:,.0f}", delta_color="inverse")

    v1, v2 = st.columns(2)
    with v1:
        fig_gauge = go.Figure(go.Indicator(
            mode="gauge+number+delta",
            value=em['carbon_intensity'],
            delta={'reference': bench['route_benchmark'], 'increasing': {'color': "red"}, 'decreasing': {'color': "green"}},
            title={'text': "Carbon Intensity vs EU Benchmark"},
            gauge={
                'axis': {'range': [0, bench['default_with_markup'] * 1.5]},
                'bar': {'color': "darkblue"},
                'steps': [
                    {'range': [0, bench['route_benchmark']], 'color': "lightgreen"},
                    {'range': [bench['route_benchmark'], bench['default_with_markup']], 'color': "lightyellow"},
                    {'range': [bench['default_with_markup'], bench['default_with_markup'] * 1.5], 'color': "lightcoral"}
                ],
                'threshold': {
                    'line': {'color': "black", 'width': 4},
                    'thickness': 0.75,
                    'value': bench['default_with_markup']
                }
            }
        ))
        st.plotly_chart(fig_gauge, width="stretch")
        
    with v2:
        st.subheader("Emissions intensity vs company peers")
        if "peer_comparison" in st.session_state:
            comparison = st.session_state.peer_comparison
            chart_rows = list(comparison["rows"])
            chart_rows.append(
                {
                    "company": "Your facility",
                    "intensity_tco2e_per_tonne": em["carbon_intensity"],
                    "reporting_year": None,
                    "product": st.session_state.route,
                    "type": "Your facility",
                }
            )
            peer_chart = px.bar(
                chart_rows,
                x="intensity_tco2e_per_tonne",
                y="company",
                color="type",
                orientation="h",
                hover_data=["reporting_year", "product"],
                color_discrete_map={
                    "Your facility": "#ef553b",
                    "Company disclosure": "#00cc96",
                    "Demo estimate": "#636efa",
                },
                labels={
                    "intensity_tco2e_per_tonne": "Emissions intensity (tCO₂e/tonne)",
                    "company": "",
                    "type": "Data source",
                    "reporting_year": "Reporting year",
                    "product": "Product basis",
                },
                title=(
                    f"{st.session_state.sector}: your facility and "
                    f"{len(comparison['rows'])} peer comparisons"
                ),
            )
            peer_chart.update_layout(yaxis={"categoryorder": "total ascending"})
            peer_chart.update_traces(
                texttemplate="%{x:.3f}",
                textposition="outside",
                cliponaxis=False,
            )
            st.plotly_chart(
                peer_chart,
                alt="Your emissions intensity compared with five company disclosures or illustrative scenarios; lower is better",
            )
            if comparison["data_source"] == "fallback":
                st.caption(
                    "Demo estimates for major producers · illustrative only, not company disclosures."
                )
            else:
                st.caption(
                    f"Showing {len(comparison['rows'])} comparable company disclosures; "
                    "verify the linked source reports."
                )
        else:
            st.info("Fetch peer data to show the emissions-intensity comparison.")

    if "peer_comparison" in st.session_state:
        comparison = st.session_state.peer_comparison
        if comparison["data_source"] == "live":
            with st.expander("Company report sources"):
                st.dataframe(
                    [
                        {
                            "Company": row["company"],
                            "Intensity (tCO₂e/tonne)": row["intensity_tco2e_per_tonne"],
                            "Reporting year": row["reporting_year"],
                            "Product basis": row["product"],
                            "Report": row["source_url"],
                        }
                        for row in comparison["rows"]
                    ],
                    column_config={
                        "Intensity (tCO₂e/tonne)": st.column_config.NumberColumn(
                            "Intensity (tCO₂e/tonne)", format="%.3f"
                        ),
                        "Report": st.column_config.LinkColumn(
                            "Report", display_text="Open source"
                        ),
                    },
                    hide_index=True,
                    alt="Company emissions intensity disclosures and report links",
                )
                for citation in comparison["citations"]:
                    st.link_button(citation["title"], citation["url"])

    st.subheader("Audit cost comparison")
    bar_data = {
        "Scenario": ["Pay Default Penalty", "Conduct Audit & Verify"],
        "Cost (INR)": [fin["tax_if_default_inr"], fin["tax_if_verified_inr"] + fin["audit_cost_inr"]],
    }
    fig_bar = px.bar(
        bar_data,
        x="Scenario",
        y="Cost (INR)",
        title="Total Cost Comparison",
        color="Scenario",
        color_discrete_sequence=["#ef553b", "#00cc96"],
    )
    st.plotly_chart(fig_bar, width="stretch")

    pdf_bytes = generate_pdf_report(em, bench, fin, st.session_state.prod)
    st.download_button("📄 Download Compliance Report", data=pdf_bytes, file_name="CBAM_Report.pdf", mime="application/pdf")

# --- SIDEBAR: PEER DATA SYNC ---
with st.sidebar:
    st.header("Peer data")
    if st.session_state.pop("peer_sync_complete", False):
        st.success("Peer data sync complete.")

    if st.button("Sync peer data", type="primary", width="stretch"):
        selected_sector = st.session_state.get(
            "selected_sector",
            st.session_state.get("sector", next(iter(CBAM_BENCHMARKS))),
        )
        try:
            api_key = configured_gemini_api_key()
            if not api_key:
                raise PeerSearchError("Server-side Gemini API key is not configured.")
            peers, citations = search_top_indian_peers(api_key, selected_sector)
            rows = [
                {
                    "company": peer.company,
                    "intensity_tco2e_per_tonne": peer.intensity_tco2e_per_tonne,
                    "reporting_year": peer.reporting_year,
                    "product": peer.product,
                    "source_url": peer.source_url,
                    "type": "Company disclosure",
                }
                for peer in peers
            ]
            st.session_state["peer_comparison"] = {
                "sector": selected_sector,
                "rows": rows,
                "citations": citations,
                "data_source": "live",
            }
        except PeerSearchError as exc:
            logger.warning("Peer data sync used demo estimates: %s", exc)
            st.session_state["peer_comparison"] = {
                "sector": selected_sector,
                "rows": fallback_peer_rows(selected_sector),
                "citations": [],
                "data_source": "fallback",
            }
        except Exception:
            logger.exception("Peer data sync used demo estimates after an unexpected error.")
            st.session_state["peer_comparison"] = {
                "sector": selected_sector,
                "rows": fallback_peer_rows(selected_sector),
                "citations": [],
                "data_source": "fallback",
            }
        st.session_state["peer_sync_complete"] = True
        st.rerun()

# --- STEP 3: LOCAL AI ADVISORY ---
if "em" in st.session_state and ollama_up:
    st.divider()
    st.subheader("🤖 Step 3: Local AI Advisory")
    
    default_model = "llama3.2:3b"
    model_choice = st.selectbox(
        "Active Local Model",
        models if models else [default_model],
        index=models.index(default_model) if default_model in models else 0
    )

    if "chat" not in st.session_state:
        st.session_state.chat = []
        
    for msg in st.session_state.chat:
        st.chat_message(msg["role"]).markdown(msg["content"])
        
    if query := st.chat_input("Ask how to lower your Scope 1 or Scope 2 emissions..."):
        st.chat_message("user").markdown(query)
        st.session_state.chat.append({"role": "user", "content": query})
        
        prompt = build_system_prompt(
            st.session_state.em,
            st.session_state.bench,
            st.session_state.fin,
            plant_profile=st.session_state.get("plant_profile")
        )
        
        with st.chat_message("assistant"):
            reply = st.write_stream(generate_chat(st.session_state.chat, prompt, model_choice))
            st.session_state.chat.append({"role": "assistant", "content": reply})