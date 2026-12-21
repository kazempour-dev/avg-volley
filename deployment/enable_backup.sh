#!/bin/sh
set -eu
test ! -e /usr/local/sbin/avg-backup
test ! -e /etc/systemd/system/avg-backup.service
test ! -e /etc/systemd/system/avg-backup.timer
install -m 0700 /tmp/avg-backup /usr/local/sbin/avg-backup
install -m 0644 /tmp/avg-backup.service /etc/systemd/system/avg-backup.service
install -m 0644 /tmp/avg-backup.timer /etc/systemd/system/avg-backup.timer
systemctl daemon-reload
systemctl enable --now avg-backup.timer
systemctl start avg-backup.service
test "$(systemctl show -p Result --value avg-backup.service)" = success
systemctl is-active avg-backup.timer
systemctl list-timers avg-backup.timer --no-pager
