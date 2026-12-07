#!/bin/sh
# Writes nginx.conf with the allowed Host names into RAM and starts nginx.
set -eu
hosts="${COMFY_GATEWAY_HOSTS:-localhost 127.0.0.1 host.docker.internal}"
map=""
for host in $hosts; do
    # Names and addresses only.
    case "$host" in
        *[!A-Za-z0-9.:-]*|"")
            echo "gateway: COMFY_GATEWAY_HOSTS holds '$host', not a host name or address" >&2
            exit 1
            ;;
    esac
    map="$map$(printf '%s 1; ' "$host" | tr 'A-Z' 'a-z')"
done
export COMFY_GATEWAY_HOSTS_MAP="$map"
envsubst '$COMFY_GATEWAY_HOSTS_MAP' < /etc/nginx/comfy/nginx.conf.template > /tmp/nginx.conf
echo "gateway: serving Host $hosts"
exec nginx -c /tmp/nginx.conf -g 'daemon off;'
