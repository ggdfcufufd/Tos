#!/bin/sh
# Сборка облегчённого ISO TOS на Alpine Linux.
# Запускается внутри контейнера alpine:3.20 (см. build-alpine-tos.yml).
set -eu

SRC_DIR="$(cd "$(dirname "$0")" && pwd)"
WORK="/tmp/alpine-tos-work"
REL="v3.20"
MIRROR="https://dl-cdn.alpinelinux.org/alpine/${REL}"

apk add --no-cache wget alpine-sdk alpine-conf mkinitfs xorriso squashfs-tools mtools dosfstools syslinux grub grub-efi

if ! command -v grub-mkimage >/dev/null 2>&1; then
  echo "ОШИБКА: grub-mkimage не найден" >&2
  exit 1
fi
if ! command -v update-kernel >/dev/null 2>&1; then
  echo "ОШИБКА: update-kernel не найден после установки alpine-conf" >&2
  exit 1
fi

# Ключ для подписи modloop (mkimage требует PACKAGER_PRIVKEY из ~/.abuild/abuild.conf)
mkdir -p "$HOME/.abuild"
if [ ! -f "$HOME/.abuild/tos-key.rsa" ]; then
  openssl genrsa -out "$HOME/.abuild/tos-key.rsa" 2048
  openssl rsa -in "$HOME/.abuild/tos-key.rsa" -pubout -out "$HOME/.abuild/tos-key.rsa.pub"
fi
echo "PACKAGER_PRIVKEY=$HOME/.abuild/tos-key.rsa" > "$HOME/.abuild/abuild.conf"
cp "$HOME/.abuild/tos-key.rsa.pub" /etc/apk/keys/

rm -rf "$WORK"
mkdir -p "$WORK/out"
cd "$WORK"

wget -qO- https://github.com/alpinelinux/aports/archive/refs/heads/3.20-stable.tar.gz | tar xz
mv aports-3.20-stable aports
cp "$SRC_DIR/mkimg.tos.sh" aports/scripts/
cp "$SRC_DIR/genapkovl-tos.sh" aports/scripts/
chmod +x aports/scripts/genapkovl-tos.sh

export TOS_SRC="$SRC_DIR"

sh aports/scripts/mkimage.sh \
  --tag "$REL" \
  --outdir "$WORK/out" \
  --arch x86_64 \
  --repository "${MIRROR}/main" \
  --repository "${MIRROR}/community" \
  --profile tos \
  --workdir "$WORK/tmp"

ISO="$(find "$WORK/out" -maxdepth 1 -name '*.iso' | head -n 1)"
if [ -z "$ISO" ]; then
  echo "ОШИБКА: ISO не создан" >&2
  ls -la "$WORK/out" >&2
  exit 1
fi
cp "$ISO" "$SRC_DIR/tos-alpine.iso"
ls -la "$SRC_DIR/tos-alpine.iso"
