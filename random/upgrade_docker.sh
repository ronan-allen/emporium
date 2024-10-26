#!/bin/bash
# ========================================
# =       ======  =====  ====  ==  ====  =
# =  ====  ====    ====  ====  ==  ====  =
# =  ====  ===  ==  ===  ====  ==  ====  =
# =  ===   ==  ====  ==  ====  ==  ====  =
# =      ====  ====  ==   ==   ==        =
# =  ====  ==        ===  ==  ===  ====  =
# =  ====  ==  ====  ===  ==  ===  ====  =
# =  ====  ==  ====  ====    ====  ====  =
# =  ====  ==  ====  =====  =====  ====  =
# ========================================

# Script Name  : upgrade_docker.sh
# Author       : Ronan Allen
# Date         : 26/10/2024
# Description  : Did you install docker with docker.io on a debian based machine? Use this.

# ========================================

# Function to print status messages
print_status() {
  echo -e "\e[1;32m$1\e[0m" # Green for success
}

print_error() {
  echo -e "\e[1;31m$1\e[0m" # Red for errors
}

# Uninstall older versions of Docker if they exist
if apt-get remove -qq -y docker docker-engine docker.io containerd runc; then
  print_status "Uninstalled old Docker versions."
else
  print_error "No old Docker versions found or removal failed."
fi

# Remove any existing Docker repository to avoid conflicts
rm -f /etc/apt/sources.list.d/docker.list
print_status "Removed any old Docker repository references."

# Update the apt package index
apt-get update -qq -y && print_status "Package index updated."

# Install dependencies for HTTPS repository usage
if apt-get install -qq -y apt-transport-https ca-certificates curl software-properties-common gnupg; then
  print_status "Installed prerequisites for Docker repository."
else
  print_error "Failed to install prerequisites."
  exit 1
fi

# Add Docker’s official GPG key
if curl -fsSL https://download.docker.com/linux/debian/gpg | gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg; then
  print_status "Added Docker GPG key."
else
  print_error "Failed to add Docker GPG key."
  exit 1
fi

# Configure Docker's stable repository for Debian
OS_CODENAME=$(lsb_release -cs)
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/debian $OS_CODENAME stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null
print_status "Docker repository added for Debian."

# Update the apt package index after adding the Docker repository
apt-get update -qq -y && print_status "Package index updated after adding Docker repository."

# Install Docker Engine and CLI
if apt-get install -qq -y docker-ce docker-ce-cli containerd.io; then
  print_status "Installed Docker Engine and CLI."
else
  print_error "Failed to install Docker Engine and CLI."
  exit 1
fi

# Install Docker Compose
if curl -L -s "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose; then
  chmod +x /usr/local/bin/docker-compose
  print_status "Installed Docker Compose."
else
  print_error "Failed to install Docker Compose."
  exit 1
fi

# Verify the installation
print_status "Docker version: $(docker --version 2>/dev/null || echo 'Not available')"
print_status "Docker Compose version: $(docker-compose --version 2>/dev/null || echo 'Not available')"

print_status "Docker and Docker Compose installation completed successfully."
