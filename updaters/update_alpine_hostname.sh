#!/bin/bash

# Script to change the hostname on Alpine Linux
# Usage: ./change_hostname_alpine.sh new-hostname

if [ "$EUID" -ne 0 ]; then
  echo "Please run as root."
  exit 1
fi

if [ -z "$1" ]; then
  echo "Usage: $0 new-hostname"
  exit 1
fi

NEW_HOSTNAME="$1"

# Step 1: Temporarily change the hostname
echo "Changing hostname temporarily to $NEW_HOSTNAME..."
echo "$NEW_HOSTNAME" > /proc/sys/kernel/hostname

# Step 2: Update /etc/hostname
echo "Updating /etc/hostname..."
echo "$NEW_HOSTNAME" > /etc/hostname

# Step 3: Update /etc/hosts
echo "Updating /etc/hosts..."
sed -i "s/127\.0\.0\.1.*/127.0.0.1 localhost $NEW_HOSTNAME/" /etc/hosts

# Step 4: Restart the hostname service
echo "Restarting hostname service..."
/etc/init.d/hostname restart

# Step 5: Suggest reboot
echo "Hostname changed to $NEW_HOSTNAME."
echo "Please reboot the system soon to ensure all services recognize the new hostname."
