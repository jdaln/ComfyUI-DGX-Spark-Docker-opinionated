# Security

Container settings, users, caches and logs.

## Services

| Service | Container | Does | Runs |
|---|---|---|---|
| `comfy-setup` | one-off | Installs packages and node packs, applies patches, downloads models. | `docker compose --profile setup run --rm comfy-setup`, before the first start and after updates |
| `comfy-folders` | one-off | Gives input, output, user and the caches to uid 65532. Clears caches older than `CACHE_MAX_AGE_DAYS`. | Before every `docker compose up` |
| `comfy` | `comfyui` | ComfyUI. | Always |
| `gateway` | `comfyui-gateway` | nginx in front of ComfyUI. Only container with published ports. | Always |

`comfy2` (`comfyui-2`, port 8189) in `docker-compose.override.yml.example` is `comfy` with its own user
data and caches.

### ComfyUI

| Setting | Effect |
|---|---|
| `user: "65532:65532"` | No account on the host. |
| `cap_drop: [ALL]` | No Linux capabilities. |
| `no-new-privileges:true` | setuid programs gain nothing. |
| `read_only: true` | Read-only root filesystem. |
| `/tmp` in RAM, `noexec` | Scratch and previews (temp folder) stay off the disk and cannot run. |
| `HOME` in RAM | Small library caches. |
| `networks: [comfy_internal]` | No route out (`internal: true`). Only the gateway shares the network. |
| `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` | No downloads at run time. |
| venv, `ComfyUI/`, `custom_nodes/`, models `:ro` | Code, packages and weights cannot be changed. |
| No `HF_TOKEN` | ComfyUI gets only the `.env` settings it needs. |
| `--disable-partner-nodes` | No paid API nodes. |
| ComfyUI-Manager not loaded | It installs packs from the internet. `COMFY_SERVE_SKIP_NODES` lists the skipped packs. |
| Log driver `none` | No logs on disk ([Logs](#logs)). |

`scripts/smoke/validate_compose.sh` checks these in CI. It also fails when two containers share a cache
folder, or when `entrypoint.sh serve` installs or downloads. Put temporary changes in an uncommitted
override ([below](#relaxing-a-container)).

### Gateway

| Setting | Effect |
|---|---|
| `nginx:1.31-alpine@sha256:…` | Pinned by digest. |
| `user: "65533:65533"` | No account on the host. Starts as that uid, no capability needed. |
| `cap_drop: [ALL]`, `no-new-privileges`, `read_only` | Pid file, config and temp in RAM. |
| `COMFY_HOST_BIND` | Default `127.0.0.1`. |
| `COMFY_GATEWAY_HOSTS` | Allowed Host names, default `localhost 127.0.0.1 host.docker.internal`. Other names get 421, which stops DNS rebinding. Add the machine's name or LAN address when `COMFY_HOST_BIND` opens the port. |
| `proxy_request_buffering off`, no size limit | Uploads stream through. ComfyUI enforces `COMFY_MAX_UPLOAD_MB` (default 8192). |
| No access log | Errors only, to the container output. |

### Setup and folders

`comfy-setup` is the only service with internet and the only one that writes code and models. It runs as
`UID`/`GID` from `.env`, without capabilities, with `no-new-privileges`, and gets `.env` (`HF_TOKEN`). At
the end it compiles the Python code, as ComfyUI cannot write `.pyc` files, and makes code, venv and models
readable to uid 65532.

`comfy-folders` runs as root with `CHOWN`, `DAC_OVERRIDE` and `FOWNER` only, no network, read-only root.
It sees the folders mounted under `/prepare` and `./cache`, and changes only files not yet owned by 65532.

## Users

| Container | Runs as | Why |
|---|---|---|
| `comfyui`, `comfyui-2` | uid 65532 | No account on the host. |
| `comfyui-gateway` | uid 65533 | No account on the host. |
| `comfy-setup` | your uid | Installed code and models are yours, read-only to ComfyUI. |
| `comfy-folders` | root, `CHOWN`, `DAC_OVERRIDE`, `FOWNER` | Changes owners. No network. |

Without user-namespace remapping a container uid is the same uid on the host, so the long-running
containers use uids with no host account.

### Your files

A video saved from one you uploaded carries none of your phone's or camera's tags (where and with what it was
filmed, and when): ComfyUI copies them by default, and a patch here stops that (see
[maintenance.md](maintenance.md#patches)).

Input, output and user data belong to uid 65532. You can read them. To remove them or copy them out as
yours:

```bash
scripts/tools/comfy_files.sh rm output/video/old_00001.mp4
scripts/tools/comfy_files.sh take output/audio ~/Music/comfy
```

### User-namespace remapping

`userns-remap` in the Docker daemon maps every container's uids to an unprivileged range. It changes every
container on the host and adds little here. With it, uid 65532 becomes the range start plus 65532 (e.g.
165532); run `comfy-folders` again. Untested.

## Caches

Each ComfyUI container has `./cache/<container>/`, owned by uid 65532, for compiled code: Triton, Inductor,
Numba and the CUDA cache. `comfy-folders` clears it before a start once it is older than
`CACHE_MAX_AGE_DAYS` (default 14, `0` never), so a planted entry does not stay. To clear it now:

```bash
docker compose stop comfy
docker run --rm --network none --cap-drop ALL --cap-add DAC_OVERRIDE \
  --security-opt no-new-privileges -v "$PWD/cache:/cache" --entrypoint rm \
  comfyui-dgx-spark-docker-opinionated-comfy -rf /cache/comfyui
docker compose up -d
```

The first runs after that are slower.

## Logs

No logs on disk: the log driver is `none` unless `DOCKER_LOG_DRIVER` is set, and ComfyUI writes no log
file. While building or testing, set `DOCKER_LOG_DRIVER=local` in `.env` and recreate the containers;
`docker logs comfyui` then works.

## Relaxing a container

Use an override file under `tmp/`. Do not commit it.

```yaml
# tmp/comfy-override.yml
services:
  comfy:
    networks: !override [comfy_internal, comfy_edge]   # a route out
    environment:
      HF_HUB_OFFLINE: "0"
      TRANSFORMERS_OFFLINE: "0"
```

```bash
# Apply (add -f docker-compose.override.yml if you use one)
docker compose -f docker-compose.yml -f docker-compose.override.yml -f tmp/comfy-override.yml \
  up -d --no-deps --force-recreate comfy
# Back to the committed state
docker compose up -d --force-recreate comfy
```

A node that downloads its own weights at first use fails offline. Give the file a profile group so the
setup fetches it (skills/comfyui-workflow-integrate).
