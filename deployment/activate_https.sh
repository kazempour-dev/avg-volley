#!/bin/sh
set -eu
test -f /etc/nginx/conf.d/avg.conf
test ! -e /etc/letsencrypt/renewal-hooks/deploy/avg-reload-nginx
install -m 0644 /etc/nginx/conf.d/avg.conf /var/backups/avg/nginx-acme-initial.conf
install -m 0644 /tmp/avg-https.conf /etc/nginx/conf.d/avg.conf
if ! nginx -t; then
    install -m 0644 /var/backups/avg/nginx-acme-initial.conf /etc/nginx/conf.d/avg.conf
    echo 'HTTPS configuration failed validation; original AVG configuration restored.' >&2
    exit 1
fi
systemctl reload nginx
install -m 0755 /tmp/avg-reload-nginx /etc/letsencrypt/renewal-hooks/deploy/avg-reload-nginx
systemctl is-active certbot.timer
echo 'AVG_HTTPS_ACTIVE'
