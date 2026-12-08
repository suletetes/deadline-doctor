#!/bin/sh
# Prepare WSL2 Ubuntu for the QNX QEMU target.
#
# Run inside WSL:  sh scripts/setup-wsl.sh
set -eu

echo "== apt update =="
sudo apt-get update

echo "== installing QEMU + networking tools =="
sudo apt-get install -y \
    qemu-system \
    qemu-utils \
    bridge-utils \
    libvirt-daemon-system \
    libvirt-clients \
    dnsmasq \
    net-tools

echo "== versions =="
qemu-system-x86_64 --version | head -n 1
echo "done. Next: install the QNX SDP quick-start QEMU image (needs your myQNX license)."
