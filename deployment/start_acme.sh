#!/bin/sh
set -eu
test ! -e /etc/nginx/conf.d/avg.conf
test ! -e /etc/systemd/system/avg.service
test ! -e /srv/avg/current
install -d -m 0755 /srv/avg/shared/acme
ln -s /srv/avg/releases/20261130-1 /srv/avg/current
install -m 0644 /tmp/avg.service /etc/systemd/system/avg.service
systemctl daemon-reload
systemctl enable --now avg.service
install -m 0644 /tmp/avg-acme.conf /etc/nginx/conf.d/avg.conf
nginx -t
systemctl reload nginx
systemctl is-active avg.service
systemctl is-active nginx
ss -lnt
