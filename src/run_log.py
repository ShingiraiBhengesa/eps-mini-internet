
import argparse
import json
import re
import sys
import time
from pathlib import Path

# Validate run IDs before using them as folder names.
RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
DEFAULT_LOG_DIR = "logs"


def run_id_arg(value):
    """Validate a run ID provided through the command line."""
    if not RUN_ID_PATTERN.match(value):
        raise argparse.ArgumentTypeError(
            "run ID must be 1-64 characters: letters, digits, '.', '_' or '-', "
            "starting with a letter or digit"
        )
    return value


def log_path(log_dir, run_id, device):
    """Return the log file path for a device."""
    return Path(log_dir) / run_id / f"{device}.jsonl"


def format_console_record(record):
    """Format all event fields for readable terminal output."""
    device = record.get("device", "unknown")
    event = record.get("event", "unknown").replace("_", " ").upper()
    packet_type = record.get("type")
    message_id = record.get("message_id")

    heading = f"{device} | {event}"

    if packet_type:
        heading += f" | {packet_type}"

    if message_id:
        heading += f" {message_id}"

    lines = ["", heading]
    shown = {"device", "event", "type", "message_id"}

    groups = [
        (
            "Route",
            ("src", "dst", "next_hop", "gateway", "endpoint", "hop_limit"),
        ),
        (
            "Transfer",
            (
                "mode", "transfer", "seq", "attempt", "expected",
                "messages", "acked", "retransmissions", "timeout_s",
                "retries", "rate", "rtt_ms", "elapsed_s", "success",
                "failed_at",
            ),
        ),
        ("Log", ("run_id", "timestamp")),
    ]

    def display(value):
        if isinstance(value, (dict, list, bool)) or value is None:
            return json.dumps(value)
        return str(value)

    for label, keys in groups:
        values = [
            f"{key}={display(record[key])}"
            for key in keys
            if key in record
        ]

        shown.update(keys)

        if values:
            lines.append(f"  {label}: " + " | ".join(values))

    # Preserve additional information such as packet drop reasons.
    extra = [
        f"{key}={display(value)}"
        for key, value in record.items()
        if key not in shown
    ]

    if extra:
        lines.append("  Details: " + " | ".join(extra))

    return "\n".join(lines)


def create_logger(run_id, stream=None, path=None):
    """Create a logger for terminal output and optional JSON log files."""
    output = sys.stdout if stream is None else stream
    state = {"file": None}

    def log(device, event, packet=None, **details):
        record = {
            "run_id": run_id,
            "device": device,
            "timestamp": time.time(),
            "event": event,
        }

        if packet is not None:
            for key in ("message_id", "type", "src", "dst", "hop_limit"):
                record[key] = packet[key]

        record.update(details)

        line = json.dumps(
            record,
            default=str,
            separators=(",", ":"),
        )

        # Format interactive output while preserving machine-readable JSON.
        interactive = (
            stream is None
            and output is sys.stdout
            and hasattr(output, "isatty")
            and output.isatty()
        )

        console_line = (
            format_console_record(record)
            if interactive
            else line
        )

        print(console_line, file=output, flush=True)

        # Keep the original JSON format in saved log files.
        if path is not None:
            if state["file"] is None:
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                state["file"] = open(path, "a", encoding="utf-8")

            state["file"].write(line + "\n")
            state["file"].flush()

    def close():
        if state["file"] is not None:
            state["file"].close()
            state["file"] = None

    log.close = close
    return log
