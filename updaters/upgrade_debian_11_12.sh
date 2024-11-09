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

# Script Name  : upgrade_debian_11_12.sh
# Author       : Ronan Allen
# Date         : 06/06/2024
# Description  : Upgrade debian from version 11 to 12

# ========================================

# Backup existing sources.list
cp /etc/apt/sources.list /etc/apt/sources.list.bak

# Update package information
apt update && apt upgrade -y

# Change 'bullseye' to 'bookworm' in sources.list
sed -i 's/bullseye/bookworm/g' /etc/apt/sources.list

# Update package information again
apt update

# Perform upgrade without installing new packages
apt upgrade --without-new-pkgs

# Perform a full upgrade
apt full-upgrade -y

# Clean up
apt autoremove -y
apt clean

echo "Upgrade from Debian 11 (Bullseye) to Debian 12 (Bookworm) completed."
