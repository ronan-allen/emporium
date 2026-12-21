#!/bin/sh
# Narrow migration path for plain Debian hosts using a single sources.list.
set -eu
fail() { echo "$*" >&2; exit 1; }
case "${1:-}" in
    --help|-h) echo "Usage: debian-11-to-12.sh (interactive)"; exit 0 ;;
    '') ;;
    *) exit 2 ;;
esac
[ "$(id -u)" = 0 ] || fail "Run as root."
. /etc/os-release
[ "$ID:${VERSION_ID:-}" = debian:11 ] || fail "Debian 11 required."
[ ! -e /etc/pve/local ] || fail "Use the Proxmox upgrade procedure."
src=/etc/apt/sources.list
[ -f "$src" ] && [ ! -L "$src" ] || fail "Expected a regular sources.list."
for f in /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; do
    [ ! -e "$f" ] || fail "Review additional APT source $f manually."
done
awk '/^[[:space:]]*($|#)/ {next}
    $1 !~ /^deb(-src)?$/ || $2 !~ /^https?:\/\/(deb|security)\.debian\.org\/debian(-security)?\/?$/ || $3 !~ /^bullseye(-updates|-security)?$/ {bad=1}
    $1=="deb" && $3=="bullseye" {base=1}
    END {exit (bad || !base)}' "$src" || fail "Expected only standard Debian Bullseye entries."
[ -z "$(apt-mark showhold)" ] || fail "Review held packages first."
echo 'Back up the host and arrange console access. Package upgrades may interrupt services.'
printf 'Type bookworm to start the Debian 11 to 12 upgrade: '
read -r answer
[ "$answer" = bookworm ] || exit 0
apt-get update
apt-get upgrade
backup=$(mktemp /etc/apt/sources.list.bullseye.XXXXXX)
cp -p "$src" "$backup"
echo "Source backup: $backup"
sed -i -E '/^[[:space:]]*deb/s/^([[:space:]]*deb(-src)?[[:space:]]+[^[:space:]]+[[:space:]]+)bullseye/\1bookworm/' "$src"
apt-get update
apt-get upgrade
apt-get dist-upgrade
echo "Review the upgrade and reboot when ready."
