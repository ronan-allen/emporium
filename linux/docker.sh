#!/bin/sh
# Use distro packages on Alpine and Docker's signed repository on Debian.
set -eu
case "${1:-}" in
    -h|--help) echo "Usage: docker.sh (interactive, Debian or Alpine)"; exit 0 ;;
    '') ;;
    *) exit 2 ;;
esac
[ "$(id -u)" = 0 ] || { echo "Run as root." >&2; exit 1; }
. /etc/os-release
case "$ID" in debian|alpine) ;; *) echo "Unsupported OS: $ID" >&2; exit 1 ;; esac
printf 'Install or upgrade Docker and Compose on %s? Services may restart. [y/N] ' "$PRETTY_NAME"
read -r answer
case "$answer" in y|Y|yes) ;; *) exit 0 ;; esac
if [ "$ID" = alpine ]; then
    apk add --update-cache --upgrade docker docker-cli-compose
    rc-update add docker default
    rc-service docker start
else
    for pkg in docker.io docker-compose docker-doc podman-docker containerd runc; do
        if dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q 'ok installed'; then
            echo "Review conflicting package $pkg before migrating to Docker CE." >&2
            exit 1
        fi
    done
    apt-get update
    apt-get install ca-certificates curl
    if ! grep -qs 'download.docker.com/linux/debian' /etc/apt/sources.list /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; then
        repo=/etc/apt/sources.list.d/docker.sources
        key=/etc/apt/keyrings/docker.asc
        [ ! -e "$repo" ] && [ ! -e "$key" ] || { echo "Review existing Docker files first." >&2; exit 1; }
        work=$(mktemp -d)
        trap 'rm -rf "$work"' EXIT
        trap 'exit 130' INT TERM HUP
        curl -fsSL https://download.docker.com/linux/debian/gpg -o "$work/key"
        install -d -m 0755 /etc/apt/keyrings
        install -m 0644 "$work/key" "$key"
        printf '%s\n' 'Types: deb' 'URIs: https://download.docker.com/linux/debian' \
            "Suites: ${VERSION_CODENAME:?}" 'Components: stable' \
            "Architectures: $(dpkg --print-architecture)" "Signed-By: $key" > "$repo"
        apt-get update
    fi
    apt-get --no-remove install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
docker --version
docker compose version
