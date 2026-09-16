"""
22 Automated Validation Test Cases for 87T Differential Protection, Duval DGA,
Arduino UART Frame Parsing, and Unified Multi-Parameter Health Logic.
"""

from pathlib import Path
import numpy as np
import pytest

from src.differential_protection import DifferentialRelay87T, balanced_phasors
from src.duval_dga import classify_duval_triangle, evaluate_dga_benchmark
from src.health_pipeline import compute_health_decision
from src.serial_reader import parse_telemetry_line

relay = DifferentialRelay87T()


@pytest.mark.parametrize(
    "name,i_hv,i_lv,ct_sat",
    [
        ("no_load", balanced_phasors(0.05, 0), balanced_phasors(0.05, 150), 1.0),
        ("half_load", balanced_phasors(0.5, 0), balanced_phasors(0.5, 150), 1.0),
        ("rated_load", balanced_phasors(1.0, 0), balanced_phasors(1.0, 150), 1.0),
        ("overload_120pct", balanced_phasors(1.2, 0), balanced_phasors(1.2, 150), 1.0),
        ("ext_fault_3pu", balanced_phasors(3.0, 0), balanced_phasors(3.0, 150), 1.0),
        ("ext_fault_5pu_ct_err5pct", balanced_phasors(5.0, 0), balanced_phasors(5.0, 150), 0.95),
        ("ext_fault_6pu_ct_sat15pct", balanced_phasors(6.0, 0), balanced_phasors(6.0, 150), 0.85),
        ("ext_fault_8pu_ct_sat25pct", balanced_phasors(8.0, 0), balanced_phasors(8.0, 150), 0.75),
    ],
)
def test_no_false_trip_normal_and_external(name, i_hv, i_lv, ct_sat):
    res = relay.evaluate_phasors(name, i_hv, i_lv, h2_ratio=0.02, ct_saturation_factor=ct_sat)
    assert res.trip is False


@pytest.mark.parametrize(
    "name,mag_pu,h2_ratio",
    [
        ("inrush_mild_2pu", 2.0, 0.18),
        ("inrush_standard_3pu", 3.2, 0.25),
        ("inrush_heavy_5pu", 5.0, 0.32),
        ("inrush_sympathetic_2.5pu", 2.5, 0.20),
        ("inrush_borderline_h2_15pct", 3.0, 0.15),
    ],
)
def test_inrush_restraint_no_false_trips(name, mag_pu, h2_ratio):
    res = relay.evaluate_phasors(name, balanced_phasors(mag_pu, 0), balanced_phasors(0.0, 0), h2_ratio=h2_ratio)
    assert res.blocked_by_inrush is True
    assert res.trip is False


@pytest.mark.parametrize(
    "name,i_hv,i_lv",
    [
        ("internal_3ph_solid", balanced_phasors(4.0, 0), balanced_phasors(0.0, 0)),
        ("internal_3ph_infeed", balanced_phasors(3.5, 0), balanced_phasors(1.5, -30)),
        ("internal_single_phase_A", np.array([2.8 + 0j, 0.4 + 0j, 0.4 + 0j]), np.zeros(3)),
        ("internal_phase_to_phase_AB", np.array([3.0 + 0j, -3.0 + 0j, 0.2 + 0j]), np.zeros(3)),
        ("internal_turn_to_turn_low", np.array([0.8 + 0j, 0.1 + 0j, 0.1 + 0j]), np.zeros(3)),
        ("internal_high_impedance", balanced_phasors(0.65, 0), balanced_phasors(0.1, 150)),
        ("internal_bushing_fault", balanced_phasors(5.5, 0), balanced_phasors(0.2, 150)),
    ],
)
def test_internal_fault_trips_within_1_to_2_cycles(name, i_hv, i_lv):
    res = relay.evaluate_phasors(name, i_hv, i_lv, h2_ratio=0.04)
    assert res.trip is True
    assert res.trip_time_cycles is not None
    assert 1.0 <= res.trip_time_cycles <= 2.0


def test_duval_dga_reference_agreement():
    csv_path = Path(__file__).resolve().parent.parent / "data" / "dga_reference_cases.csv"
    stats = evaluate_dga_benchmark(str(csv_path))
    assert stats["total_cases"] == 20
    assert stats["agreement_pct"] == 85.0


def test_uart_parser_and_unified_pipeline():
    frame = parse_telemetry_line('{"ts_ms":4000,"temp_c":98.3,"vib_rms_g":5.12,"hw_status":"TRIP"}')
    assert frame is not None and frame["temp_c"] == 98.3

    r_ok = relay.evaluate_phasors("load", balanced_phasors(0.9, 0), balanced_phasors(0.9, 150))
    d_ok = classify_duval_triangle(4.0, 2.0, 0.0)
    h_ok = compute_health_decision(60.0, 0.9, r_ok, d_ok)
    assert h_ok.status == "HEALTHY" and h_ok.trip_command is False

    d_arc = classify_duval_triangle(35.0, 85.0, 125.0)
    h_trip = compute_health_decision(frame["temp_c"], frame["vib_rms_g"], r_ok, d_arc)
    assert h_trip.dga_class == "D2" and h_trip.trip_command is True and h_trip.status == "TRIP"
