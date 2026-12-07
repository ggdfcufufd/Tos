#!/usr/bin/env bash
# Сборка загрузочного ISO для TOS: Ubuntu noble + Xorg + Firefox (Mozilla).
# Запускать на Ubuntu с интернетом и правами root:
#   sudo bash build_iso_arm64.sh
# Результат: ./tos-arm64.iso
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="$SRC_DIR/tos-build-arm64"

apt-get update
apt-get install -y live-build

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

lb config \
  --mode ubuntu \
  --distribution noble \
  --architectures arm64 \
  --archive-areas "main universe" \
  --mirror-bootstrap "http://ports.ubuntu.com/ubuntu-ports" \
  --mirror-chroot "http://ports.ubuntu.com/ubuntu-ports" \
  --mirror-binary "http://ports.ubuntu.com/ubuntu-ports" \
  --binary-images iso \
  --bootappend-live "boot=live components quiet"

# Пакеты: Python для TOS, Xorg для графики, сеть и текстовый браузер
mkdir -p config/package-lists
cat > config/package-lists/tos.list.chroot <<'LISTEOF'
python3
ca-certificates
dbus
lynx
xorg
xinit
fonts-dejavu-core
libgl1-mesa-dri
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

# Хук: Firefox из репозитория Mozilla (не snap), пользователь tos, службы
mkdir -p config/hooks/normal
cat > config/hooks/normal/0100-tos.hook.chroot <<'HOOKEOF'
#!/bin/sh
set -e
useradd -m -s /bin/bash tos || true
ln -sf /etc/systemd/system/tos.service /etc/systemd/system/multi-user.target.wants/tos.service
ln -sf /dev/null /etc/systemd/system/getty@tty1.service
ln -sf /lib/systemd/system/systemd-networkd.service /etc/systemd/system/multi-user.target.wants/systemd-networkd.service
ln -sf /lib/systemd/system/systemd-resolved.service /etc/systemd/system/multi-user.target.wants/systemd-resolved.service

# Firefox: репозиторий Mozilla вместо snap-заглушки Ubuntu
install -d -m 0755 /etc/apt/keyrings
wget -qO- https://packages.mozilla.org/apt/repo-signing-key.gpg > /etc/apt/keyrings/packages.mozilla.org.asc
echo "deb [signed-by=/etc/apt/keyrings/packages.mozilla.org.asc] https://packages.mozilla.org/apt mozilla main" > /etc/apt/sources.list.d/mozilla.list
printf 'Package: *\nPin: origin packages.mozilla.org\nPin-Priority: 1000\n' > /etc/apt/preferences.d/mozilla
printf 'Package: firefox\nPin: release o=Ubuntu\nPin-Priority: -1\n' > /etc/apt/preferences.d/no-snap-firefox
apt-get update
if apt-get install -y firefox; then
  echo "TOS: Firefox установлен"
else
  echo "TOS: Firefox не удалось установить, останется lynx"
fi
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
