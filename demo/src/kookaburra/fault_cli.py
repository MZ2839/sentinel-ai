"""The `fault` command, run inside the fault injector's container."""

import argparse
import sys

import httpx2

from kookaburra.faults import PORT


def main() -> None:
    parser = argparse.ArgumentParser(prog="fault", description="Break the demo company, or fix it.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="list the faults and show which one is active")
    commands.add_parser("start", help="start a fault").add_argument("fault_id")
    commands.add_parser("reset", help="end any fault and return to normal")
    arguments = parser.parse_args()

    # Longer than a reset can take while it waits for surge traffic to stop.
    with httpx2.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=30) as client:
        match arguments.command:
            case "status":
                response = client.get("/faults")
            case "start":
                response = client.post(f"/faults/{arguments.fault_id}/start")
            case _:
                response = client.post("/reset")
    print(response.text)
    sys.exit(0 if response.is_success else 1)
