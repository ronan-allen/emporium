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

## Upgrade Debian

[debian-upgrade.py](debian-upgrade.py) detects the installed release and offers **one major upgrade per run**. Use a standalone Debian VM or physical host with Python 3.7+, trusted CA certificates and the Debian archive keyring. On a remote VM, have hypervisor console access and use tmux or screen.

| Installed | Next release | Type to start |
| --- | --- | --- |
| 10 Buster | 11 Bullseye | `bullseye` |
| 11 Bullseye | 12 Bookworm | `bookworm` |
| 12 Bookworm | 13 Trixie | `trixie` |
| 13 Trixie | No changes | — |

### Preview

```sh
( url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/debian-upgrade.py; src=$(if command -v curl >/dev/null 2>&1; then curl -fsSL "$url"; else wget -O - "$url"; fi) && python3 -IB -c "$src" --dry-run )
```

The preview checks local package state, free space, architecture and repository configuration. It groups binary and source entries by suite and lists each filesystem once. Use `--dry-run --diff` for the exact APT edits. Neither preview writes files, fetches indexes or resolves dependencies. The launcher itself needs GitHub access.

### Diagnose an APT pinning stop

Use this read-only report to list active package priorities, repository hosts and suites, installed hosting package versions and holds. It does not refresh APT indexes or start the upgrade.

```sh
( url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/debian-upgrade.py; src=$(if command -v curl >/dev/null 2>&1; then curl -fsSL "$url"; else wget -O - "$url"; fi) && python3 -IB -c "$src" --diagnose )
```

If CloudPanel manages packages, keep its pins in place. A supported target OS alone does not establish compatibility with an in-place upgrade. Review the report and the vendor's migration guidance before changing the host. Check for private hostnames before sharing output.

### Upgrade with vendor repositories and APT pins

For Debian 12 → 13, the standard command handles the official Docker HTTPS Debian stable repository with an explicit signing key in either `.list` or `.sources` format. No vendor flag is needed for Docker alone. Active pins and other third-party sources still stop default mode. To keep all existing pins and include third-party HTTP(S) repositories, preview the proposed edits first.

```sh
( url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/debian-upgrade.py; src=$(if command -v curl >/dev/null 2>&1; then curl -fsSL "$url"; else wget -O - "$url"; fi) && python3 -IB -c "$src" --with-vendors --dry-run --diff )
```

Check every vendor URL and suite. This mode replaces exact release names such as `bookworm` in URL path segments and suites. It preserves signing options, version-independent channels and pin rules. Rules tied to a specific release may no longer match after switching. It cannot confirm application compatibility. Review vendor instructions, test a clone and take a restorable snapshot before proceeding.

```sh
( url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/debian-upgrade.py; src=$(if command -v curl >/dev/null 2>&1; then curl -fsSL "$url"; else wget -O - "$url"; fi) && python3 -IB -c "$src" --with-vendors )
```

If the official Docker Debian repository already points to Trixie on Debian 12, the wizard previews a temporary switch to Bookworm for the current-release update. It restores Trixie when Debian switches releases. This keeps the signing key and architecture options intact and does not force installed packages to downgrade. If the host needs a reboot before switching, Docker stays on Bookworm until the next run. Schedule downtime for Docker service restarts.

The live run updates the current release before checking target indexes. Failed index verification or simulation triggers a source rollback for that stage. Simulated removal of common hosting, Docker or OpenSSH server packages stops the run. Other packages can still be removed automatically. Manual review remains necessary for mixed releases, unfamiliar repository options, held packages and custom APT defaults.

### Upgrade

Take a tested full backup or VM snapshot first. Read the target release notes and schedule downtime. Press Enter at the codename prompt to cancel. Confirming once authorizes all routine package changes for this hop. Debconf uses defaults, and dpkg and ucf keep locally modified configuration files. Review any `.dpkg-dist` or `.ucf-dist` files afterwards. A package that requires manual intervention can still stop the run.

```sh
( url=https://raw.githubusercontent.com/ronan-allen/emporium/main/linux/debian-upgrade.py; src=$(if command -v curl >/dev/null 2>&1; then curl -fsSL "$url"; else wget -O - "$url"; fi) && python3 -IB -c "$src" )
```

To require a particular next release, add `--target 13` (or 11 or 12) after `"$src"` before the final parenthesis. Skips and downgrades are rejected. The [old shell entry point](debian-11-to-12.sh) fetches the same upgrader with the target fixed at 12.

1. Back up APT configuration, dpkg status and package lists under `/var/backups/debian-*-to-*-*/`. Keep these private. They can include repository credentials.
2. Update the current release fully. A pending reboot can stop the run here. Reboot and rerun after checking the host.
3. Switch to the next release, refresh signed indexes and simulate the full upgrade. After the initial codename confirmation, both releases use `apt-get -y` for minimal and full upgrades. APT can remove packages and services can restart automatically. Simulated removals are printed for information.
4. After successful verification, reboot manually. Check `cat /etc/os-release`, `dpkg --audit`, `systemctl --failed`, networking, SSH and application health before starting another hop.

### Supported systems and recovery

- Standard Debian `.list` and simple deb822 `.sources` files need both main and security entries. For Debian 12 → 13 the upgrader preserves the Debian cloud image mirror lists at `mirror+file:///etc/apt/mirrors/debian.list` and `mirror+file:///etc/apt/mirrors/debian-security.list`. In deb822 sources it drops `bookworm-backports` from shared suite lists or disables standalone backports stanzas. Re-enable Trixie backports separately if needed. Direct Debian mirror URLs are normalized to HTTPS. Debian 10 and 11 use [Debian archives](https://archive.debian.org/). These are migration steps, not long-term destinations. The 11→12 step adds `non-free-firmware` where `non-free` is enabled.
- Review third-party sources, backports, pins, holds, custom signing options and mixed suites manually. Default mode stops on unsupported active entries. Do not use it for Proxmox hosts or containers.
- Free-space checks are minimums. Review actual APT requirements for your installation. If archive signatures or TLS checks fail, correct the clock, CA certificates or Debian keyring before retrying.
- If the new indexes or dependency simulation fail, the script attempts to restore the source files changed in that stage. Package changes cannot be undone by restoring APT files. After a package failure, inspect the backup's `progress.log`, `/var/log/apt/term.log` and `dpkg --audit` from a console before rebooting or attempting recovery. The script never forces a reboot or autoremove.

### Debian references

[Debian 11](https://www.debian.org/releases/bullseye/) · [Debian 12 upgrade notes](https://www.debian.org/releases/bookworm/amd64/release-notes/ch-upgrading.en.html) · [Debian 13 upgrade notes](https://www.debian.org/releases/trixie/release-notes/upgrading.en.html) · [Debian 13 known issues](https://www.debian.org/releases/trixie/release-notes/issues.en.html)
