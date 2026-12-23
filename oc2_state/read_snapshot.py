"""Receive one nonempty OC2 state probe sample from localhost."""

import json
import socket
import time


def main():
    deadline = time.monotonic() + 20
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(("127.0.0.1", 38192))
        print("Waiting for an active kitchen snapshot (20 seconds)...", flush=True)
        while time.monotonic() < deadline:
            listener.settimeout(max(0.001, deadline - time.monotonic()))
            try:
                packet, _ = listener.recvfrom(65535)
            except TimeoutError:
                break
            snapshot = json.loads(packet)
            if snapshot.get("objects"):
                print(json.dumps(snapshot, ensure_ascii=False, indent=2))
                return
    raise SystemExit("No populated snapshot received. Check the plugin log and enter a level.")


if __name__ == "__main__":
    main()
