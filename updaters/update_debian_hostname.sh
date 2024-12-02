#!/bin/sh

# Script to change the hostname on Debian-based systems
# Usage: ./hostname.sh new-hostname

# Check if the script is run as root
if [ "$(id -u)" -ne 0 ]; then
  echo "Please run as root."
  exit 1
fi

# Check if a hostname argument is provided
if [ -z "$1" ]; then
  echo "Usage: $0 new-hostname"
  exit 1
fi

NEW_HOSTNAME="$1"

# Step 1: Temporarily change the hostname
echo "Changing hostname temporarily to $NEW_HOSTNAME..."
hostname "$NEW_HOSTNAME"

# Step 2: Update /etc/hostname
echo "Updating /etc/hostname..."
echo "$NEW_HOSTNAME" > /etc/hostname

# Step 3: Update /etc/hosts
echo "Updating /etc/hosts..."
sed -i "s/127\.0\.1\.1.*/127.0.1.1 $NEW_HOSTNAME/" /etc/hosts

# Step 4: Restart the hostname service
echo "Restarting hostname service..."
systemctl restart systemd-hostnamed

# Step 5: Suggest reboot
echo "Hostname changed to $NEW_HOSTNAME."
echo "Please reboot the system soon to ensure all services recognize the new hostname."
