"""
Arduino UART Telemetry Reader.
Reads live JSON frames from the Arduino sensor node over serial (115200 baud)
or replays offline telemetry logs for hardware-free verification.
"""

import json
from typing import Iterator
import pandas as pd


def parse_telemetry_line(raw_line: str) -> dict | None:
    """Parse a single newline-delimited JSON frame emitted by transformer_sensor_node.ino."""
    line = raw_line.strip()
    if not line.startswith("{"):
        return None
    try:
        frame = json.loads(line)
        return {
            "ts_ms": int(frame["ts_ms"]),
            "temp_c": float(frame["temp_c"]),
            "vib_rms_g": float(frame["vib_rms_g"]),
            "hw_status": str(frame.get("hw_status", "OK")),
        }
    except (ValueError, KeyError, TypeError):
        return None


def stream_arduino_serial(port: str, baudrate: int = 115200, max_frames: int = 10) -> Iterator[dict]:
    """Stream live JSON telemetry frames from an attached Arduino over UART."""
    import serial  # pyserial

    count = 0
    with serial.Serial(port, baudrate=baudrate, timeout=2.0) as ser:
        while count < max_frames:
            raw = ser.readline().decode("utf-8", errors="ignore")
            parsed = parse_telemetry_line(raw)
            if parsed is not None:
                count += 1
                yield parsed


def load_offline_telemetry(csv_path: str) -> list[dict]:
    df = pd.read_csv(csv_path)
    return df.to_dict(orient="records")
