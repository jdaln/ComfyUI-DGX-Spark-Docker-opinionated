#!/bin/bash
# Modes, one per compose service (docs/security.md):
#   setup    comfy-setup: venv, packages, node packs, patches, models. Internet, your uid.
#   folders  comfy-folders: folders under /prepare to uid 65532, old caches under /cache cleared.
#   serve    comfyui (default): starts ComfyUI only. No route out, uid 65532.

VENV_PATH="/workspace/venv"
CONSTRAINTS_FILE="/workspace/constraints.txt"
ASSET_BOOTSTRAP_HELPER="${COMFY_ASSET_BOOTSTRAP_HELPER:-/usr/local/bin/bootstrap_comfy_assets.sh}"
COMFY_PATCH_DIR="${COMFY_PATCH_DIR:-/workspace/patches/comfyui}"
CUSTOM_NODE_PATCH_DIR="${CUSTOM_NODE_PATCH_DIR:-/workspace/patches/custom_nodes}"
SERVE_UID="${COMFY_SERVE_UID:-65532}"

require_writable_dir() {
    dir="$1"
    if ! mkdir -p "$dir"; then
        echo "ERROR: cannot create required directory: $dir" >&2
        exit 1
    fi

    probe="$dir/.write-test-$$"
    if ! touch "$probe" 2>/dev/null; then
        echo "ERROR: required path is not writable by $(id -u):$(id -g): $dir" >&2
        exit 1
    fi
    rm -f "$probe"
}

asset_bootstrap_helper() {
    if [ ! -x "$ASSET_BOOTSTRAP_HELPER" ]; then
        echo "ERROR: asset bootstrap helper is missing or not executable: $ASSET_BOOTSTRAP_HELPER" >&2
        return 1
    fi

    "$ASSET_BOOTSTRAP_HELPER" "$@"
}

configure_custom_node_example_workflows() {
    allowlist="$(asset_bootstrap_helper allowlist)"
    if [ -z "$allowlist" ]; then
        return 0
    fi

    export COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST="$allowlist"
    echo "Exposing custom node example workflows for: $allowlist"
}

# Opinionated adjustments to the mounted ComfyUI checkout (example-workflow
# gating pending upstream support, LTX blueprint/profile alignment, bundled
# template smoke harness). Each patch is skipped when already present; a patch
# that no longer fits the checkout only costs its own behavior, never startup.
apply_comfyui_patches() {
    comfy_dir="/workspace/ComfyUI"

    ls "$COMFY_PATCH_DIR"/*.patch >/dev/null 2>&1 || return 0

    if ! command -v patch >/dev/null 2>&1; then
        echo "WARNING: 'patch' is unavailable; skipping ComfyUI startup patches" >&2
        return 0
    fi

    for patch_file in "$COMFY_PATCH_DIR"/*.patch; do
        patch_name="$(basename "$patch_file")"
        if (cd "$comfy_dir" && patch -p1 -N --dry-run < "$patch_file" >/dev/null 2>&1); then
            echo "Applying ComfyUI patch: $patch_name..."
            (cd "$comfy_dir" && patch -p1 -N --no-backup-if-mismatch < "$patch_file")
        elif (cd "$comfy_dir" && patch -p1 -R --dry-run < "$patch_file" >/dev/null 2>&1); then
            : # already applied
        else
            echo "WARNING: ComfyUI patch does not apply to this checkout, skipping: $patch_name" >&2
        fi
    done
}

# Same idea for third-party node packs. They are cloned fresh from
# custom_nodes.txt, so a compatibility fix would otherwise be lost on every
# new machine. Patches are relative to the custom_nodes directory.
apply_custom_node_patches() {
    nodes_dir="/workspace/ComfyUI/custom_nodes"

    ls "$CUSTOM_NODE_PATCH_DIR"/*.patch >/dev/null 2>&1 || return 0

    if ! command -v patch >/dev/null 2>&1; then
        echo "WARNING: 'patch' is unavailable; skipping custom node startup patches" >&2
        return 0
    fi

    for patch_file in "$CUSTOM_NODE_PATCH_DIR"/*.patch; do
        patch_name="$(basename "$patch_file")"
        if (cd "$nodes_dir" && patch -p1 -N --dry-run < "$patch_file" >/dev/null 2>&1); then
            echo "Applying custom node patch: $patch_name..."
            (cd "$nodes_dir" && patch -p1 -N --no-backup-if-mismatch < "$patch_file")
        elif (cd "$nodes_dir" && patch -p1 -R --dry-run < "$patch_file" >/dev/null 2>&1); then
            : # already applied
        else
            echo "WARNING: custom node patch does not apply, skipping: $patch_name" >&2
        fi
    done
}

bootstrap_asset_profiles() {
    asset_bootstrap_helper bootstrap
}

# COMFY_NODE_WHITELIST and COMFY_NODE_BLACKLIST match exactly on the directory
# name under custom_nodes/, which is often not the project name (the SAM3 pack
# clones as ComfyUI-SAM3-DGX-Spark, not ComfyUI-SAM3). A name that matches
# nothing is dropped without a word, so the setting looks applied when it is
# not. Say so instead.
warn_unknown_node_names() {
    var_name="$1"
    shift
    [ "$#" -gt 0 ] || return 0

    declare -A installed_nodes=()
    for node_path in /workspace/ComfyUI/custom_nodes/*; do
        [ -d "$node_path" ] || continue
        installed_nodes["$(basename "$node_path")"]=1
    done

    # Nothing cloned yet (DISABLE_ALL_CUSTOM_NODES, or a first run that failed);
    # every name would look wrong, so stay quiet.
    [ "${#installed_nodes[@]}" -gt 0 ] || return 0

    for node in "$@"; do
        if [ -z "${installed_nodes[$node]:-}" ]; then
            echo "WARNING: ${var_name} lists '${node}', which is not a directory in /workspace/ComfyUI/custom_nodes; it will have no effect" >&2
        fi
    done
}

# ----------------------------------------------------------------------------- setup

setup() {
    # Create venv if not exists (first run only)
    if [ ! -f "$VENV_PATH/bin/activate" ]; then
        echo "Creating virtual environment..."
        python3 -m venv "$VENV_PATH"
    fi

    # Ensure all pip operations target the project virtual environment.
    source "$VENV_PATH/bin/activate"

    # Update base packages
    echo "Checking/updating base packages..."
    export PIP_CONSTRAINT="$CONSTRAINTS_FILE"
    python -m pip install --upgrade pip
    python -m pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130

    # SageAttention from the local wheel, always. Serve drops the flag when the import fails.
    echo "Installing SageAttention from local pre-built wheel..."
    if ! ls /opt/sageattention/sageattention-*.whl >/dev/null 2>&1 || \
        ! python -m pip install --no-deps --force-reinstall /opt/sageattention/sageattention-*.whl; then
        echo "WARNING: SageAttention wheel is unavailable or invalid; serve will run without --use-sage-attention"
    fi

    # Back up the wheels this image installs into the mounted SelfBuiltWheels/, so the
    # artifacts a working container was built from stay on the host. A wheel of the
    # same name already there, such as a committed one, is not overwritten: another
    # build of it goes to SelfBuiltWheels/from-image/, which git ignores. A rebuilt
    # image, or a second instance on another image, then leaves tracked files alone.
    WHEELS_BACKUP_DIR="/workspace/SelfBuiltWheels"
    if ! mkdir -p "$WHEELS_BACKUP_DIR"; then
        echo "ERROR: cannot create backup dir: $WHEELS_BACKUP_DIR" >&2
    fi
    sync_wheel() {
        src="$1"
        subdir="$2"
        [ -f "$src" ] || return
        dst_dir="$WHEELS_BACKUP_DIR/$subdir"
        dst="$dst_dir/$(basename "$src")"
        if [ -f "$dst" ] && ! cmp -s "$src" "$dst"; then
            dst_dir="$WHEELS_BACKUP_DIR/from-image/$subdir"
            dst="$dst_dir/$(basename "$src")"
        fi
        [ -f "$dst" ] && cmp -s "$src" "$dst" && return
        if ! mkdir -p "$dst_dir"; then
            echo "ERROR: cannot create dir: $dst_dir" >&2
            return 1
        fi
        echo "Backing up wheel: ${dst#"$WHEELS_BACKUP_DIR"/}"
        if ! cp -f "$src" "$dst"; then
            echo "ERROR: cannot copy $src to $dst" >&2
            return 1
        fi
    }
    for src in /opt/flash-attn/*.whl; do
        [ -e "$src" ] || continue
        sync_wheel "$src" "flash-attn"
    done
    for src in /opt/onnxruntime/onnxruntime_gpu-*.whl; do
        [ -e "$src" ] || continue
        sync_wheel "$src" "onnxruntime"
    done
    for src in /opt/decord/*.whl; do
        [ -e "$src" ] || continue
        sync_wheel "$src" "decord"
    done
    for src in /opt/comfy-aimdo/comfy_aimdo-*.whl; do
        [ -e "$src" ] || continue
        sync_wheel "$src" "comfy-aimdo"
    done
    for src in /opt/sageattention/sageattention-*.whl; do
        [ -e "$src" ] || continue
        sync_wheel "$src" "sageattention"
    done
    # Install FlashAttention from pre-built wheel (built in Docker image for CUDA 13.0)
    echo "Installing flash-attn from pre-built wheel..."
    python -m pip install /opt/flash-attn/*.whl

    # Install decord from pre-built wheel (built in Docker image, no PyPI wheel for Python 3.12)
    echo "Installing decord from pre-built wheel..."
    python -m pip install /opt/decord/*.whl || true

    # Update ComfyUI repository if UPDATE_DEPS is true
    if [ "${UPDATE_DEPS}" = "true" ]; then
        echo "Updating ComfyUI repository..."
        (cd /workspace/ComfyUI && git pull)
    fi

    # Install ComfyUI requirements
    python -m pip install -r /workspace/ComfyUI/requirements.txt

    # Keep the upstream comfy-aimdo version from requirements.txt by default.
    # Older local wheels can lag behind ComfyUI's Python package layout.
    if [ "${FORCE_LOCAL_COMFY_AIMDO:-false}" = "true" ]; then
        if ls /opt/comfy-aimdo/comfy_aimdo-*.whl >/dev/null 2>&1; then
            echo "Installing comfy-aimdo from pre-built wheel..."
            python -m pip install --no-deps --force-reinstall /opt/comfy-aimdo/comfy_aimdo-*.whl
        else
            echo "WARNING: local comfy-aimdo wheel not found in /opt/comfy-aimdo"
        fi
    else
        echo "Keeping comfy-aimdo from ComfyUI requirements.txt"
    fi

    INSTALL_CUSTOM_NODES=true
    if [ -z "${COMFY_NODE_WHITELIST:-}" ] && \
        [ -z "${COMFY_NODE_BLACKLIST:-}" ] && \
        [ "${DISABLE_ALL_CUSTOM_NODES:-true}" = "true" ]; then
        INSTALL_CUSTOM_NODES=false
    fi

    if [ "${INSTALL_CUSTOM_NODES}" = "true" ]; then
        echo "Bootstrapping custom nodes from custom_nodes.txt"
        cd /workspace/ComfyUI/custom_nodes || exit
        while IFS= read -r repo || [ -n "$repo" ]; do
            [[ -z "$repo" || "$repo" =~ ^# ]] && continue
            dir=$(basename "$repo" .git)
            [ -d "$dir" ] || git clone "$repo"
            # Update existing custom node if UPDATE_DEPS is true, but only when the
            # pack is its own checkout. Most of these directories have no .git of
            # their own, and git discovery then walks up to /workspace/ComfyUI and
            # pulls ComfyUI core instead -- once per pack, on whatever branch the
            # submodule is pinned to. Delete such a directory to have the clone
            # above recreate it as a real checkout.
            if [ "${UPDATE_DEPS}" = "true" ] && [ -d "$dir" ]; then
                if [ -e "$dir/.git" ]; then
                    echo "Updating custom node: $dir"
                    git -C "$dir" pull
                else
                    echo "WARNING: ${dir} has no .git of its own, skipping update; remove the directory to re-clone it" >&2
                fi
            fi
            [ -f "$dir/requirements.txt" ] && python -m pip install -r "$dir/requirements.txt"
        done < /workspace/ComfyUI/custom_nodes/custom_nodes.txt
        # The template pack is committed, not cloned, so it is not in custom_nodes.txt.
        [ -f ComfyUI-DGX-Spark-Templates/requirements.txt ] && \
            python -m pip install -r ComfyUI-DGX-Spark-Templates/requirements.txt
        cd /workspace || exit
    else
        echo "Skipping custom node clone/install because DISABLE_ALL_CUSTOM_NODES=true"
    fi

    # Defer ONNX runtime finalization until every base and custom-node dependency
    # has finished installing. Some dependency resolution paths reintroduce the
    # CPU-only `onnxruntime` package, so the last word needs to be the CUDA wheel.
    if ls /opt/onnxruntime/onnxruntime_gpu-*.whl >/dev/null 2>&1; then
        echo "Finalizing onnxruntime-gpu after dependency resolution..."
        python -m pip uninstall -y onnxruntime >/dev/null 2>&1 || true
        python -m pip install --no-deps --force-reinstall /opt/onnxruntime/onnxruntime_gpu-*.whl
    else
        echo "WARNING: onnxruntime-gpu wheel not found in /opt/onnxruntime"
    fi

    # GLSL nodes recommend the optional acceleration extension when available.
    echo "Installing PyOpenGL-accelerate..."
    python -m pip install PyOpenGL-accelerate || true

    apply_comfyui_patches
    apply_custom_node_patches
    bootstrap_asset_profiles

    # What the FAB profile cannot fetch (FAB's source by git, a file out of MHR's zip, one out of SPIN's tar):
    # fetched here, since serve has no internet. Nothing happens when the profile's weights are not there.
    python /workspace/ComfyUI/custom_nodes/ComfyUI-DGX-Spark-Templates/fab_fetch.py /workspace/ComfyUI/models || \
        echo "WARNING: FAB's source, MHR model or J_regressor could not be fetched; FAB Body Pose stops on first use" >&2

    # Serve cannot write .pyc files.
    echo "Compiling ComfyUI and the node packs..."
    python -m compileall -q -j 0 /workspace/ComfyUI /workspace/ComfyUI/custom_nodes >/dev/null 2>&1 || true

    # Serve (uid $SERVE_UID) reads only world-readable files; pip, git and Hugging Face leave some 0600.
    echo "Making code, venv and models readable to the serving uid..."
    for dir in "$VENV_PATH" /workspace/ComfyUI /workspace/ComfyUI/models /workspace/cache/huggingface; do
        [ -d "$dir" ] || continue
        find "$dir" -xdev -user "$(id -u)" \( -type d ! -perm -o=rx -o -type f ! -perm -o=r \) \
            -exec chmod a+rX {} + 2>/dev/null || true
    done
    # custom_nodes is a separate mount: -xdev above stops at it.
    find /workspace/ComfyUI/custom_nodes -user "$(id -u)" \
        \( -type d ! -perm -o=rx -o -type f ! -perm -o=r \) -exec chmod a+rX {} + 2>/dev/null || true

    echo "Setup done. Start or restart the serving containers: docker compose up -d"
}

# ----------------------------------------------------------------------------- folders

folders() {
    # Sample inputs the setup downloaded for the selected profiles: the setup writes them into the checkout's
    # ComfyUI/input (it cannot write the server's input folder, which belongs to the serving uid), and they are
    # copied over here; a file already there, such as one a user uploaded, is never replaced.
    if [ -d /samples ] && [ -d /prepare/input ]; then
        cp -Rn /samples/. /prepare/input/ || exit 1
        echo "folders: sample inputs copied to input (none replaced)"
    fi

    # Folders under /prepare (input, output, user, cast) to the serving uid; only files not yet its own.
    for dir in /prepare/*; do
        [ -d "$dir" ] || continue
        find "$dir" -xdev ! -uid "$SERVE_UID" -exec chown -h "$SERVE_UID:$SERVE_UID" {} + || exit 1
        echo "folders: $(basename "$dir") belongs to uid $SERVE_UID"
    done

    # /cache/<container>: compiled code (Triton, Inductor, Numba, CUDA). Cleared once older than
    # CACHE_MAX_AGE_DAYS (0: never).
    max_age="${CACHE_MAX_AGE_DAYS:-14}"
    for name in ${COMFY_CACHE_NAMES:-}; do
        cache="/cache/$name"
        stamp="$cache/.created"
        if [ -d "$cache" ] && [ "$max_age" -gt 0 ] && [ -f "$stamp" ] && \
            [ -n "$(find "$stamp" -mtime +"$max_age")" ]; then
            echo "folders: clearing the caches of $name (older than $max_age days)"
            rm -rf "${cache:?}"
        fi
        mkdir -p "$cache"
        [ -f "$stamp" ] || touch "$stamp"
        find "$cache" -xdev ! -uid "$SERVE_UID" -exec chown -h "$SERVE_UID:$SERVE_UID" {} + || exit 1
        chmod 0700 "$cache"
    done
}

# ----------------------------------------------------------------------------- serve

serve() {
    if [ ! -f "$VENV_PATH/bin/activate" ]; then
        echo "ERROR: no venv in $VENV_PATH. Run the setup first:" >&2
        echo "  docker compose --profile setup run --rm comfy-setup" >&2
        exit 1
    fi
    source "$VENV_PATH/bin/activate"

    for dir in \
        /workspace/ComfyUI/input \
        /workspace/ComfyUI/output \
        /workspace/ComfyUI/user \
        "$COMFY_CACHE_DIR"; do
        require_writable_dir "$dir"
    done
    mkdir -p /workspace/ComfyUI/input/3d \
        "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR" "$NUMBA_CACHE_DIR" "$CUDA_CACHE_PATH" \
        "$YOLO_CONFIG_DIR"

    configure_custom_node_example_workflows

    COMFY_ARGS=(
      --listen 0.0.0.0
      --port "${COMFY_PORT:-8188}"
      --max-upload-size "${COMFY_MAX_UPLOAD_MB:-8192}"
      --temp-directory /tmp/comfy
      # Partner nodes call paid internet services.
      --disable-partner-nodes
    )

    # Optional extra args for ComfyUI (provided via docker-compose env).
    if [ -n "${COMFY_CMDLINE_EXTRA:-}" ]; then
        read -r -a EXTRA_ARGS <<< "${COMFY_CMDLINE_EXTRA}"
        COMFY_ARGS+=("${EXTRA_ARGS[@]}")
    fi

    # Without the SageAttention wheel, drop the flag.
    if [[ " ${COMFY_ARGS[*]} " == *" --use-sage-attention "* ]] && \
        ! python -c "import sageattention" >/dev/null 2>&1; then
        echo "WARNING: SageAttention is not installed (run the setup); continuing without --use-sage-attention" >&2
        filtered=()
        for arg in "${COMFY_ARGS[@]}"; do
            [ "$arg" = "--use-sage-attention" ] || filtered+=("$arg")
        done
        COMFY_ARGS=("${filtered[@]}")
    fi

    # Packs serve leaves out. Default ComfyUI-Manager: it installs packs from the internet.
    IFS=',' read -ra SKIP_NODES <<< "${COMFY_SERVE_SKIP_NODES-ComfyUI-Manager}"

    # Debug mode for custom node bisection:
    # - If COMFY_NODE_WHITELIST is set (comma-separated), load only these nodes.
    # - Else, with COMFY_NODE_BLACKLIST set or DISABLE_ALL_CUSTOM_NODES=false, load every node
    #   dir except the blacklisted and the skipped packs.
    # - Else (DISABLE_ALL_CUSTOM_NODES unset or true) keep custom nodes disabled.
    if [ -n "${COMFY_NODE_WHITELIST:-}" ]; then
        COMFY_ARGS+=(--disable-all-custom-nodes)
        IFS=',' read -ra NODE_LIST <<< "${COMFY_NODE_WHITELIST}"
        WHITELIST_NODES=()
        for node in "${NODE_LIST[@]}"; do
            node_trimmed="$(echo "$node" | xargs)"
            [ -n "$node_trimmed" ] && WHITELIST_NODES+=("$node_trimmed")
        done
        warn_unknown_node_names COMFY_NODE_WHITELIST "${WHITELIST_NODES[@]}"
        [ "${#WHITELIST_NODES[@]}" -gt 0 ] && COMFY_ARGS+=(--whitelist-custom-nodes "${WHITELIST_NODES[@]}")
    elif [ -z "${COMFY_NODE_BLACKLIST:-}" ] && [ "${DISABLE_ALL_CUSTOM_NODES:-true}" = "true" ]; then
        COMFY_ARGS+=(--disable-all-custom-nodes)
    else
        COMFY_ARGS+=(--disable-all-custom-nodes)

        # Build a hash-set once; membership checks are O(1) per node.
        IFS=',' read -ra BLACKLIST_NODES <<< "${COMFY_NODE_BLACKLIST:-}"
        declare -A BLACKLIST_SET=()
        BLACKLIST_REQUESTED=()
        for raw in "${BLACKLIST_NODES[@]}"; do
            node_trimmed="${raw#"${raw%%[![:space:]]*}"}"
            node_trimmed="${node_trimmed%"${node_trimmed##*[![:space:]]}"}"
            if [ -n "$node_trimmed" ]; then
                BLACKLIST_SET["$node_trimmed"]=1
                BLACKLIST_REQUESTED+=("$node_trimmed")
            fi
        done
        warn_unknown_node_names COMFY_NODE_BLACKLIST "${BLACKLIST_REQUESTED[@]}"
        for node in "${SKIP_NODES[@]}"; do
            [ -n "$node" ] && BLACKLIST_SET["$node"]=1
        done

        WHITELIST_NODES=()
        for node_path in /workspace/ComfyUI/custom_nodes/*; do
            # Folders and single-file nodes (websocket_image_save.py).
            [ -d "$node_path" ] || [[ "$node_path" == *.py ]] || continue
            node_name="$(basename "$node_path")"
            [ "$node_name" = "__pycache__" ] && continue
            [ -n "${BLACKLIST_SET[$node_name]:-}" ] && continue
            WHITELIST_NODES+=("$node_name")
        done
        [ "${#WHITELIST_NODES[@]}" -gt 0 ] && COMFY_ARGS+=(--whitelist-custom-nodes "${WHITELIST_NODES[@]}")
    fi

    # Ultralytics, which two node packs depend on, reports usage unless its settings
    # file says otherwise; unlike the libraries docker-compose.yml switches off by
    # environment variable, it has no variable for this. Settings file in the cache folder.
    python - <<'PY' || echo "WARNING: could not switch off Ultralytics usage reporting"
import json, os
path = os.path.join(os.environ.get("YOLO_CONFIG_DIR", ""), "Ultralytics", "settings.json")
if os.path.exists(path):
    with open(path) as handle:
        settings = json.load(handle)
    if settings.get("sync", True):
        settings["sync"] = False
        with open(path, "w") as handle:
            json.dump(settings, handle, indent=2)
else:
    try:
        from ultralytics.utils import SETTINGS
    except ImportError:
        raise SystemExit(0)
    SETTINGS.update(sync=False)
PY

    # Reclaim the cached model after an idle spell. ComfyUI holds the last model
    # resident, which on a Spark is host memory everything else needs. Backgrounded
    # here so it dies with the container.
    IDLE_UNLOAD_HELPER="${COMFY_IDLE_UNLOAD_HELPER:-/usr/local/bin/comfy_idle_unload.py}"
    if [ -x "$IDLE_UNLOAD_HELPER" ]; then
        python "$IDLE_UNLOAD_HELPER" &
    fi

    exec python /workspace/ComfyUI/main.py "${COMFY_ARGS[@]}"
}

case "${1:-serve}" in
    setup) setup ;;
    folders) folders ;;
    serve) serve ;;
    *)
        echo "ERROR: unknown mode '$1' (setup, folders or serve)" >&2
        exit 2
        ;;
esac
