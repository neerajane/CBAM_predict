"""
report.py - Simple PDF generation using fpdf2.
"""
from fpdf import FPDF

def generate_pdf_report(em_res: dict, bench_res: dict, fin_res: dict, tonnes: float) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", "B", 16)
    pdf.cell(0, 10, "CBAM MSME Estimator - Compliance Report", ln=True, align="C")
    
    pdf.set_font("helvetica", "", 12)
    pdf.ln(10)
    pdf.cell(0, 10, f"Production Volume: {tonnes} tonnes", ln=True)
    pdf.cell(0, 10, f"Firm Carbon Intensity: {em_res['carbon_intensity']:.3f} tCO2e / tonne", ln=True)
    pdf.cell(0, 10, f"EU Route Benchmark: {bench_res['route_benchmark']:.3f} tCO2e / tonne", ln=True)
    pdf.cell(0, 10, f"EU Default Threshold: {bench_res['default_with_markup']:.3f} tCO2e / tonne", ln=True)
    
    pdf.ln(10)
    pdf.set_font("helvetica", "B", 14)
    pdf.cell(0, 10, "Financial & Audit Decision", ln=True)
    pdf.set_font("helvetica", "", 12)
    pdf.cell(0, 10, f"Tax Liability (Verified): EUR {fin_res['tax_if_verified_eur']:,.2f}", ln=True)
    pdf.cell(0, 10, f"Tax Liability (Unverified Default): EUR {fin_res['tax_if_default_eur']:,.2f}", ln=True)
    pdf.cell(0, 10, f"Estimated Audit Cost: INR {fin_res['audit_cost_inr']:,.2f}", ln=True)
    
    rec = "PROCEED WITH AUDIT" if fin_res['recommend_audit'] else "DO NOT AUDIT (FOCUS ON REDUCTION)"
    pdf.set_font("helvetica", "B", 12)
    pdf.cell(0, 10, f"Recommendation: {rec}", ln=True)
    
    # Generate the PDF and securely cast to bytes for Streamlit
    pdf_output = pdf.output()
    
    # fpdf2 returns a bytearray by default when no filename is given
    if isinstance(pdf_output, str):
        return pdf_output.encode("latin-1") # Fallback for legacy fpdf
    return bytes(pdf_output)