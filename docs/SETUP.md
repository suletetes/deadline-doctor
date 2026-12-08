# Setup: QNX 8.0 in QEMU on Windows

Status: **draft** - fill in the exact versions and any deviations as you go
(spec task T1.5 says "steps that worked"). This machine is Windows with WSL2
available; the QEMU quick-start image is documented for Ubuntu hosts, so WSL2
is the primary path.

Environment verified on 2026-12-08:

- WSL2 distro: **Ubuntu 26.04 LTS** (the QNX QEMU quick-start image is only
  documented for Ubuntu 22.04/24.04 - if it misbehaves, install
  `Ubuntu-24.04` with `wsl --install -d Ubuntu-24.04` or use native Windows QEMU)
- `sudo` works with a password; the user is in the `sudo` group
- No QNX SDP, QNX Software Center, or QNX license on the machine yet
- QEMU installed via `scripts/setup-wsl.sh` (10.2.1) with **/dev/kvm available** (hardware acceleration works, 8 CPUs, 11 GB RAM in WSL)

## 0. Accounts and license (you, ~30 min)

1. Create a myQNX account: <https://www.qnx.com/account/login.html>
2. Request the free non-commercial license: <https://qnx.com/getqnx>
3. In the myQNX License Manager: accept the license, then deploy it to your email.

## 1. Install the QNX Software Center + SDP 8.0

Windows host (supported):

1. Download the QNX Software Center for Windows from
   <https://qnx.com/download/group.html?programid=29178> (installer needs
   administrator rights).
2. Install it. On this machine it landed in `C:\QNX\QNX Software Center`.
3. **Important - the Windows username contains a space** (`Suleiman Abdulkadir`),
   and the Eclipse-based QSC refuses a workspace path with spaces. Always launch:

   ```powershell
   & "C:\QNX\QNX Software Center\qnxsoftwarecenter.exe" -data C:\qnx\workspace
   ```

4. In QSC add an installation of **QNX Software Development Platform 8.0**
   (`com.qnx.qnx800`). **Choose `C:\qnx800` as the installation path** - the
   default under the user profile contains a space and breaks QNX tools.
5. Check in PowerShell: `C:\qnx800\qnxsdp-env.bat` then `qcc -V`
   (expect `gcc_ntox86_64`).

### Verified headless install (this machine, 2026-12-08)

The GUI is not needed. The CLI takes **equals-form** credential arguments
(the space form fails with `Unknown argument: -myqnx`):

```powershell
$env:MYQNX_PW = "<myQNX password>"   # never commit this
& "C:\QNX\QNX Software Center\qnxsoftwarecenter_clt.bat" -data "C:\qnx\workspace" `
    "-myqnx.user=<email>" "-myqnx.password=$env:MYQNX_PW" `
    -cleanInstall -mirrorBaseline qnx800 -installBaseline com.qnx.qnx800 `
    -destination "C:\qnx800"
```

Then add the QEMU quick-start image package:

```powershell
& "C:\QNX\QNX Software Center\qnxsoftwarecenter_clt.bat" -data "C:\qnx\workspace" `
    "-myqnx.user=<email>" "-myqnx.password=$env:MYQNX_PW" `
    -destination "C:\qnx800" -installPackage com.qnx.qnx800.quickstart.qemu
```

QSC writes the password in cleartext to its logs; delete
`C:\qnx\workspace\.metadata\.log` afterwards.

### Why WSL runs QEMU

QEMU + KVM is installed in WSL Ubuntu (`scripts/setup-wsl.sh`), while the SDP
and target tools live on Windows at `C:\qnx800`. The QEMU quick-start image
files are host-independent; they are unpacked and booted from WSL:

## 2. Get the QEMU quick-start image

In QSC install `com.qnx.qnx800.quickstart.qemu` (QSTI for QEMU).

In WSL2 Ubuntu 22.04/24.04:

```sh
sudo apt update
sudo apt install qemu-system qemu-utils bridge-utils libvirt-daemon-system \
                 libvirt-clients dnsmasq net-tools
cd ~/qnx800/images/qemu    # path inside WSL if SDP is installed there
./unpack_qemu_image.sh
```

Note: the QSTI package is documented for Ubuntu only, which is why this step
runs in WSL2. If you prefer a native Windows QEMU, the image files can be run
with `qemu-system-x86_64.exe` (TCG or WHPX), but that path is unsupported.

## 3. Boot and connect

Verified on this machine (2026-12-08). Copy the image into the WSL filesystem
first (QEMU disk I/O is much faster there than on /mnt/c):

```sh
mkdir -p ~/qnx-qemu && cd ~/qnx-qemu
cp /mnt/c/qnx800/images/qemu/qnx_sdp8.0_qemu_quickstart_*.tar.gz.* .
cat qnx_sdp8.0_qemu_quickstart_*.tar.gz.* | tar -xzf -
```

Boot it (KVM if `/dev/kvm` is writable, otherwise software emulation):

```sh
IMAGE_DIR=~/qnx-qemu/qemu QEMU_KVM=1 scripts/boot-qemu.sh
```

Networking is QEMU user-mode (SLIRP); no bridge or libvirt needed. SSH is
forwarded to localhost:

```sh
ssh -p 2222 qnxuser@127.0.0.1     # password: qnxuser
```

`tracelogger` needs root, and on the QSTI image `qnxuser` is in the `sudo`
group: `echo qnxuser | sudo -S tracelogger ...`.

## 4. Verify the target tooling

```sh
uname -a                 # QNX 8.0 x86pc x86_64
which gcc make           # on-target build is possible
```

## 5. Troubleshooting log

| Symptom | Fix |
|---|---|
| (fill in) | (fill in) |
