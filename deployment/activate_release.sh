#!/bin/sh
# Switch the live site to a rehearsed release; go back by itself on failure.
# Usage: activate_release.sh RELEASE
set -eu
release=/srv/avg/releases/$1
test -f "$release/manage.py"
previous=$(readlink -f /srv/avg/current)
cd "$release"
set -a; . /etc/avg/production.env; set +a
manage() { runuser -u avg -- /srv/avg/venv/bin/python manage.py "$@"; }

manage check --deploy
manage collectstatic --noinput -v 0
manage migrate --noinput

cp -p /etc/nginx/conf.d/avg.conf /var/backups/avg/nginx-before-$1.conf
install -m 0644 deployment/avg-https.conf /etc/nginx/conf.d/avg.conf

healthy() {
    for attempt in 1 2 3 4 5 6 7 8 9 10; do
        sleep 1
        curl -fsS -o /dev/null -H 'Host: avgvolley.ch' -H 'X-Forwarded-Proto: https' http://127.0.0.1:18012/ && return 0
    done
    return 1
}
ln -sfn "$release" /srv/avg/current
systemctl restart avg.service
if nginx -t && healthy; then
    systemctl reload nginx
    echo "AVG_RELEASE_ACTIVE $release (previous: $previous)"
else
    ln -sfn "$previous" /srv/avg/current
    cp -p /var/backups/avg/nginx-before-$1.conf /etc/nginx/conf.d/avg.conf
    systemctl restart avg.service
    echo "Release failed its health check; $previous is live again." >&2
    exit 1
fi
