#!/usr/bin/env bash
# Сборка загрузочного ISO для TOS (Debian live-build).
# Запускать на Debian/Ubuntu с интернетом и правами root:
#   sudo bash build_iso.sh
# Результат: ./tos.iso
set -euo pipefail

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
BUILD_DIR="$SRC_DIR/tos-build"

apt-get update
apt-get install -y live-build

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

lb config \
  --mode ubuntu \
  --distribution resolute \
  --archive-areas "main universe" \
  --binary-images iso-hybrid \
  --debian-installer none \
  --bootappend-live "boot=live components quiet"

# Пакеты: Python для TOS, curses, сеть не обязательна
mkdir -p config/package-lists
cat > config/package-lists/tos.list.chroot <<'EOF'
python3
ca-certificates
EOF

# Программа TOS
mkdir -p config/includes.chroot/opt/tos
cp "$SRC_DIR/main.py" config/includes.chroot/opt/tos/main.py
chmod 755 config/includes.chroot/opt/tos/main.py

# Служба: TOS запускается на tty1 сразу после загрузки
mkdir -p config/includes.chroot/etc/systemd/system
cat > config/includes.chroot/etc/systemd/system/tos.service <<'EOF'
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
EOF

# Хук: включить службу и отключить стандартный вход на tty1
mkdir -p config/hooks/normal
cat > config/hooks/normal/0100-tos.hook.chroot <<'EOF'
#!/bin/sh
set -e
ln -sf /etc/systemd/system/tos.service /etc/systemd/system/multi-user.target.wants/tos.service
ln -sf /dev/null /etc/systemd/system/getty@tty1.service
EOF
chmod 755 config/hooks/normal/0100-tos.hook.chroot

lb build

mv -f live-image-amd64.hybrid.iso "$SRC_DIR/tos.iso"
echo "Готово: $SRC_DIR/tos.iso"
