#!/bin/sh
set -eu
if [ -e /etc/avg/production.env ]; then
    echo 'Production environment already exists; refusing to overwrite.' >&2
    exit 1
fi
umask 027
secret=$(openssl rand -hex 48)
{
    printf 'DJANGO_SETTINGS_MODULE=avg_project.settings_production\n'
    printf 'DJANGO_SECRET_KEY=%s\n' "$secret"
    printf 'DJANGO_ALLOWED_HOSTS=avgvolley.ch,www.avgvolley.ch,panel.avgvolley.ch\n'
    printf 'AVG_PUBLIC_HOSTS=avgvolley.ch,www.avgvolley.ch\n'
    printf 'AVG_PANEL_HOSTS=panel.avgvolley.ch\n'
    printf 'DJANGO_CSRF_TRUSTED_ORIGINS=https://avgvolley.ch,https://www.avgvolley.ch,https://panel.avgvolley.ch\n'
    printf 'AVG_DATABASE_URL=postgresql://avg@/avg_production\n'
    printf 'AVG_MEDIA_ROOT=/srv/avg/shared/media\n'
    printf 'AVG_STATIC_ROOT=/srv/avg/shared/static\n'
} > /etc/avg/production.env
chown root:avg /etc/avg/production.env
chmod 0640 /etc/avg/production.env
unset secret

# Run all tests against a separate database and media directory, not production.
if runuser -u postgres -- psql -Atqc "SELECT 1 FROM pg_database WHERE datname IN ('avg_release_qa', 'test_avg_release_qa')" | grep -q 1; then
    echo 'QA database target already exists; refusing to reuse it.' >&2
    exit 1
fi
runuser -u postgres -- createdb avg_release_qa
install -d -o postgres -g postgres -m 0700 /tmp/avg-release-qa-media
cd /srv/avg/releases/20261130-1
runuser -u postgres -- env DJANGO_SETTINGS_MODULE=avg_project.settings AVG_DATABASE_URL=postgresql://postgres@/avg_release_qa AVG_MEDIA_ROOT=/tmp/avg-release-qa-media /srv/avg/venv/bin/python manage.py test -v 1

set -a
. /etc/avg/production.env
set +a
runuser -u avg -- /srv/avg/venv/bin/python manage.py shell -c 'from django.db import connection; c=connection.cursor(); c.execute("select current_database(),current_user,version()"); print(connection.vendor, *c.fetchone())'
runuser -u avg -- /srv/avg/venv/bin/python manage.py migrate --noinput
runuser -u avg -- /srv/avg/venv/bin/python manage.py makemigrations --check --dry-run
runuser -u avg -- /srv/avg/venv/bin/python manage.py check --deploy
runuser -u avg -- /srv/avg/venv/bin/python manage.py collectstatic --noinput --verbosity 0
echo 'AVG_RELEASE_PREPARATION_COMPLETE'
