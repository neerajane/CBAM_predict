"""
chatbot.py - Local Ollama REST integration with operational plant grounding.
"""
import json
import requests

def check_ollama_status(base_url: str = "http://localhost:11434") -> tuple:
    """Checks whether the local Ollama instance is active and returns installed models."""
    try:
        res = requests.get(f"{base_url}/api/tags", timeout=2.0)
        if res.status_code == 200:
            models = [m.get("name") for m in res.json().get("models", [])]
            return True, models
        return False, []
    except Exception:
        return False, []

def build_system_prompt(em: dict, bench: dict, fin: dict, plant_profile: dict = None) -> str:
    """
    Constructs an incisive advisory prompt combining the deterministic calculation
    results with the client's operational plant configuration (ephemeral context).
    """
    profile_lines = []
    if plant_profile:
        if plant_profile.get("lighting") and plant_profile["lighting"] != "Not Specified":
            profile_lines.append(f"- Factory Lighting: {plant_profile['lighting']}")
        if plant_profile.get("shifts") and plant_profile["shifts"] != "Not Specified":
            profile_lines.append(f"- Operating Schedule: {plant_profile['shifts']}")
        if plant_profile.get("equipment"):
            profile_lines.append(f"- Heating / Furnace / Key Machinery: {plant_profile['equipment']}")
        if plant_profile.get("solar") and plant_profile["solar"] != "None":
            profile_lines.append(f"- On-Site Renewables: {plant_profile['solar']}")

    profile_context = "\n".join(profile_lines) if profile_lines else "No specific operational equipment details specified."
    audit_decision = "PROCEED WITH VERIFICATION AUDIT" if fin["recommend_audit"] else "FOCUS ON DECARBONIZATION / EMISSION REDUCTION FIRST"

    return f"""You are an industrial decarbonization and EU-CBAM compliance advisor for Indian MSMEs.
You run entirely locally on the user's computer. All data is private and sovereign.

You MUST ground your advice strictly in the verified calculation results and plant context below:

COMPUTED EMISSION EXPOSURE:
- Firm Carbon Intensity: {em['carbon_intensity']:.3f} tCO2e/tonne
- Scope 1 (Direct Fuel Combustion): {em['scope1_tco2']:.2f} tCO2
- Scope 2 (Grid Electricity): {em['scope2_tco2']:.2f} tCO2
- Total Emissions: {em['total_tco2']:.2f} tCO2
- Route Benchmark: {bench['route_benchmark']:.3f} tCO2e/tonne
- EU Default Penalty Threshold (with markup): {bench['default_with_markup']:.3f} tCO2e/tonne
- Financial Matrix: Gross Savings = INR {fin['gross_savings_inr']:,.0f} | Estimated Audit Cost = INR {fin['audit_cost_inr']:,.0f}
- Net Audit Benefit: INR {fin['net_benefit_inr']:,.0f}
- Core Recommendation: {audit_decision}

REPORTED PLANT PROFILE:
{profile_context}

ADVISORY INSTRUCTIONS:
1. Provide practical, low-to-medium CapEx decarbonization recommendations tailored to the plant's operational profile and whether Scope 1 or Scope 2 dominates.
2. If legacy factory lighting (e.g., Metal Halide, HPS, Fluorescent) is noted, highlight the specific Scope 2 kWh savings and rapid payback from industrial LED high-bays.
3. If Scope 1 is high, suggest targeted thermal efficiency, combustion tuning, or waste-heat recovery suited to their equipment.
4. Keep tone direct, professional, and clear for a plant engineer or factory owner. Do not hallucinate external benchmarks or alter computed numbers."""

def generate_chat(messages: list, prompt: str, model: str):
    """Dispatches chat history and system context to local Ollama REST endpoint, yielding a stream of tokens."""
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": prompt}] + messages,
        "stream": True,
        "options": {
            "temperature": 0.2,
            "num_ctx": 2048
        }
    }
    try:
        res = requests.post("http://localhost:11434/api/chat", json=payload, stream=True, timeout=180.0)
        
        if res.status_code != 200:
            yield f"Ollama HTTP {res.status_code}: {res.text}"
            return
            
        for line in res.iter_lines():
            if line:
                chunk = json.loads(line)
                content = chunk.get("message", {}).get("content")
                # Only yield actual string content so Streamlit doesn't throw an error on empty chunks
                if content:
                    yield content
                    
    except requests.exceptions.ConnectionError:
        yield "Connection Error: Ollama is unreachable at http://localhost:11434. Ensure `ollama serve` is running."
    except Exception as e:
        yield f"Local Inference Error: {str(e)}"