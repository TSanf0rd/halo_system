#!/usr/bin/env python3
"""Halo Anchor — BLE scanner that monitors Halo tags and reports proximity."""

import argparse
import asyncio
import json
import struct
import sys
import time
import urllib.error
import urllib.request

from bleak import BleakScanner

# --- Constants ---
HALO_COMPANY_ID = 0xFFFF
BURST_TIMEOUT_SEC = 2.0
RSSI_THRESHOLD = -90

# --- State ---
rssi_buffer = []
last_packet_time = None
current_tag_id = None
current_battery = None


def _get_json(url: str) -> list | dict:
    """GET JSON and return parsed response."""
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def discover_tag_ids(backend_url: str, account_id: str) -> set[int]:
    """Query backend for all hardware_ids belonging to an account."""
    url = f"{backend_url}/api/v1/tags?account_id={account_id}"
    try:
        tags = _get_json(url)
        return {tag["hardware_id"] for tag in tags if tag.get("hardware_id")}
    except urllib.error.URLError as exc:
        print(f"Warning: failed to fetch tags from backend: {exc.reason}", file=sys.stderr)
        return set()


def _percentile(sorted_samples, p):
    """Return the p-th percentile of a sorted list (linear interpolation)."""
    n = len(sorted_samples)
    if n == 1:
        return sorted_samples[0]
    idx = (n - 1) * p / 100.0
    lower = int(idx)
    upper = lower + 1
    if upper >= n:
        return sorted_samples[-1]
    weight = idx - lower
    return sorted_samples[lower] * (1 - weight) + sorted_samples[upper] * weight


def filter_outliers_iqr(samples):
    """Remove outliers using IQR method. Returns filtered list."""
    if len(samples) < 4:
        return samples

    sorted_samples = sorted(samples)
    q1 = _percentile(sorted_samples, 25)
    q3 = _percentile(sorted_samples, 75)
    iqr = q3 - q1

    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr

    return [s for s in samples if lower_bound <= s <= upper_bound]


def process_burst(monitored_tag_ids: set[int]):
    """Process buffered RSSI samples and report range status."""
    global rssi_buffer, current_tag_id, current_battery

    if not rssi_buffer:
        return

    original_count = len(rssi_buffer)
    filtered = filter_outliers_iqr(rssi_buffer)
    filtered_count = len(filtered)

    if filtered_count == 0:
        print("No samples after filtering")
        rssi_buffer.clear()
        return

    mean_rssi = sum(filtered) / len(filtered)
    status = "IN RANGE" if mean_rssi >= RSSI_THRESHOLD else "OUT OF RANGE"

    print(f"\n--- [HALO BURST PROCESSED] ---")
    print(f"Tag ID:     {hex(current_tag_id)}")
    print(f"Battery:    {current_battery}%")
    print(f"Samples:    {original_count} collected, {filtered_count} after IQR")
    print(f"Mean RSSI:  {mean_rssi:.1f} dBm")
    print(f"Status:     {status}")
    print("-" * 30)

    rssi_buffer.clear()


def make_callback(monitored_tag_ids: set[int]):
    """Factory that returns a BLE callback bound to monitored_tag_ids."""
    global rssi_buffer, last_packet_time, current_tag_id, current_battery

    def callback(device, advertisement_data):
        global rssi_buffer, last_packet_time, current_tag_id, current_battery

        if HALO_COMPANY_ID in advertisement_data.manufacturer_data:
            raw_data = advertisement_data.manufacturer_data[HALO_COMPANY_ID]

            if len(raw_data) == 3:
                tag_id, battery = struct.unpack("<HB", raw_data)

                if tag_id in monitored_tag_ids:
                    rssi = advertisement_data.rssi
                    rssi_buffer.append(rssi)
                    last_packet_time = time.time()
                    current_tag_id = tag_id
                    current_battery = battery
                    print(f"Packet: RSSI={rssi} dBm (buffer: {len(rssi_buffer)})")

    return callback


async def main():
    global last_packet_time

    parser = argparse.ArgumentParser(
        description="Halo Anchor — scan for Halo tags and report proximity."
    )
    parser.add_argument(
        "-t",
        "--tag-id",
        type=int,
        action="append",
        help="Hardware ID of a tag to monitor (1-65535). Repeatable. Default: 1",
    )
    parser.add_argument(
        "--account-id",
        default=None,
        help="Query backend to discover all tags for this account",
    )
    parser.add_argument(
        "--backend-url",
        default="http://localhost:8000",
        help="Base URL of the Halo backend API",
    )
    args = parser.parse_args()

    monitored_tag_ids: set[int] = set(args.tag_id) if args.tag_id else {1}

    if args.account_id:
        discovered = discover_tag_ids(args.backend_url, args.account_id)
        if discovered:
            monitored_tag_ids = discovered
            print(f"Discovered {len(monitored_tag_ids)} tag(s) from backend")
        else:
            print("Warning: backend discovery returned no tags; using CLI defaults")

    print(f"Halo Anchor started. Monitoring tag IDs: {sorted(monitored_tag_ids)}")
    print("Press Ctrl+C to stop.\n")

    scanner = BleakScanner(detection_callback=make_callback(monitored_tag_ids))

    async with scanner:
        while True:
            await asyncio.sleep(0.5)

            if last_packet_time and rssi_buffer:
                elapsed = time.time() - last_packet_time
                if elapsed >= BURST_TIMEOUT_SEC:
                    process_burst(monitored_tag_ids)
                    last_packet_time = None


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nAnchor stopped by user.")
