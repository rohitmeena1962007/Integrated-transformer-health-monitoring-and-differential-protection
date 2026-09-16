"""
Dissolved Gas Analysis (DGA) Fault Classification using IEC 60599 Duval Triangle 1.
Uses relative percentages of Methane (CH4), Ethylene (C2H4), and Acetylene (C2H2):
  - PD : Partial Discharge
  - T1 : Thermal fault < 300 C
  - T2 : Thermal fault 300 - 700 C
  - T3 : Thermal fault > 700 C
  - D1 : Low-energy electrical discharge
  - D2 : High-energy electrical discharge (arcing)
  - DT : Mixed thermal and electrical fault
"""

from dataclasses import dataclass
import pandas as pd


FAULT_SEVERITY = {
    "NORMAL": 0,
    "PD": 1,
    "T1": 1,
    "T2": 2,
    "T3": 3,
    "DT": 3,
    "D1": 3,
    "D2": 4,
}


@dataclass
class DGAResult:
    fault_class: str
    pct_ch4: float
    pct_c2h4: float
    pct_c2h2: float
    severity: int


def classify_duval_triangle(ch4_ppm: float, c2h4_ppm: float, c2h2_ppm: float) -> DGAResult:
    total = float(ch4_ppm + c2h4_ppm + c2h2_ppm)
    if total < 15.0:
        return DGAResult("NORMAL", 0.0, 0.0, 0.0, FAULT_SEVERITY["NORMAL"])

    p_ch4 = 100.0 * ch4_ppm / total
    p_c2h4 = 100.0 * c2h4_ppm / total
    p_c2h2 = 100.0 * c2h2_ppm / total

    if p_ch4 >= 98.0:
        zone = "PD"
    elif p_c2h2 < 4.0 and p_c2h4 < 20.0:
        zone = "T1"
    elif p_c2h2 < 4.0 and 20.0 <= p_c2h4 < 50.0:
        zone = "T2"
    elif p_c2h2 < 15.0 and p_c2h4 >= 50.0:
        zone = "T3"
    elif p_c2h2 >= 13.0 and p_c2h4 < 23.0:
        zone = "D1"
    elif (p_c2h2 >= 29.0 and p_c2h4 >= 23.0) or (13.0 <= p_c2h2 < 29.0 and 23.0 <= p_c2h4 < 40.0):
        zone = "D2"
    else:
        zone = "DT"

    return DGAResult(
        fault_class=zone,
        pct_ch4=round(p_ch4, 2),
        pct_c2h4=round(p_c2h4, 2),
        pct_c2h2=round(p_c2h2, 2),
        severity=FAULT_SEVERITY[zone],
    )


def evaluate_dga_benchmark(csv_path: str) -> dict:
    df = pd.read_csv(csv_path)
    correct = 0
    predictions = []
    for _, row in df.iterrows():
        res = classify_duval_triangle(row["ch4_ppm"], row["c2h4_ppm"], row["c2h2_ppm"])
        predictions.append(res.fault_class)
        if res.fault_class == row["expected_class"]:
            correct += 1

    accuracy = correct / len(df) if len(df) else 0.0
    return {
        "total_cases": len(df),
        "matched": correct,
        "agreement_pct": round(accuracy * 100.0, 2),
        "predictions": predictions,
    }
