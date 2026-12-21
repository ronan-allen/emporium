[← Emporium](../README.md)

# Proxmox Cloud-Init wizard

[cloud-init.py](cloud-init.py) builds a stopped VM or template on the current node. Use an interactive root terminal on Proxmox VE 8 or 9 with curl, Python 3, pvesh, qm and qemu-img. Allow at least 60 columns and 18 rows. Optional guest-agent installation needs virt-customize.

## Preview first

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/main/proxmox/cloud-init.py) && python3 -IB -c "$src" --dry-run )
```

Choose a distribution, image, VM ID, resources, storage and network. Preview mode still reads cluster inventory and release listings. It skips image staging and VM creation.

## Configure the VM

Step 03 shows the cluster VM ID, **VM name**, CPU cores, memory and disk size together. Use Tab or ↑/↓ to move between fields. Start typing to replace the selected value, or use ←/→ to edit it. Enter advances one field. Press Enter on **Continue to storage** to validate the form. Esc from storage returns to the same values.

## Create a VM or template

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/main/proxmox/cloud-init.py) && python3 -IB -c "$src" )
```

Use arrow keys and Enter to choose, Esc to go back, F10 to quit and F5 to deploy from the review screen. Configure an SSH public key before first boot. If an import fails after creation, inspect the retained VM using `qm config VMID`.

## Use a local image

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/main/proxmox/cloud-init.py) && python3 -IB -c "$src" --offline )
```

This skips release discovery. The launcher still needs GitHub access. For fully disconnected operation, use a local checkout.

Debian, Ubuntu and Alpine remote builds are checked against upstream checksums. Custom URLs and local images need independent verification. **Use once** cleans up staging after deployment. **Keep a local copy and use it** saves an unmodified image in `/var/lib/vz/import`. Export `PVE_IMAGE_DIR` to select another persistent directory. Use `TMPDIR` if the default staging filesystem is short on space.
