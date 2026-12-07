# Configuration

Everything is driven by `.env` in the repo root; copy `.env.example` to `.env`
before the first start. `docker compose` reads it to fill in
`docker-compose.yml`. The setup (`comfy-setup`) gets the whole file; ComfyUI
gets only the settings `docker-compose.yml` names, so not `HF_TOKEN`.

After editing `.env`, run `docker compose up -d`. That recreates the containers
with the new values. `docker compose restart` keeps the environment baked into
the existing container and is a common source of "my change did nothing".

A change to what gets installed or downloaded (`COMFY_ASSET_PROFILES`,
`UPDATE_DEPS`, the custom node lists) needs the setup first:

```bash
docker compose --profile setup run --rm comfy-setup
docker compose up -d
```

## Environment variables

| Variable | What it does | Default |
| --- | --- | --- |
| `UID` | User id the setup runs as, so what it installs and downloads is yours. Set to `id -u`. ComfyUI itself runs as uid 65532. | `1000` |
| `GID` | Group id the setup runs as. Set to `id -g`. | `1000` |
| `COMFY_PORT` | Host port the gateway publishes ComfyUI on. ComfyUI listens on 8188 inside. | `8188` |
| `COMFY_HOST_BIND` | Host address the gateway publishes the port on. `0.0.0.0` exposes it on the network; add the name you browse to to `COMFY_GATEWAY_HOSTS` too. | `127.0.0.1` |
| `COMFY_GATEWAY_HOSTS` | Host names and addresses the gateway answers, space-separated. Any other Host gets 421. | `localhost 127.0.0.1 host.docker.internal` |
| `COMFY_MAX_UPLOAD_MB` | ComfyUI's upload limit, in MB. ComfyUI's own default is 100. | `8192` |
| `COMFY_SHM_SIZE` | Size of the container's private `/dev/shm`. | `16g` |
| `COMFY_TMP_SIZE` | Size of ComfyUI's `/tmp`, which is in RAM: scratch files and previews. | `16g` |
| `DOCKER_LOG_DRIVER` | Docker log driver of every container. `none` keeps no logs; set `local` while building or testing to get `docker logs`, then recreate. | `none` |
| `CACHE_MAX_AGE_DAYS` | Before a start, clear a container's compiled-code caches in `./cache/<container>/` once they are older than this. `0` keeps them. | `14` |
| `COMFY_SERVE_SKIP_NODES` | Node directories ComfyUI leaves out when it loads every pack but the blacklisted ones, comma-separated. Manager installs packs from the internet. | `ComfyUI-Manager` |
| `COMFY_CMDLINE_EXTRA` | Extra arguments appended to `main.py`. | `--bf16-unet --bf16-vae --bf16-text-enc --use-sage-attention` |
| `COMFY_IDLE_UNLOAD_MINUTES` | Unload cached models after this many minutes with no activity. `0` disables. | `60` |
| `COMFY_IDLE_UNLOAD_POLL_SECONDS` | How often the idle watcher checks. | `60` |
| `COMFY_CPU_PURGE_IDLE_SECONDS` | Seconds the queue must stay empty before the templates pack hands the CPU memory PyTorch has freed back to the system. `0` turns it off. See [troubleshooting.md](troubleshooting.md#memory-stays-used-after-a-run). | `60` |
| `MIMALLOC_PURGE_DELAY` | Set under `services.comfy.environment` in `docker-compose.override.yml`, not in `.env`. `0` makes PyTorch's CPU allocator return freed memory on every free rather than after the idle wait above; heavy workflows run up to 20% slower. | unset |
| `UPDATE_DEPS` | `git pull` ComfyUI and every custom node on each setup run. | `false`, set to `true` in `.env.example` |
| `COMFY_ASSET_PROFILES` | Comma-separated asset profiles the setup downloads. See [models.md](models.md). | empty |
| `HF_TOKEN` | Hugging Face token, required for gated models. Only the setup gets it. | empty |
| `DISABLE_ALL_CUSTOM_NODES` | Load no custom nodes, when neither list below is set. | `true`, set to `false` in `.env.example` |
| `COMFY_NODE_WHITELIST` | Load only these custom node directories. | empty |
| `COMFY_NODE_BLACKLIST` | Load every custom node directory except these. | empty |
| `COMFY_CUSTOM_NODE_MODULES_ALLOWLIST` | Gate for third-party example workflows. Any value other than `false`, `0`, `no`, `off` or empty means on. | `true` |
| `COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST` | Node directories whose example workflows stay visible and get their assets downloaded. | `ComfyUI-WanVideoWrapper,ComfyUI-KJNodes,ComfyUI-WanAnimatePreprocess,ComfyUI-qwenmultiangle,ComfyUI-DGX-Spark-Templates,ComfyUI-MiniMaxH3-Easy` |
| `COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_CATEGORIES` | JSON file that groups example workflows by type in the template browser. Empty lists them by node directory. | `/workspace/ComfyUI/custom_nodes/ComfyUI-DGX-Spark-Templates/template_categories.json` |
| `COMFY_ASSET_MANIFEST_PATH` | Path to the profile manifest inside the container. | `/workspace/asset-profiles.json` |
| `WAN_PREPROCESS_VITPOSE_URL` | Override the download URL for `vitpose-l-wholebody.onnx`. | built in |
| `WAN_PREPROCESS_YOLO_URL` | Override the download URL for `yolov10m.onnx`. | built in |
| `FORCE_LOCAL_COMFY_AIMDO` | Install the committed `comfy-aimdo` wheel instead of the version in ComfyUI's `requirements.txt`. Older local wheels lag behind ComfyUI's package layout. | `false` |

`UPDATE_DEPS` updates ComfyUI and the node packs the setup cloned. It does not
update this repo; pull that yourself with `git pull`.

### Usage reporting

Nothing in the stack reports usage. `docker-compose.yml` sets these for every
ComfyUI instance, not through `.env`:

| Variable | Switches off |
| --- | --- |
| `DO_NOT_TRACK=1`, `HF_HUB_DISABLE_TELEMETRY=1` | telemetry of huggingface_hub, transformers and diffusers |
| `GRADIO_ANALYTICS_ENABLED=False` | Gradio's analytics; a speech recognition pack imports Gradio |
| `NO_ALBUMENTATIONS_UPDATE=1` | Albumentations' version check against PyPI at import |

Ultralytics, which ComfyUI-AdvancedLivePortrait and ComfyUI-RMBG need, has no
variable for this: `entrypoint.sh` sets `sync` to `false` in its settings file,
in the container's cache folder (`./cache/comfyui/ultralytics`), on every start.
The ComfyUI frontend contacts only the local server; its analytics code runs
only in Comfy's cloud service.

## Volumes

The setup writes code, packages and models; ComfyUI reads them. `ro` means
mounted read-only, `-` not mounted.

| Container path | Host path | What it holds | Setup | ComfyUI |
| --- | --- | --- | --- | --- |
| `/workspace/venv` | `./venv` | Python virtual environment | rw | ro |
| `/workspace/pip_cache` | `./pip_cache` | pip cache | rw | - |
| `/workspace/cache/huggingface` | `./hf_cache` | Hugging Face cache | rw | ro |
| `/workspace/cache/ultralytics` | `./ultralytics_cache` | YOLO cache | rw | - |
| `/workspace/ComfyUI` | `./ComfyUI` | ComfyUI source, the submodule | rw | ro |
| `/workspace/ComfyUI/custom_nodes` | `./custom_nodes` | cloned custom node packs | rw | ro |
| `/workspace/SelfBuiltWheels` | `./SelfBuiltWheels` | wheels the setup copies out of the image | rw | - |
| `/workspace/cache/serve` | `./cache/comfyui` | compiled-code caches (Triton, Inductor, Numba, CUDA) | - | rw |
| `/workspace/scripts/smoke` | `./scripts/smoke` | the smoke harness, for `docker exec` | - | ro |
| `/workspace/ComfyUI/models` | `../ComfyData/models` | models | rw | ro |
| `/workspace/ComfyUI/user` | `../ComfyData/user` | saved workflows and settings | - | rw |
| `/workspace/ComfyUI/input` | `../ComfyData/input` | input files | - | rw |
| `/workspace/ComfyUI/output` | `../ComfyData/output` | generated files | - | rw |

The last four sit one level above the repository on purpose. Models and outputs
are expensive to regenerate and must survive a `git clean -xfd` in the checkout.
Keep them outside.

Input, output and user belong to uid 65532, which ComfyUI runs as;
`comfy-folders` hands them over before every start. You can read them. To
remove them, or copy them out as yours, use `scripts/tools/comfy_files.sh`
(see [security.md](security.md#your-files)).

Everything under the repo itself is disposable. To reset the Python environment:

```bash
docker compose down
rm -rf venv/* pip_cache/*
docker compose --profile setup run --rm comfy-setup
docker compose up -d
```

## Apps repository

`apps/` is gitignored so that it can hold a separate repository of ComfyUI
apps. `docker-compose.override.yml.example` mounts its `workflows/` folder into
the container:

```bash
git clone <your apps repo> apps   # or: mkdir -p apps/workflows
cp docker-compose.override.yml.example docker-compose.override.yml
docker compose up -d
```

`docker compose` merges `docker-compose.override.yml` into the main file on its
own, and the override is gitignored too. The folder shows up as `apps` in
ComfyUI's workflow browser. It is mounted read-only, so a save from the UI
fails instead of changing the repository; edit the apps in the repository
itself. Their models still come from the profiles in `.env`.

## Custom nodes

The list of repositories to clone lives in
[`custom_nodes/custom_nodes.txt`](../custom_nodes/custom_nodes.txt), one git URL
per line. Add a line to install a pack on the next setup run. Comment it out with
`#` to stop cloning it; the directory that is already there is not deleted.

Which of the cloned packs actually load is decided by three variables, in this
order:

| Priority | Variable | Effect |
| --- | --- | --- |
| 1 | `COMFY_NODE_WHITELIST` | only the listed directories load |
| 2 | `COMFY_NODE_BLACKLIST` | every directory except the listed ones loads |
| 3 | `DISABLE_ALL_CUSTOM_NODES=true` | nothing loads |

Names are matched exactly against directory names under `custom_nodes/`, not
against repository or package names. `ls custom_nodes/` is the authoritative
list. A name that matches no directory has no effect; startup warns about it.

```dotenv
DISABLE_ALL_CUSTOM_NODES=false
COMFY_NODE_BLACKLIST=ComfyUI-SAM3-DGX-Spark
```

Use the blacklist to bisect a pack that breaks a workflow. See
[troubleshooting.md](troubleshooting.md).

## Third-party example workflows

Custom node packs ship their own example workflows. Showing all of them clutters
the template browser and, because the setup downloads the assets those
examples reference, costs disk.

- `COMFY_CUSTOM_NODE_MODULES_ALLOWLIST` turns the filtering on and off. It is a
  gate, not a list.
- `COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST` is the list of node directory
  names that stay visible. The default is six packs, including this repo's own
  `ComfyUI-DGX-Spark-Templates`.

Narrow the set:

```dotenv
COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST=ComfyUI-WanVideoWrapper,ComfyUI-KJNodes
```

Hide every third-party example workflow:

```dotenv
COMFY_CUSTOM_NODE_MODULES_ALLOWLIST=false
```

The template browser lists example workflows under Extensions.
`COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_CATEGORIES` names a JSON file that
regroups them by type. The default, `template_categories.json` in
`ComfyUI-DGX-Spark-Templates`, maps each category to the node directories and
workflow names it holds; the same pack's `locales/en/main.json` gives each
category its label. A workflow no category names stays under its node
directory. The server reads the file on every page load, so an edit shows
after a reload. Set it empty to list everything by node directory:

```dotenv
COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_CATEGORIES=
```

The grouping is a change in the `dgx-state` fork, not a startup patch, so
upstream ComfyUI ignores the variable and lists workflows by node directory.

Upstream ComfyUI does not read either variable. The setup applies
`patches/comfyui/custom-node-example-workflow-gating.patch` to the mounted
checkout to add the behaviour. If that patch stops applying, every
installed pack's example workflows become visible again and asset bootstrap
still works. See [maintenance.md](maintenance.md).
