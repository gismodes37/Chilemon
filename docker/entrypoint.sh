#!/usr/bin/env bash
# Dev container entrypoint: applies the schema (idempotent) and creates the
# first admin from CHILEMON_ADMIN_USER / CHILEMON_ADMIN_PASS if no user exists.
set -euo pipefail

cd /opt/chilemon
mkdir -p data logs backups
php bin/install.php
chown -R www-data:www-data data logs backups

exec "$@"
