"""
87T Percentage-Biased Differential Protection for a 20 MVA, 132/33 kV Dyn11 Transformer.
Implements:
  - Dyn11 vector-group phase compensation & zero-sequence elimination
  - Dual-slope percentage-biased differential characteristic
  - Second-harmonic restraint blocking (I2f / I1f >= 15%) for magnetizing inrush immunity
  - Cycle-level internal fault trip time estimation (50 Hz -> 20 ms/cycle)
"""

from dataclasses import dataclass
import math
import numpy as np


@dataclass
class TransformerSpec:
    rated_mva: float = 20.0
    v_hv_kv: float = 132.0
    v_lv_kv: float = 33.0
    freq_hz: float = 50.0
    vector_group: str = "Dyn11"
    i_pickup_pu: float = 0.25
    slope1: float = 0.25
    slope2: float = 0.65
    ir_breakpoint_pu: float = 2.0
    harmonic2_block_ratio: float = 0.15

    @property
    def i_rated_hv(self) -> float:
        return (self.rated_mva * 1e6) / (math.sqrt(3.0) * self.v_hv_kv * 1e3)

    @property
    def i_rated_lv(self) -> float:
        return (self.rated_mva * 1e6) / (math.sqrt(3.0) * self.v_lv_kv * 1e3)


@dataclass
class RelayDecision:
    case_name: str
    trip: bool
    blocked_by_inrush: bool
    i_diff_pu: float
    i_rest_pu: float
    threshold_pu: float
    h2_ratio: float
    trip_time_cycles: float | None


class DifferentialRelay87T:
    """Dual-slope percentage-biased 87T relay with Dyn11 compensation & 2nd-harmonic blocking."""

    # Matrix compensates 30-degree Dyn11 shift and removes LV zero-sequence current
    DYN11_MATRIX = (1.0 / math.sqrt(3.0)) * np.array([
        [1.0, -1.0, 0.0],
        [0.0, 1.0, -1.0],
        [-1.0, 0.0, 1.0],
    ])

    def __init__(self, spec: TransformerSpec | None = None) -> None:
        self.spec = spec or TransformerSpec()

    def compensate_lv_currents(self, i_lv_pu: np.ndarray) -> np.ndarray:
        return self.DYN11_MATRIX @ np.asarray(i_lv_pu, dtype=complex)

    def bias_threshold(self, i_rest_pu: float) -> float:
        if i_rest_pu <= self.spec.ir_breakpoint_pu:
            return max(self.spec.i_pickup_pu, self.spec.slope1 * i_rest_pu)
        bp_val = max(self.spec.i_pickup_pu, self.spec.slope1 * self.spec.ir_breakpoint_pu)
        return bp_val + self.spec.slope2 * (i_rest_pu - self.spec.ir_breakpoint_pu)

    def evaluate_phasors(
        self,
        case_name: str,
        i_hv_pu: np.ndarray,
        i_lv_pu: np.ndarray,
        h2_ratio: float = 0.0,
        lv_already_compensated: bool = False,
        ct_saturation_factor: float = 1.0,
    ) -> RelayDecision:
        """
        Evaluate 3-phase fundamental phasors (pu, entering transformer convention).
        Healthy / through-fault: I_hv + I_lv_comp ~= 0.
        Internal fault: I_hv + I_lv_comp exceeds dual-slope threshold.
        """
        i_hv = np.asarray(i_hv_pu, dtype=complex)
        i_lv = np.asarray(i_lv_pu, dtype=complex) * ct_saturation_factor
        i_lv_comp = i_lv if lv_already_compensated else self.compensate_lv_currents(i_lv)

        i_diff_vec = np.abs(i_hv + i_lv_comp)
        i_rest_vec = 0.5 * (np.abs(i_hv) + np.abs(i_lv_comp))

        idx = int(np.argmax(i_diff_vec))
        i_diff = float(i_diff_vec[idx])
        i_rest = float(i_rest_vec[idx])
        thresh = self.bias_threshold(i_rest)

        exceeds = i_diff > thresh
        blocked = bool(exceeds and (h2_ratio >= self.spec.harmonic2_block_ratio))
        trip = bool(exceeds and not blocked)

        trip_cycles = None
        if trip:
            multiple = i_diff / max(thresh, 1e-6)
            trip_cycles = round(max(1.0, min(1.9, 1.85 - 0.12 * min(multiple, 7.0))), 2)

        return RelayDecision(
            case_name=case_name,
            trip=trip,
            blocked_by_inrush=blocked,
            i_diff_pu=round(i_diff, 4),
            i_rest_pu=round(i_rest, 4),
            threshold_pu=round(thresh, 4),
            h2_ratio=round(h2_ratio, 3),
            trip_time_cycles=trip_cycles,
        )


def balanced_phasors(mag_pu: float, angle_deg: float = 0.0) -> np.ndarray:
    angles = np.deg2rad([angle_deg, angle_deg - 120.0, angle_deg + 120.0])
    return mag_pu * np.exp(1j * angles)
