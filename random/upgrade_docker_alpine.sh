#!/bin/sh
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

# Script Name  : upgrade_docker_alpine.sh
# Author       : Ronan Allen
# Date         : 26/10/2024
# Description  : Install and configure Docker and Docker Compose on Alpine Linux

# ========================================

# Function to print status messages
print_status() {
  echo -e "\033[1;32m$1\033[0m" # Green for success
}

print_error() {
  echo -e "\033[1;31m$1\033[0m" # Red for errors
}

# Update apk package index
apk update && print_status "Package index updated."

# Install Docker
if apk add docker; then
  print_status "Installed Docker."
else
  print_error "Failed to install Docker."
  exit 1
fi

# Start Docker service and enable it to start on boot
rc-update add docker boot && print_status "Docker service enabled on boot."
service docker start && print_status "Docker service started."

# Install Docker Compose
if curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose; then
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
