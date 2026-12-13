#!/usr/bin/env bash
# Checks the container hardening (docs/security.md) in the resolved compose file, without .env.
# Run by CI and after changes to docker-compose.yml, the override example, entrypoint.sh or gateway/.
#   scripts/smoke/validate_compose.sh
# Needs docker compose and jq; starts nothing.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO" || exit 1
failures=0
checks=0

pass() { checks=$((checks + 1)); }
fail() { checks=$((checks + 1)); failures=$((failures + 1)); echo "FAIL: $*"; }
check() { # check <description> <jq filter that must print true> <json>
    if [ "$(jq -r "$2" <<<"$3")" = true ]; then pass; else fail "$1"; fi
}

# The base file alone, and with the override example uncommented.
EXAMPLE="$(mktemp)"
trap 'rm -f "$EXAMPLE"' EXIT
awk '/^#  comfy2:/ {on = 1} /^# Needs Docker Compose/ {on = 0}
     on && /^#  / {print substr($0, 2); next} on && /^#$/ {next} {print}' \
    docker-compose.override.yml.example > "$EXAMPLE"

for files in "docker-compose.yml" "docker-compose.yml $EXAMPLE"; do
    args=()
    for f in $files; do args+=(-f "$f"); done
    if ! config="$(docker compose --env-file /dev/null "${args[@]}" config --format json 2>&1)"; then
        fail "docker compose config ($files): $config"
        continue
    fi
    label="docker-compose.yml"
    [ "$files" = "docker-compose.yml" ] || label="with the override example"

    serve="$(jq -r '.services | to_entries[] | select(.value.command == ["serve"]) | .key' <<<"$config")"
    [ -n "$serve" ] || fail "$label: no service runs entrypoint.sh serve"
    networks="$(jq -c '.networks' <<<"$config")"

    for name in $serve; do
        s="$(jq -c --arg n "$name" '.services[$n]' <<<"$config")"
        where="$label: $name"
        check "$where runs as uid 65532 (no host account), not root or 1000" '.user == "65532:65532"' "$s"
        check "$where drops every capability" '(.cap_drop // []) | index("ALL") != null' "$s"
        check "$where adds no capability back" '(.cap_add // []) | length == 0' "$s"
        check "$where sets no-new-privileges" '(.security_opt // []) | index("no-new-privileges:true") != null' "$s"
        check "$where has a read-only root filesystem" '.read_only == true' "$s"
        check "$where keeps /tmp in RAM, noexec" '[(.tmpfs // [])[] | select(startswith("/tmp:") and contains("noexec"))] | length == 1' "$s"
        check "$where publishes no port (the gateway does)" '(.ports // []) | length == 0' "$s"
        check "$where is on internal networks only" \
            "[.networks // {} | keys[] as \$k | $networks[\$k].internal == true] | (length > 0 and all)" "$s"
        check "$where runs offline (HF_HUB_OFFLINE, TRANSFORMERS_OFFLINE)" \
            '.environment.HF_HUB_OFFLINE == "1" and .environment.TRANSFORMERS_OFFLINE == "1"' "$s"
        check "$where gets no HF_TOKEN (only setup downloads)" '.environment | has("HF_TOKEN") | not' "$s"
        check "$where keeps no logs by default (DOCKER_LOG_DRIVER unset)" '.logging.driver == "none"' "$s"
        check "$where leaves Manager out by default" '.environment.COMFY_SERVE_SKIP_NODES == "ComfyUI-Manager"' "$s"
        writable="$(jq -r '[.volumes[] | select((.read_only // false) | not) | .target]
            - ["/workspace/ComfyUI/user", "/workspace/ComfyUI/input", "/workspace/ComfyUI/output",
               "/workspace/ComfyUI/input/cast", "/workspace/cache/serve"] | join(" ")' <<<"$s")"
        if [ -z "$writable" ]; then pass; else fail "$where mounts these writable (code and models must be read-only): $writable"; fi
        for target in /workspace/venv /workspace/ComfyUI /workspace/ComfyUI/custom_nodes /workspace/ComfyUI/models; do
            check "$where mounts $target read-only" \
                "[.volumes[] | select(.target == \"$target\") | .read_only == true] | (length == 1 and all)" "$s"
        done
    done

    # No shared writable cache folder.
    shared="$(jq -r --arg serve "$serve" '[.services | to_entries[] | select(.key as $k | $serve | split("\n") | index($k))
        | .value.volumes[] | select(.target == "/workspace/cache/serve") | .source] | group_by(.) | map(select(length > 1)[0]) | join(" ")' <<<"$config")"
    if [ -z "$shared" ]; then pass; else fail "$label: serving containers share a cache folder: $shared"; fi

    g="$(jq -c '.services.gateway' <<<"$config")"
    check "$label: gateway runs as uid 65533 (no host account)" '.user == "65533:65533"' "$g"
    check "$label: gateway drops every capability, adds none" \
        '((.cap_drop // []) | index("ALL") != null) and ((.cap_add // []) | length == 0)' "$g"
    check "$label: gateway sets no-new-privileges and a read-only root" \
        '((.security_opt // []) | index("no-new-privileges:true") != null) and .read_only == true' "$g"
    check "$label: gateway image is pinned by digest" '.image | test("@sha256:[0-9a-f]{64}$")' "$g"
    check "$label: gateway publishes on loopback by default" '[.ports[].host_ip] | all(. == "127.0.0.1")' "$g"
    check "$label: gateway keeps no logs by default" '.logging.driver == "none"' "$g"

    f="$(jq -c '.services["comfy-folders"]' <<<"$config")"
    check "$label: comfy-folders has no network" '.network_mode == "none"' "$f"
    check "$label: comfy-folders adds back only CHOWN, DAC_OVERRIDE and FOWNER" \
        '((.cap_drop // []) | index("ALL") != null) and ((.cap_add // []) | sort == ["CHOWN", "DAC_OVERRIDE", "FOWNER"])' "$f"
    check "$label: comfy-folders sets no-new-privileges and a read-only root" \
        '((.security_opt // []) | index("no-new-privileges:true") != null) and .read_only == true' "$f"
    check "$label: comfy-folders mounts no code or models (only what it prepares, and the sample inputs read-only)" \
        '(.volumes | length) as $n | [.volumes[] | select((.target | startswith("/prepare/")) or .target == "/cache"
            or (.target == "/samples" and .read_only == true))] | length == $n' "$f"
done

# comfy-setup only exists with its profile.
setup="$(docker compose --env-file /dev/null --profile setup -f docker-compose.yml config --format json | jq -c '.services["comfy-setup"]')"
check "comfy-setup is not root" '.user != null and (.user | startswith("0") | not)' "$setup"
check "comfy-setup drops every capability and sets no-new-privileges" \
    '((.cap_drop // []) | index("ALL") != null) and ((.cap_add // []) | length == 0) and ((.security_opt // []) | index("no-new-privileges:true") != null)' "$setup"
check "comfy-setup only runs with --profile setup" '.profiles == ["setup"]' "$setup"

# No pip, git, curl or wget in serve().
serve_body="$(awk '/^serve\(\) \{/,/^\}/' entrypoint.sh | grep -v '^\s*#')"
if [ -n "$serve_body" ] && ! grep -qE '(pip install|git (clone|pull)|curl |wget |bootstrap_asset_profiles)' <<<"$serve_body"; then
    pass
else
    fail "entrypoint.sh serve() installs or downloads something (pip, git, curl, wget, bootstrap)"
fi

# The gateway answers only allowed Host names.
if grep -q 'map \$host \$comfy_host_allowed' gateway/nginx.conf.template && \
    [ "$(grep -c 'if (\$comfy_host_allowed = 0)' gateway/nginx.conf.template)" -eq "$(grep -c '^\s*listen ' gateway/nginx.conf.template)" ]; then
    pass
else
    fail "gateway/nginx.conf.template: every server must refuse Host names outside COMFY_GATEWAY_HOSTS"
fi

echo "$((checks - failures))/$checks checks passed"
[ "$failures" -eq 0 ]
