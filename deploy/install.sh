#!/bin/sh
# Install or upgrade Statbeam on Debian 13. Configure HTTPS separately.
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077

die() {
    echo "$*" >&2
    exit 1
}

[ "$(id -u)" = 0 ] || die "Run the installer as root."
[ -d /run/systemd/system ] || die "Statbeam requires a running systemd."
[ -x /usr/bin/python3 ] && [ -x /usr/bin/gunicorn ] || die "Install python3 and gunicorn first."
getent group www-data >/dev/null || die "Missing www-data group. Install nginx first."
cd "$(dirname -- "$0")/.."

if ! getent passwd statbeam >/dev/null; then
    useradd --system --user-group --no-create-home --home-dir /var/lib/statbeam \
        --shell /usr/sbin/nologin statbeam
fi
[ "$(id -u statbeam)" != 0 ] && [ "$(id -gn statbeam)" = statbeam ] || \
    die "Expected a dedicated unprivileged statbeam user and group."

install -d -m 0700 /etc/statbeam
/usr/bin/python3 -I - <<'PY'
import hashlib
import secrets
from pathlib import Path

key = Path("/etc/statbeam/access.key")
digest = key.with_name("access.sha256")
if key.is_symlink() or digest.is_symlink():
    raise SystemExit("Refusing symlinks in /etc/statbeam.")
if not key.exists() and not digest.exists():
    with key.open("x") as stream:
        stream.write(secrets.token_urlsafe(24) + "\n")
    with digest.open("x") as stream:
        stream.write(hashlib.sha256(key.read_bytes().strip()).hexdigest() + "\n")
elif not (key.is_file() and digest.is_file()):
    raise SystemExit("Incomplete credentials. Restore the missing file in /etc/statbeam.")
else:
    value = key.read_bytes().strip()
    if not value or hashlib.sha256(value).hexdigest() != digest.read_text().strip():
        raise SystemExit("Credentials in /etc/statbeam do not match. Check them before upgrading.")
PY

install -d -m 0755 /opt/statbeam /opt/statbeam/web
install -m 0644 collector.py sampler.py server.py deploy/rotate.py /opt/statbeam/
install -m 0644 web/index.html web/style.css web/app.js web/charts.js web/theme.js \
    web/icons.svg web/mark.svg web/inter.woff2 web/plex.woff2 web/licenses.txt \
    web/stack.webp web/unit.webp /opt/statbeam/web/
install -m 0644 deploy/statbeam-collector.service deploy/statbeam-web.service /etc/systemd/system/

# systemd owns the state directory. Never replace the database during upgrades.
systemctl daemon-reload
systemctl enable statbeam-collector.service statbeam-web.service
systemctl restart statbeam-collector.service statbeam-web.service
echo "Statbeam services started. Read the viewing key as root in /etc/statbeam/access.key."
echo "Configure HTTPS and nginx separately using deploy/statbeam.nginx."
