#!/bin/sh
# Dump the database and keep two weeks. Old dumps are removed only after a
# new one has succeeded.
set -eu
dir=${BACKUP_DIR:-/var/backups/kreach}
db=${DB_NAME:-kreach}
umask 077
file="$dir/$db-$(date -u +%Y%m%dT%H%M%SZ).dump"
trap 'rm -f "$file.part"' EXIT
pg_dump -Fc -f "$file.part" "$db"
mv "$file.part" "$file"
find "$dir" -name "$db-*.dump" -mtime +14 -delete
