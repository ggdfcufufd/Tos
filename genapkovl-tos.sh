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

cat > "$tmp/opt/tos/start.sh" <<'START_EOF'
#!/bin/sh
export TERM=linux TOS_SYSTEM=1
PY=""
for c in /usr/bin/python3 /usr/bin/python3.12 python3; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -n "$PY" ]; then
  exec "$PY" /opt/tos/main.py
fi
echo "TOS: python3 не найден. Установленные пакеты:"
apk info 2>/dev/null | head -60
echo "Оболочка открыта для диагностики."
exec /bin/sh
START_EOF
chmod 755 "$tmp/opt/tos/start.sh"

cat > "$tmp/etc/inittab" <<'INITTAB_EOF'
# /etc/inittab для TOS
::sysinit:/sbin/openrc sysinit
::sysinit:/sbin/openrc boot
::wait:/sbin/openrc default

# TOS на первом терминале: TERM=linux, системное выключение через /sbin
tty1::respawn:/opt/tos/start.sh
tty2::respawn:/sbin/getty 38400 tty2
tty3::respawn:/sbin/getty 38400 tty3

::ctrlaltdel:/sbin/reboot
::shutdown:/sbin/openrc shutdown
INITTAB_EOF

tar -c -C "$tmp" etc opt | gzip -9n > "$HOSTNAME.apkovl.tar.gz"
