#!/usr/bin/env python3
"""Group supplied public IP addresses by the organization reported by IPinfo."""
import argparse
import ipaddress
import json
import sys
import urllib.request
from collections import defaultdict
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("addresses", nargs="+", help="IP addresses or a single .txt file")
    args = parser.parse_args()
    values = args.addresses
    if len(values) == 1 and values[0].endswith(".txt"):
        values = Path(values[0]).read_text(encoding="utf-8").splitlines()
    groups = defaultdict(list)
    failed = False
    for value in dict.fromkeys(v.strip() for v in values if v.strip()):
        try:
            ip = ipaddress.ip_address(value)
            if not ip.is_global or ip.is_multicast or "%" in value:
                raise ValueError("expected a public unicast address")
            with urllib.request.urlopen(f"https://ipinfo.io/{ip}/json", timeout=10) as response:
                org = json.load(response).get("org")
            if not org:
                raise ValueError("no organization returned")
            groups[org].append(str(ip))
        except (OSError, ValueError) as exc:
            print(f"{value!r}: {exc}", file=sys.stderr)
            failed = True
    for org, addresses in groups.items():
        print(org, *addresses, sep="\n  ")
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except OSError as exc:
        sys.exit(str(exc))
