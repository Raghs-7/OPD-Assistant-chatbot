#!/bin/sh
# Fill missing demo secrets, preserving existing values and custom settings.
set -eu
cd "$(dirname "$0")/.."
umask 077 # 7 --> read write and no execute for owner and nothing for group and others
if [ ! -e .env ]; then # if .env not present
    set -C
    grep -vE '^(POSTGRES_PASSWORD|OPD_DOCTOR_PASSWORD|OPD_STAFF_PASSWORD|OPD_ADMIN_PASSWORD|OPD_DATA_KEY|OPD_JWT_SECRET)=' .env.example > .env #overwrite .env
fi
for name in POSTGRES_PASSWORD OPD_DOCTOR_PASSWORD OPD_STAFF_PASSWORD OPD_ADMIN_PASSWORD OPD_DATA_KEY OPD_JWT_SECRET; do
    if ! grep -q "^${name}=." .env; then
        secret=$(openssl rand -hex 32)
        sed -i "/^${name}=$/d" .env
        printf '\n%s=%s\n' "$name" "$secret" >> .env
    fi
done
chmod 600 .env
echo 'Local .env is ready. See the private .env for doctor, staff and admin passwords.'
