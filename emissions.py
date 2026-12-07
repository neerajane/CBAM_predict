"""
emissions.py - Deterministic calculation engine.
"""
from data import (
    GRID_EMISSION_FACTOR, FUEL_EMISSION_FACTORS, 
    CBAM_BENCHMARKS, BRSR_AVERAGES, MARKUP_SCHEDULE, 
    CBAM_CERT_PRICE_EUR, EUR_TO_INR
)

def compute_emissions(electricity_kwh: float, fuel_type: str, fuel_qty: float, production_tonnes: float) -> dict:
    scope2_kg = electricity_kwh * GRID_EMISSION_FACTOR
    scope1_kg = fuel_qty * FUEL_EMISSION_FACTORS.get(fuel_type, 0.0)
    
    total_tco2 = (scope1_kg + scope2_kg) / 1000.0
    intensity = total_tco2 / production_tonnes if production_tonnes > 0 else 0.0
    
    return {
        "scope1_tco2": scope1_kg / 1000.0,
        "scope2_tco2": scope2_kg / 1000.0,
        "total_tco2": total_tco2,
        "carbon_intensity": intensity
    }

def benchmark_against_cbam(sector: str, route: str, firm_intensity: float, year: int) -> dict:
    route_benchmark = CBAM_BENCHMARKS.get(sector, {}).get(route, 1.0)
    markup = MARKUP_SCHEDULE.get(year, 0.10)
    
    # Worst-case benchmark for default value proxy
    worst_case = max(CBAM_BENCHMARKS.get(sector, {}).values())
    default_with_markup = worst_case * (1 + markup)
    
    brsr_avg = BRSR_AVERAGES.get(sector, 1.0)
    
    return {
        "route_benchmark": route_benchmark,
        "default_with_markup": default_with_markup,
        "brsr_avg": brsr_avg,
        "benchmark_gap_pct": ((firm_intensity - route_benchmark) / route_benchmark) * 100 if route_benchmark else 0,
        "default_gap_pct": ((firm_intensity - default_with_markup) / default_with_markup) * 100 if default_with_markup else 0
    }

def financial_decision_matrix(firm_intensity: float, default_intensity: float, tonnes: float, audit_cost_inr: float) -> dict:
    # Tax calculated on total volume for simplicity of MSME estimation
    tax_verified_eur = firm_intensity * tonnes * CBAM_CERT_PRICE_EUR
    tax_default_eur = default_intensity * tonnes * CBAM_CERT_PRICE_EUR
    
    tax_verified_inr = tax_verified_eur * EUR_TO_INR
    tax_default_inr = tax_default_eur * EUR_TO_INR
    
    gross_savings_inr = tax_default_inr - tax_verified_inr
    net_benefit_inr = gross_savings_inr - audit_cost_inr
    
    return {
        "tax_if_verified_eur": tax_verified_eur,
        "tax_if_default_eur": tax_default_eur,
        "tax_if_verified_inr": tax_verified_inr,
        "tax_if_default_inr": tax_default_inr,
        "gross_savings_inr": gross_savings_inr,
        "audit_cost_inr": audit_cost_inr,
        "net_benefit_inr": net_benefit_inr,
        "recommend_audit": net_benefit_inr > 0
    }