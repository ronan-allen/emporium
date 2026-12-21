# Emporium

Small tools for Linux hosts, Proxmox, media libraries and everyday admin. Each folder has standalone commands you can run without cloning the repository.

| I want to… | Open | Requirements |
| --- | --- | --- |
| Build a Cloud-Init VM or template | [Proxmox](proxmox/) | Proxmox VE, root, interactive terminal |
| Change a hostname, install Docker or upgrade Debian 11 | [Linux](linux/) | Debian or Alpine, root |
| Organize media, clean folder names or create CBZs | [Files](files/) | Python 3.10+ |
| Group public IP addresses by ASN | [Network](network/) | Python 3.10+, IPinfo access |
| Calculate a credit for part of a billing month | [Web](web/) | Browser, Python 3 for the local server |

## Try a preview

From a directory containing media folders, preview removal of bracketed tags such as `[1080p]`. This leaves the folders untouched.

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/organize.py) && python3 -IB -c "$src" brackets )
```

## How the commands work

The commands fetch a [specific revision](https://github.com/ronan-allen/emporium/tree/e73c5c5236d2c49b0cc88e587b67aca06a15a389) and run only after a successful download. Review that revision before running anything as root. Use a POSIX shell with curl, or the PowerShell examples in [Files](files/). Python runs in isolated mode with bytecode writing disabled. Standard input stays connected to your terminal.

No launcher script is saved. The web preview removes its temporary directory on normal exit or Ctrl+C. Files you create, system changes, requested images and deliberate backups persist. Forced termination or a power loss can interrupt cleanup.

<details>
<summary>Private repository access</summary>

Anonymous raw links require public access. With GitHub CLI authenticated for this repository, define this helper in your current shell.

```sh
emporium_get() { gh api -H 'Accept: application/vnd.github.raw+json' "repos/ronan-allen/emporium/contents/$1?ref=e73c5c5236d2c49b0cc88e587b67aca06a15a389"; }
```

Use it in place of the curl fetch. For example, preview a Proxmox deployment as root on a node with GitHub CLI access.

```sh
( src=$(emporium_get proxmox/cloud-init.py) && python3 -IB -c "$src" --dry-run )
```

</details>

## Moving from the old layout

| Previous tool | Current equivalent |
| --- | --- |
| `conversion/CBZ Creator/script.py` | [create-cbz.py](files/create-cbz.py) |
| Both leading-space scripts in `organization/` | [organize.py](files/organize.py) with `trim` |
| Bracket cleanup script | `organize.py brackets` |
| `organize.bat` and `rename_subtitle_create_directory.bat` | `organize.py file` and `organize.py subtitles` |
| `network/get_asn.py` | [get-asn.py](network/get-asn.py) |
| Hostname and Docker scripts in `updaters/` | [hostname.sh](linux/hostname.sh) and [docker.sh](linux/docker.sh) detect the OS |
| `upgrade_debian_11_12.sh` | [debian-11-to-12.sh](linux/debian-11-to-12.sh) |
| `web/financial/prorata.php` | [prorata.html](web/prorata.html) runs in the browser |

## Maintenance

From a checkout on Linux, run `python3 -B check.py` for offline smoke tests. Keep scripts standalone, document their side effects and test on disposable data. When updating a script, commit the code first and refresh the pinned URLs in a follow-up commit. Preserve the pinned revision when merging.

Maintained by [Ronan Allen](https://github.com/ronan-allen).
