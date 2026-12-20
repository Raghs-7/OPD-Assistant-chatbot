#!/bin/sh
# Fill missing demo secrets, preserving existing values and custom settings.
set -eu
cd "$(dirname "$0")/.."
umask 077
if [ ! -e .env ]; then
    set -C
    grep -vE '^(POSTGRES_PASSWORD|OPD_DOCTOR_PASSWORD)=' .env.example > .env
fi
for name in POSTGRES_PASSWORD OPD_DOCTOR_PASSWORD; do
    if ! grep -q "^${name}=." .env; then
        secret=$(openssl rand -hex 24)
        sed -i "/^${name}=$/d" .env
        printf '\n%s=%s\n' "$name" "$secret" >> .env
    fi
done
chmod 600 .env
echo 'Local .env is ready. The demo account is doctor. See OPD_DOCTOR_PASSWORD in .env.'
