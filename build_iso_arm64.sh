#!/usr/bin/env bash
# Сборка загрузочного ISO для TOS: Debian bookworm + Xorg + Firefox ESR.
# Запускать на Debian/Ubuntu с интернетом и правами root:
#   sudo bash build_iso_arm64.sh
# Результат: ./tos-arm64.iso
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="$SRC_DIR/tos-build-arm64"

apt-get update
apt-get install -y live-build debian-archive-keyring

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

lb config \
  --mode debian \
  --distribution bookworm \
  --security false \
  --linux-packages "linux-image-arm64" \
  --linux-flavours "arm64" \
  --architectures arm64 \
  --archive-areas "main" \
  --mirror-bootstrap "http://deb.debian.org/debian" \
  --mirror-chroot "http://deb.debian.org/debian" \
  --mirror-binary "http://deb.debian.org/debian" \
  --binary-images iso \
  --bootappend-live "boot=live components quiet"

# Пакеты: Python для TOS, Xorg для графического режима, Firefox ESR для браузера
mkdir -p config/package-lists
cat > config/package-lists/tos.list.chroot <<'LISTEOF'
python3
ca-certificates
dbus
lynx
xorg
xinit
firefox-esr
fonts-dejavu-core
libgl1-mesa-dri
linux-image-arm64
LISTEOF

# Программа TOS
mkdir -p config/includes.chroot/opt/tos
cp "$SRC_DIR/main.py" config/includes.chroot/opt/tos/main.py
chmod 755 config/includes.chroot/opt/tos/main.py

# Служба: TOS запускается на tty1 сразу после загрузки
mkdir -p config/includes.chroot/etc/systemd/system
cat > config/includes.chroot/etc/systemd/system/tos.service <<'SVCEOF'
[Unit]
Description=TOS terminal OS
After=systemd-user-sessions.service
Conflicts=getty@tty1.service

[Service]
Environment=TOS_SYSTEM=1
Environment=TOS_HOME=/root/.tos
ExecStart=/usr/bin/python3 /opt/tos/main.py
StandardInput=tty
StandardOutput=tty
TTYPath=/dev/tty1
TTYReset=yes
TTYVHangup=yes
Restart=always

[Install]
WantedBy=multi-user.target
SVCEOF

# Сеть: DHCP на проводных интерфейсах (нужна для браузера)
mkdir -p config/includes.chroot/etc/netplan
cat > config/includes.chroot/etc/netplan/01-tos.yaml <<'NETEOF'
network:
  version: 2
  ethernets:
    all-ethernet:
      match:
        name: "en*"
      dhcp4: true
NETEOF
chmod 600 config/includes.chroot/etc/netplan/01-tos.yaml

# Хук: пользователь для браузера, службы TOS и сети, отключить getty на tty1
mkdir -p config/hooks/normal
cat > config/hooks/normal/0100-tos.hook.chroot <<'HOOKEOF'
#!/bin/sh
set -e
useradd -m -s /bin/bash tos || true
ln -sf /etc/systemd/system/tos.service /etc/systemd/system/multi-user.target.wants/tos.service
ln -sf /dev/null /etc/systemd/system/getty@tty1.service
ln -sf /lib/systemd/system/systemd-networkd.service /etc/systemd/system/multi-user.target.wants/systemd-networkd.service
ln -sf /lib/systemd/system/systemd-resolved.service /etc/systemd/system/multi-user.target.wants/systemd-resolved.service
HOOKEOF
chmod 755 config/hooks/normal/0100-tos.hook.chroot

lb build

# Имя выходного файла в live-build не фиксировано, поэтому ищем любой .iso
ISO_FILE="$(find . -maxdepth 1 -name '*.iso' | head -n 1)"
if [ -z "$ISO_FILE" ]; then
  echo "ОШИБКА: ISO-файл не найден в $BUILD_DIR" >&2
  ls -la >&2
  exit 1
fi
mv -f "$ISO_FILE" "$SRC_DIR/tos-arm64.iso"
echo "Готово: $SRC_DIR/tos-arm64.iso"
