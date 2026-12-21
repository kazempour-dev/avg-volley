#!/bin/sh
# First installation on an inventoried empty server. Refuse existing targets.
set -eu
if getent passwd avg >/dev/null || getent group avg >/dev/null || [ -e /srv/avg ] || [ -e /etc/avg ] || [ -e /var/backups/avg ]; then
    echo 'AVG account or target already exists; refusing to overwrite.' >&2
    exit 1
fi
if runuser -u postgres -- psql -Atqc "SELECT 1 FROM pg_roles WHERE rolname = 'avg'" | grep -q 1; then
    echo 'PostgreSQL role avg already exists; refusing to reuse it.' >&2
    exit 1
fi
if runuser -u postgres -- psql -Atqc "SELECT 1 FROM pg_database WHERE datname = 'avg_production'" | grep -q 1; then
    echo 'PostgreSQL database avg_production already exists; refusing to reuse it.' >&2
    exit 1
fi
useradd --system --user-group --home-dir /srv/avg --shell /usr/sbin/nologin avg
install -d -m 0755 /srv/avg /srv/avg/releases /srv/avg/releases/20261130-1 /srv/avg/shared /srv/avg/shared/media /srv/avg/shared/media/players /srv/avg/shared/media/club /srv/avg/shared/static
chown -R avg:avg /srv/avg/shared
install -d -o root -g avg -m 0750 /etc/avg
install -d -o root -g root -m 0700 /var/backups/avg
runuser -u postgres -- createuser avg
runuser -u postgres -- createdb -O avg avg_production
umask 077
runuser -u postgres -- pg_dump -Fc avg_production > /var/backups/avg/pre-migrate-empty-20261130.dump
pg_restore --list /var/backups/avg/pre-migrate-empty-20261130.dump | head -n 8
umask 022
tar -xzf /tmp/avg-release-20261130.tar.gz -C /srv/avg/releases/20261130-1
python3 -m venv /srv/avg/venv
/srv/avg/venv/bin/pip install -r /srv/avg/releases/20261130-1/requirements.txt
echo 'AVG_INITIAL_SETUP_COMPLETE'
