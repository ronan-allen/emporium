#!/bin/sh
# Set a single host label while retaining localhost and unrelated aliases.
set -eu
name=${1:-}
case "$name" in
    -h|--help) echo "Usage: hostname.sh HOSTNAME"; exit 0 ;;
    ''|-*|*-|*[!a-zA-Z0-9-]*) echo "Expected a host label such as vm-01." >&2; exit 2 ;;
esac
[ "${#name}" -le 63 ] || exit 2
[ "$(id -u)" = 0 ] || { echo "Run as root." >&2; exit 1; }
. /etc/os-release
case "$ID" in
    debian) address=127.0.1.1 ;;
    alpine) address=127.0.0.1 ;;
    *) echo "Debian or Alpine required." >&2; exit 1 ;;
esac
[ ! -e /etc/pve/local ] || { echo "Do not rename a Proxmox node with this script." >&2; exit 1; }
old=$(hostname)
printf 'Change %s to %s and edit /etc/hosts? [y/N] ' "$old" "$name"
read -r answer
case "$answer" in y|Y|yes) ;; *) exit 0 ;; esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'exit 130' INT TERM HUP
awk -v ip="$address" -v old="$old" -v new="$name" '
$1 == ip {
    for (i=2; i<=NF && $i !~ /^#/; i++) {
        if ($i==old && old!="localhost") $i=new
        if ($i==new) found=1
    }
}
{print}
END {if (!found) print ip, new}
' /etc/hosts > "$work/hosts"
hostname "$name"
printf '%s\n' "$name" > /etc/hostname
cat "$work/hosts" > /etc/hosts
hostname
