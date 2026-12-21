#!/bin/sh
# Compatibility entry point for old Bookworm links. Never select a later target.
set -eu
case "${1:-}" in
    --help|-h) echo 'Usage: debian-11-to-12.sh [--dry-run]'; exit 0 ;;
    ''|--dry-run|--check) ;;
    *) exit 2 ;;
esac
[ "$#" -le 1 ] || exit 2
url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/debian-upgrade.py
if command -v curl >/dev/null 2>&1; then
    src=$(curl -fsSL "$url")
else
    src=$(wget -O - "$url")
fi
exec python3 -IB -c "$src" --target 12 "$@"
