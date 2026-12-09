#!/bin/sh -e
# Оверлей Alpine: кладёт TOS и запускает его на tty1 вместо getty.
# TOS_SRC задаётся build_alpine_tos.sh и указывает на папку с main.py.
HOSTNAME="$1"
[ -z "$HOSTNAME" ] && { echo "usage: $0 hostname"; exit 1; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

mkdir -p "$tmp/opt/tos" "$tmp/etc"
cp "$TOS_SRC/main.py" "$tmp/opt/tos/main.py"
chmod 755 "$tmp/opt/tos/main.py"
echo "tos" > "$tmp/etc/hostname"

cat > "$tmp/etc/inittab" <<'INITTAB_EOF'
# /etc/inittab для TOS
::sysinit:/sbin/openrc sysinit
::sysinit:/sbin/openrc boot
::wait:/sbin/openrc default

# TOS на первом терминале: TERM=linux, системное выключение через /sbin
tty1::respawn:/usr/bin/env TERM=linux TOS_SYSTEM=1 /usr/bin/python3 /opt/tos/main.py
tty2::respawn:/sbin/getty 38400 tty2
tty3::respawn:/sbin/getty 38400 tty3

::ctrlaltdel:/sbin/reboot
::shutdown:/sbin/openrc shutdown
INITTAB_EOF

tar -c -C "$tmp" etc opt | gzip -9n > "$HOSTNAME.apkovl.tar.gz"
