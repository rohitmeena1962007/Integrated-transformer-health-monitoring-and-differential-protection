# Integrated Transformer Health Monitoring & 87T Differential Protection

A multi-parameter power transformer protection and health-monitoring pipeline combining **87T percentage-biased differential protection** (20 MVA, 132/33 kV Dyn11), **IEC 60599 Duval Triangle 1 Dissolved Gas Analysis (DGA)**, and **Arduino (C/C++) temperature and vibration sensing** into a unified health-index and trip decision engine.

## System Architecture 

```mermaid
flowchart LR
    S[Arduino C/C++ Sensor Node<br/>Temperature + Vibration RMS] -->|UART JSON 115200 baud| FUSE[Unified Health & Trip Engine<br/>src/health_pipeline.py]
    CT[HV/LV CT Phasors<br/>20 MVA 132/33 kV Dyn11] --> R87T[87T Differential Relay<br/>Dyn11 Comp + Dual Slope + 2nd Harmonic]
    R87T --> FUSE
    DGA[DGA Gas Samples<br/>CH4, C2H4, C2H2 ppm] --> DUVAL[Duval Triangle 1 Classifier<br/>IEC 60599 Zones]
    DUVAL --> FUSE
    FUSE --> OUT[Health Index 0-100<br/>HEALTHY / WARNING / ALARM / TRIP]
```

## Validation Plots

### 87T Dual-Slope Differential Characteristic & Inrush Immunity
![87T Percentage-Biased Differential Characteristic](assets/87t_bias_characteristic.png)

### Duval Triangle 1 DGA Fault Classification Benchmark
![Duval Triangle DGA Benchmark](assets/duval_triangle_benchmark.png)

## Key Engineering Highlights

- **87T Percentage-Biased Differential Protection (`src/differential_protection.py`, `matlab/transformer_87t_protection.m`):**
  - Models a **20 MVA, 132/33 kV Dyn11** transformer with matrix-based 30-degree vector-group phase compensation and zero-sequence elimination.
  - Uses a dual-slope percentage-biased characteristic (`pickup = 0.25 pu`, `slope1 = 25%`, `slope2 = 65%`, `breakpoint = 2.0 pu`) to stay stable under external through-faults and CT saturation.
  - Applies **second-harmonic restraint blocking** (`I2f / I1f >= 15%`) to restrain magnetizing inrush with **zero false trips**, while tripping internal faults within **1–2 cycles**.
- **Duval Triangle DGA Fault Classification (`src/duval_dga.py`):**
  - Classifies incipient thermal and electrical faults (`PD`, `T1`, `T2`, `T3`, `DT`, `D1`, `D2`) from `CH4`, `C2H4`, and `C2H2` concentrations.
  - Achieves **85.0% exact agreement (17/20)** on the reference fault dataset (`data/dga_reference_cases.csv`).
- **Arduino C/C++ Sensor Node & UART Pipeline (`firmware/transformer_sensor_node.ino`, `src/serial_reader.py`):**
  - Oversamples analog top-oil temperature (16x) and computes 64-sample RMS tank vibration, drives local LED/relay indicators, and streams JSON telemetry frames over UART (`115200 baud`).
  - Supports both live serial streaming (`--port COM3`) and offline CSV replay (`--simulate`).

## Validation Summary

| Verification Suite | Cases | Result |
| :--- | :---: | :--- |
| Normal Load & External Through-Faults (with CT Saturation) | 8 | **0 False Trips** |
| Magnetizing Inrush (2nd-Harmonic Restraint >= 15%) | 5 | **0 False Trips (100% Blocked)** |
| Internal Transformer Faults (3-Ph, L-G, L-L, Turn-to-Turn) | 7 | **100% Tripped in 1.0–1.9 Cycles** |
| Duval Triangle 1 DGA Reference Cases (`CH4`, `C2H4`, `C2H2`) | 20 | **85.0% Agreement (17/20)** |

## Project Structure

```text
├── assets/
│   ├── 87t_bias_characteristic.png   # Dual-slope 87T plot across 20 fault/inrush cases
│   └── duval_triangle_benchmark.png  # Ternary Duval Triangle 1 DGA plot
├── firmware/
│   └── transformer_sensor_node.ino   # Arduino C/C++ temperature/vibration node (UART JSON)
├── matlab/
│   └── transformer_87t_protection.m  # MATLAB 87T differential & inrush validation script
├── src/
│   ├── differential_protection.py    # 87T Dyn11 relay, dual-slope bias & 2nd-harmonic block
│   ├── duval_dga.py                  # IEC 60599 Duval Triangle 1 classifier & evaluator
│   ├── serial_reader.py              # Arduino UART JSON reader & offline replay loader
│   └── health_pipeline.py            # Multi-parameter sensor + DGA + 87T decision engine
├── data/
│   ├── dga_reference_cases.csv       # 20 labeled DGA benchmark fault cases
│   └── sample_sensor_telemetry.csv   # Sample Arduino UART telemetry log
└── tests/
    └── test_protection_suite.py      # 22-case pytest validation suite
```

## Quickstart

```bash
pip install -r requirements.txt

# Run the offline multi-parameter health & protection simulation
python -m src.health_pipeline --simulate

# Or read live JSON telemetry from an attached Arduino node
python -m src.health_pipeline --port COM3

# Run all 22 automated validation tests
pytest -v
```
