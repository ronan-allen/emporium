[← Emporium](../README.md)

# Linux administration

Use a root shell with trusted CA certificates and either `curl` or `wget`. The commands use `curl` when available and fall back to `wget` on minimal installations such as Alpine. Review each linked script before running it. All commands ask before changing the host. Press Enter at the first confirmation to cancel.

## Set a hostname

Replace `vm-01` with a single host label. [hostname.sh](hostname.sh) updates the running hostname, `/etc/hostname` and the local hosts file on Debian or Alpine. Check DNS separately. Avoid cluster nodes and hosts where Cloud-Init manages the hostname.

```sh
( url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/hostname.sh; src=$(if command -v curl >/dev/null 2>&1; then curl -fsSL "$url"; else wget -O - "$url"; fi) && sh -c "$src" hostname.sh vm-01 )
```

## Install or upgrade Docker and Compose

[docker.sh](docker.sh) uses Docker CE on Debian and community packages on Alpine with OpenRC. Review [Docker's Debian instructions](https://docs.docker.com/engine/install/debian/) or enable Alpine's community repository first. The script stops for conflicting Debian packages. Existing version holds and repository configuration need separate review. Schedule downtime for running workloads, especially Swarm nodes.

```sh
( url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/docker.sh; src=$(if command -v curl >/dev/null 2>&1; then curl -fsSL "$url"; else wget -O - "$url"; fi) && sh -c "$src" docker.sh )
```

Check the result with `docker --version` and `docker compose version`.

## Upgrade Debian 11 to 12

[debian-11-to-12.sh](debian-11-to-12.sh) is for standalone Bullseye machines with a single standard Debian sources.list. Do not use it for Proxmox, containers, custom mirrors or third-party repositories. Read the [Bookworm upgrade notes](https://www.debian.org/releases/bookworm/amd64/release-notes/ch-upgrading.en.html), make a tested backup and arrange console access first.

```sh
( url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/debian-11-to-12.sh; src=$(if command -v curl >/dev/null 2>&1; then curl -fsSL "$url"; else wget -O - "$url"; fi) && sh -c "$src" debian-11-to-12.sh )
```

Type `bookworm` to start. APT may prompt during the upgrade. The old sources list stays in `/etc/apt/sources.list.bullseye.*`. It cannot roll back installed packages. Review the result before rebooting.
