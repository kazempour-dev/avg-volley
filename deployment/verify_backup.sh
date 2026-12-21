#!/bin/sh
# Validate a production snapshot using a separate PostgreSQL database and
# directory. This does not write to the live database or media tree.
set -eu
backup_dir=/var/backups/avg/backup-CGkaHIt0
restore_dir=/var/backups/avg/restore-check-20261130
restore_db=avg_restore_check_20261130
test -f "$backup_dir/database.dump"
test -f "$backup_dir/media.tar.gz"
test ! -e "$restore_dir"
if runuser -u postgres -- psql -Atqc "SELECT 1 FROM pg_database WHERE datname = '$restore_db'" | grep -q 1; then
    echo 'Restore database exists; refusing to overwrite.' >&2
    exit 1
fi
(cd "$backup_dir" && sha256sum -c SHA256SUMS)
runuser -u postgres -- createdb "$restore_db"
cat "$backup_dir/database.dump" | runuser -u postgres -- pg_restore --no-owner -d "$restore_db"
install -d -m 0700 "$restore_dir"
tar -xzf "$backup_dir/media.tar.gz" -C "$restore_dir"
sql='SELECT (SELECT count(*) FROM django_migrations), (SELECT count(*) FROM club_clubsettings), (SELECT count(*) FROM club_match), (SELECT count(*) FROM club_player)'
original=$(runuser -u postgres -- psql -d avg_production -Atc "$sql")
restored=$(runuser -u postgres -- psql -d "$restore_db" -Atc "$sql")
printf 'Live counts (migrations|settings|matches|players): %s\n' "$original"
printf 'Restored counts: %s\n' "$restored"
test "$original" = "$restored"
echo 'BACKUP_RESTORE_DATABASE_COUNTS_MATCH; media archive extracted; production media presently empty'
