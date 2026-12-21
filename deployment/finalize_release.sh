#!/bin/sh
set -eu
cd /srv/avg/releases/20261130-1
set -a
. /etc/avg/production.env
set +a
runuser -u avg -- /srv/avg/venv/bin/python manage.py shell -c 'from django.db import connection; c=connection.cursor(); c.execute("select current_database(),current_user,version()"); print(connection.vendor, *c.fetchone())'
runuser -u avg -- /srv/avg/venv/bin/python manage.py migrate --noinput
runuser -u avg -- /srv/avg/venv/bin/python manage.py makemigrations --check --dry-run
runuser -u avg -- /srv/avg/venv/bin/python manage.py check --deploy
runuser -u avg -- /srv/avg/venv/bin/python manage.py collectstatic --noinput --verbosity 0
echo 'AVG_RELEASE_PREPARATION_COMPLETE'
