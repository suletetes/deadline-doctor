#!/bin/sh
# Boot the unpacked QNX quick-start image in QEMU (Linux/WSL) with user-mode
# networking and SSH forwarded to localhost.
#
#   IMAGE_DIR=~/qnx-qemu/qemu scripts/boot-qemu.sh
#
# Env: QEMU_CPUS (4), QEMU_RAM (4G), SSH_FWD_PORT (2222), QEMU_KVM (1 if set)
set -eu

: "${IMAGE_DIR:?set IMAGE_DIR to the unpacked qemu image directory}"

cd "$IMAGE_DIR"

kvm_args=""
if [ -n "${QEMU_KVM:-}" ]; then
    kvm_args="-enable-kvm -cpu host"
fi

# shellcheck disable=SC2086
exec qemu-system-x86_64 \
    -smp "${QEMU_CPUS:-4}" -m "${QEMU_RAM:-4G}" $kvm_args \
    -drive file=output/disk-qemu.vmdk,if=ide,id=drv0 \
    -netdev "user,id=net0,hostfwd=tcp::${SSH_FWD_PORT:-2222}-:22" \
    -device virtio-net-pci,netdev=net0 \
    -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-pci,rng=rng0 \
    -kernel output/ifs.bin \
    -display none -serial file:output/qemu.out -monitor none \
    -pidfile output/qemu.pid
