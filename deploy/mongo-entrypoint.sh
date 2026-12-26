#!/bin/bash
set -euo pipefail
umask 077
install -o mongodb -g mongodb -m 0400 /run/secrets/mongo_keyfile /data/configdb/pipelinex-keyfile
# The official entrypoint drops root before reading initialization variables.
# Read the root-only mounted secret here; the official entrypoint clears it
# after initialization instead of persisting a plaintext copy in the volume.
MONGO_INITDB_ROOT_PASSWORD="$(cat /run/secrets/mongo_root_password)"
if [ "${#MONGO_INITDB_ROOT_PASSWORD}" -lt 24 ]; then
    echo "Configure a strong MongoDB root credential." >&2
    exit 1
fi
export MONGO_INITDB_ROOT_PASSWORD
unset MONGO_INITDB_ROOT_PASSWORD_FILE
exec /usr/local/bin/docker-entrypoint.sh mongod --replSet pipelinex --bind_ip_all --keyFile /data/configdb/pipelinex-keyfile
