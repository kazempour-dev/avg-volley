#!/bin/sh
# Prove a release on this server without touching the live site or database.
# Usage: rehearse_release.sh RELEASE   (code already in /srv/avg/releases/RELEASE)
set -eu
release=/srv/avg/releases/$1
rehearsal=avg_rehearsal_$(date +%s)
test -f "$release/manage.py"
cd "$release"

systemctl start avg-backup.service
backup=$(ls -1dt /var/backups/avg/backup-????????/ | head -n 1)
echo "Fresh backup: $backup"
/srv/avg/venv/bin/pip install -q -r requirements.txt

media=$(mktemp -d)
chown postgres "$media"
runuser -u postgres -- createdb "$rehearsal"
trap 'runuser -u postgres -- dropdb --if-exists "$rehearsal"; rm -rf "$media"' EXIT
as_qa() {
    runuser -u postgres -- env DJANGO_SETTINGS_MODULE=avg_project.settings PYTHONDONTWRITEBYTECODE=1 \
        AVG_DATABASE_URL="postgresql://postgres@/$rehearsal" AVG_MEDIA_ROOT="$media" /srv/avg/venv/bin/python manage.py "$@"
}
as_qa test -v 1
runuser -u postgres -- pg_restore --no-owner -d "$rehearsal" < "$backup/database.dump"
as_qa migrate --noinput
as_qa makemigrations --check --dry-run
echo AVG_REHEARSAL_OK
