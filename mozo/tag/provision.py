#!/usr/bin/env python3
"""Provision a Halo tag: create a backend record and generate a flashable sketch."""

import argparse
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request


def _post_json(url: str, payload: dict) -> dict:
    """POST JSON payload and return parsed JSON response."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_json(url: str) -> list | dict:
    """GET JSON and return parsed response."""
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Provision a Halo tag and generate a flashable Arduino sketch."
    )
    parser.add_argument(
        "--account-id",
        required=True,
        help="Account UUID to associate the new tag with",
    )
    parser.add_argument(
        "--label",
        default=None,
        help="Optional label for the tag (e.g. 'Jane keychain')",
    )
    parser.add_argument(
        "--hardware-id",
        type=int,
        default=None,
        help="Optional manual hardware_id (1-65535). Auto-generated if omitted.",
    )
    parser.add_argument(
        "--backend-url",
        default="http://localhost:8000",
        help="Base URL of the Halo backend API",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Directory to write the generated sketch. Defaults to a temp dir.",
    )
    parser.add_argument(
        "--template",
        default=os.path.join(os.path.dirname(__file__), "sketch_tag.ino"),
        help="Path to the tag firmware template",
    )
    args = parser.parse_args()

    # Validate template exists
    if not os.path.isfile(args.template):
        print(f"Error: template not found at {args.template}", file=sys.stderr)
        return 1

    # Build create payload
    payload = {"account_id": args.account_id}
    if args.label:
        payload["label"] = args.label
    if args.hardware_id is not None:
        payload["hardware_id"] = args.hardware_id

    # Create tag via backend API
    create_url = f"{args.backend_url}/api/v1/tags"
    print(f"Creating tag at {create_url} ...")
    try:
        tag = _post_json(create_url, payload)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        print(f"Error: backend returned {exc.code}: {body}", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"Error: failed to reach backend: {exc.reason}", file=sys.stderr)
        return 1

    tag_id = tag["id"]
    hardware_id = tag["hardware_id"]
    label = tag.get("label") or "(no label)"

    print(f"Tag created successfully!")
    print(f"  Backend ID:   {tag_id}")
    print(f"  Hardware ID:  {hardware_id}")
    print(f"  Label:        {label}")

    # Read template and substitute
    with open(args.template, "r") as f:
        template = f.read()

    if "{{HALO_TAG_ID}}" not in template:
        print(
            "Error: template does not contain {{HALO_TAG_ID}} placeholder",
            file=sys.stderr,
        )
        return 1

    rendered = template.replace("{{HALO_TAG_ID}}", str(hardware_id))

    # Determine output directory
    out_dir = args.output_dir
    if out_dir is None:
        out_dir = tempfile.mkdtemp(prefix=f"halo-tag-{hardware_id}-")
    else:
        os.makedirs(out_dir, exist_ok=True)

    out_path = os.path.join(out_dir, "sketch_tag.ino")
    with open(out_path, "w") as f:
        f.write(rendered)

    print(f"\nGenerated sketch written to: {out_path}")
    print("\nTo flash the tag:")
    print(f"  arduino-cli compile --fqbn esp32:esp32:esp32c6 {out_dir}")
    print(f"  arduino-cli upload --fqbn esp32:esp32:esp32c6 --port /dev/ttyUSB0 {out_dir}")
    print("\nOr with PlatformIO:")
    print(f"  cd {out_dir} && pio run --target upload")

    return 0


if __name__ == "__main__":
    sys.exit(main())
