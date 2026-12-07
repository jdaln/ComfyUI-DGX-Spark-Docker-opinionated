#!/usr/bin/env bash
# Input, output and user files belong to uid 65532 (docs/security.md). This removes them, or
# copies them out as yours, in a one-off container without network or capabilities.
#
#   scripts/tools/comfy_files.sh rm output/video/old_00001.mp4 [more ...]   remove (as 65532)
#   scripts/tools/comfy_files.sh rm output/tests                          a folder too
#   scripts/tools/comfy_files.sh take output/audio ~/somewhere            copy out, as you
#
# Paths start with input/, output/ or user/. COMFY_DATA: another data folder (default
# ../ComfyData; comfyui-2 uses ../ComfyData/user2).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
DATA="$(cd "${COMFY_DATA:-$REPO/../ComfyData}" && pwd)"
IMAGE="${COMFY_IMAGE:-comfyui-dgx-spark-docker-opinionated-comfy}"
LOCKED=(--rm --network none --cap-drop ALL --security-opt no-new-privileges --read-only)

usage() {
    sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
    exit 2
}

check_path() {
    case "$1" in
        input/*|output/*|user/*) ;;
        *) echo "comfy_files: $1 must start with input/, output/ or user/" >&2; exit 2 ;;
    esac
    case "/$1/" in
        */../*|*/./*) echo "comfy_files: $1 must not contain . or .. parts" >&2; exit 2 ;;
    esac
}

[ $# -ge 2 ] || usage
command="$1"
shift
case "$command" in
    rm)
        for path in "$@"; do check_path "$path"; done
        docker run "${LOCKED[@]}" --user 65532:65532 \
            -v "$DATA/input:/data/input" -v "$DATA/output:/data/output" -v "$DATA/user:/data/user" \
            --entrypoint sh "$IMAGE" -c 'cd /data && for p in "$@"; do rm -rv -- "$p"; done' sh "$@"
        ;;
    take)
        [ $# -eq 2 ] || usage
        check_path "$1"
        mkdir -p "$2"
        dest="$(cd "$2" && pwd)"
        docker run "${LOCKED[@]}" --user "$(id -u):$(id -g)" \
            -v "$DATA/input:/data/input:ro" -v "$DATA/output:/data/output:ro" -v "$DATA/user:/data/user:ro" \
            -v "$dest:/dest" \
            --entrypoint sh "$IMAGE" -c 'cp -rv --no-preserve=ownership,mode -- "/data/$1" /dest/' sh "$1"
        ;;
    *) usage ;;
esac
