#!/usr/bin/env bash
# Сборка загрузочного ISO для TOS под ARM64 (для UTM на Mac с Apple Silicon
# и для виртуалок ARM). Запускать на ARM64-хосте с интернетом и правами root:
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

# Для arm64 нужно зеркало ports.ubuntu.com. Загрузчик grub-efi выбирается по умолчанию для arm64.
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

mkdir -p config/package-lists
cat > config/package-lists/tos.list.chroot <<'EOF'
python3
ca-certificates
EOF

# Программа TOS (main.py не зависит от архитектуры)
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

mkdir -p config/hooks/normal
cat > config/hooks/normal/0100-tos.hook.chroot <<'EOF'
#!/bin/sh
set -e
ln -sf /etc/systemd/system/tos.service /etc/systemd/system/multi-user.target.wants/tos.service
ln -sf /dev/null /etc/systemd/system/getty@tty1.service
EOF
chmod 755 config/hooks/normal/0100-tos.hook.chroot

lb build

# Имя выходного файла зависит от версии live-build, поэтому берём по маске
mv -f live-image-arm64*.iso "$SRC_DIR/tos-arm64.iso"
echo "Готово: $SRC_DIR/tos-arm64.iso"
