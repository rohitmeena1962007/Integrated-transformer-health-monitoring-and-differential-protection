"""
Unified Multi-Parameter Transformer Health Monitoring & Trip Decision Pipeline.
Fuses:
  1. Arduino UART telemetry (top-oil temperature & tank vibration RMS)
  2. 87T percentage-biased differential protection relay decision
  3. IEC 60599 Duval Triangle 1 DGA fault classification
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from src.differential_protection import DifferentialRelay87T, RelayDecision, balanced_phasors
from src.duval_dga import DGAResult, classify_duval_triangle, evaluate_dga_benchmark
from src.serial_reader import load_offline_telemetry, stream_arduino_serial


@dataclass
class HealthAssessment:
    health_index: float
    status: str
    trip_command: bool
    reasons: list[str]
    relay_trip: bool
    dga_class: str
    temp_c: float
    vib_rms_g: float


def compute_health_decision(
    temp_c: float,
    vib_rms_g: float,
    relay_decision: RelayDecision,
    dga_result: DGAResult,
) -> HealthAssessment:
    """Compute composite Health Index (0-100) and unified trip decision."""
    score = 100.0
    reasons: list[str] = []

    if temp_c >= 95.0:
        score -= 40.0
        reasons.append(f"Critical top-oil temperature ({temp_c:.1f} C)")
    elif temp_c >= 75.0:
        score -= 18.0
        reasons.append(f"Elevated temperature ({temp_c:.1f} C)")

    if vib_rms_g >= 4.5:
        score -= 35.0
        reasons.append(f"Severe core/winding vibration ({vib_rms_g:.2f} g)")
    elif vib_rms_g >= 2.5:
        score -= 15.0
        reasons.append(f"Elevated vibration ({vib_rms_g:.2f} g)")

    dga_penalties = {"NORMAL": 0, "PD": 10, "T1": 12, "T2": 22, "T3": 35, "DT": 35, "D1": 35, "D2": 50}
    score -= dga_penalties.get(dga_result.fault_class, 20)
    if dga_result.fault_class != "NORMAL":
        reasons.append(f"DGA Duval zone: {dga_result.fault_class}")

    if relay_decision.trip:
        score = min(score, 10.0)
        reasons.append(
            f"87T differential trip (Id={relay_decision.i_diff_pu} pu, t={relay_decision.trip_time_cycles} cycles)"
        )
    elif relay_decision.blocked_by_inrush:
        reasons.append("87T restrained by 2nd-harmonic inrush blocking")

    health_index = max(0.0, round(score, 1))

    trip_command = bool(
        relay_decision.trip
        or (temp_c >= 95.0 and vib_rms_g >= 4.5)
        or (dga_result.fault_class == "D2" and (temp_c >= 85.0 or vib_rms_g >= 3.5))
    )

    if trip_command:
        status = "TRIP"
    elif health_index < 55.0:
        status = "ALARM"
    elif health_index < 80.0:
        status = "WARNING"
    else:
        status = "HEALTHY"

    return HealthAssessment(
        health_index=health_index,
        status=status,
        trip_command=trip_command,
        reasons=reasons or ["All electrical, thermal, vibration, and DGA indicators nominal"],
        relay_trip=relay_decision.trip,
        dga_class=dga_result.fault_class,
        temp_c=temp_c,
        vib_rms_g=vib_rms_g,
    )


def run_demo(port: str | None = None) -> None:
    relay = DifferentialRelay87T()
    data_dir = Path(__file__).resolve().parent.parent / "data"

    print("=== 1. Duval Triangle DGA Reference Benchmark ===")
    dga_stats = evaluate_dga_benchmark(str(data_dir / "dga_reference_cases.csv"))
    print(
        f"Matched {dga_stats['matched']}/{dga_stats['total_cases']} cases "
        f"({dga_stats['agreement_pct']}% agreement)\n"
    )

    if port:
        print(f"=== 2. Live Arduino UART Telemetry ({port} @ 115200 baud) ===")
        for frame in stream_arduino_serial(port=port, max_frames=5):
            r_dec = relay.evaluate_phasors("live_nominal", balanced_phasors(0.95, 0), balanced_phasors(0.95, 150))
            d_res = classify_duval_triangle(5.0, 2.0, 0.5)
            out = compute_health_decision(frame["temp_c"], frame["vib_rms_g"], r_dec, d_res)
            print(json.dumps(out.__dict__, indent=2))
        return

    print("=== 2. Multi-Parameter Health & Protection Scenarios ===")
    telemetry = load_offline_telemetry(str(data_dir / "sample_sensor_telemetry.csv"))

    scenarios = [
        ("Normal Load", balanced_phasors(0.95, 0), balanced_phasors(0.95, 150), 0.02, 5.0, 2.0, 0.5),
        ("Magnetizing Inrush", balanced_phasors(3.2, 0), balanced_phasors(0.0, 0), 0.28, 6.0, 3.0, 0.5),
        ("Thermal Stress (T2 + High Temp)", balanced_phasors(1.05, 0), balanced_phasors(1.05, 150), 0.03, 95.0, 55.0, 2.0),
        ("Internal Fault + Arcing (D2)", balanced_phasors(3.8, 0), balanced_phasors(0.3, 150), 0.04, 40.0, 90.0, 120.0),
    ]

    for idx, (name, i_hv, i_lv, h2, ch4, c2h4, c2h2) in enumerate(scenarios):
        row = telemetry[idx % len(telemetry)]
        r_dec = relay.evaluate_phasors(name, i_hv, i_lv, h2_ratio=h2)
        d_res = classify_duval_triangle(ch4, c2h4, c2h2)
        assessment = compute_health_decision(float(row["temp_c"]), float(row["vib_rms_g"]), r_dec, d_res)
        print(json.dumps({
            "scenario": name,
            "status": assessment.status,
            "health_index": assessment.health_index,
            "trip_command": assessment.trip_command,
            "dga_class": assessment.dga_class,
            "reasons": assessment.reasons,
        }, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Transformer Health Monitoring & 87T Pipeline")
    parser.add_argument("--simulate", action="store_true", help="Run offline multi-parameter demo")
    parser.add_argument("--port", type=str, default=None, help="Arduino serial port (e.g., COM3 or /dev/ttyUSB0)")
    args = parser.parse_args()
    run_demo(port=args.port)
