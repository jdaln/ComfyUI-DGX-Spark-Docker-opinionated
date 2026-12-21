# Maintenance

## PyTorch pin

The runtime target is set in two places and both must agree:

| Where | What |
| --- | --- |
| `constraints.txt` | `torch==2.10.0+cu130`, `torchvision==0.25.0+cu130`, `torchaudio==2.10.0+cu130` |
| `entrypoint.sh` | the setup installs from `https://download.pytorch.org/whl/cu130` on every run |

`constraints.txt` is mounted read-only and exported as `PIP_CONSTRAINT`, so it
also holds every custom node's dependency resolution to the same torch build.
Change the version in both files, then rebuild the ABI-sensitive wheels below.

`constraints.txt` also holds `protobuf<5`. mediapipe 0.10 (comfyui_controlnet_aux)
needs protobuf 4 and ComfyUI-RMBG below 6, while the newest Google client
libraries of ComfyUI_Fill-Nodes need 5.29 or later. Each node pack's
requirements are installed on their own, so without the pin every setup run upgraded
protobuf to 7 and then downgraded it again. With it pip keeps google-api-core at
2.30.x, which accepts protobuf 4. Drop the pin once mediapipe accepts protobuf 5.

A torch bump also needs a look at `cpu_memory.py` in the templates pack. It
calls mimalloc inside `libc10.so` through the library's symbol table, which a
new build can change. The startup log (`docker logs comfyui`, with
`DOCKER_LOG_DRIVER=local`) must still read `cpu-purge: mimalloc <version> found`; `disabled` means the build dropped mimalloc or its symbols,
and freed CPU memory then stays until a restart. Check it with one HeartMuLa
run: a minute after it ends, the server's `RssAnon` should be back near 2 GiB.
Once PyTorch ships an API that releases allocator memory
([#192078](https://github.com/pytorch/pytorch/pull/192078)), the module should
call that instead.

## Wheels

The image needs five wheels that have no upstream build for CUDA 13.0 on Python
3.12 and arm64:

| Wheel | Built where | Installed |
| --- | --- | --- |
| flash-attn, flash-attn 3 | `DGX-Spark-WheelsBuilder`, or from source in `Dockerfile` | every setup run |
| onnxruntime-gpu | same | after custom node dependencies, so nothing reinstalls the CPU build over it |
| SageAttention | same | every setup run; ComfyUI starts without `--use-sage-attention` when it is missing |
| decord | built in `Dockerfile` from a fork with FFmpeg 7 fixes | every setup run |
| comfy-aimdo | committed under `SelfBuiltWheels/` | only when `FORCE_LOCAL_COMFY_AIMDO=true` |

`Dockerfile` copies `DGX-Spark-WheelsBuilder/Wheels/` into the image and prefers
those files. It validates each candidate wheel and falls back to building from
source only when none is usable. A clone without `git-lfs` gets LFS pointers
instead of wheels, which triggers that fallback and adds well over half an hour
to the build.

The setup also copies whatever it installed into `SelfBuiltWheels/` on the
host, so you always have the artifacts a working container was built from. A
wheel already there under the same name, such as a committed one, is left as it
is; a different build of it goes to `SelfBuiltWheels/from-image/`, which git
ignores.

Rebuild after a torch bump or any major dependency change:

```bash
./DGX-Spark-WheelsBuilder/export_wheels.sh   # writes DGX-Spark-WheelsBuilder/Wheels/
docker compose build --no-cache comfy        # also rebuilds decord, which lives in the image
docker compose --profile setup run --rm comfy-setup
docker compose up -d
```

`export_wheels.sh` needs Docker `buildx`. Override the image tag with
`IMAGE_TAG=my-tag ./DGX-Spark-WheelsBuilder/export_wheels.sh`. See
[`DGX-Spark-WheelsBuilder/README.md`](../DGX-Spark-WheelsBuilder/README.md).

Commit refreshed wheels through git-lfs; `.gitattributes` already routes
`*.whl` there.

## NeMo-Speech.cpp

`Dockerfile` builds the `nemo-speech` CLI into `/opt/nemo-speech/` for the
Nemotron Speech to Text node: NVIDIA/NeMo-Speech.cpp at commit
`e790e463b2913cff9f989a3df224c587f14b4c5c` (`NEMO_SPEECH_REF`), preset
`cuda-asr` with `NEMO_SPEECH_BUILD_SPEECHLM=ON`, SentencePiece built static by
upstream's script. It adds about 4 minutes to the build. To move the pin, change
`NEMO_SPEECH_REF`, rebuild and run the `nemotron-3.5-transcribe` lane. The GGUF
files are AtomicChat's conversion, pinned to a revision in `asset-profiles.json`;
a new runtime can need newer files, so move both together.

## Patches

The setup applies every patch in `patches/` on each run. A patch whose content
is already present is skipped. A patch that no longer fits prints a warning and
is skipped, costing only its own feature, never the setup.

| Patch | Target | What it adds |
| --- | --- | --- |
| `comfyui/custom-node-example-workflow-gating.patch` | `app/custom_node_manager.py` | reads `COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST`. Without it every installed pack's examples are visible |
| `comfyui/ltx-blueprint-profile-alignment.patch` | `blueprints/*.json` | points the LTX blueprints at the filenames the `ltx-*` profiles download |
| `comfyui/bundled-template-smoke-harness.patch` | `tests/inference/` | the coverage manifest and API smoke graphs used by [verifying.md](verifying.md) |
| `comfyui/no-camera-tags-in-saved-videos.patch` | `comfy_api/latest/_input_impl/video_types.py` | Save Video and every other save of a loaded video keep only ComfyUI's own tags (prompt, workflow), not a phone's location, make, model or filming time. `scripts/smoke/test_video_tags.py` checks it |
| `custom_nodes/wananimate-detection-onnx-extension.patch` | `ComfyUI-WanAnimatePreprocess/nodes.py` | makes the detection ONNX models selectable |

Node packs are re-cloned on a fresh machine, so a fix that is not carried as a
patch here is lost. Send the fix upstream as well; delete the patch once it
lands and the pack is pulled.

## ComfyUI submodule

The submodule tracks `jdaln/ComfyUI` branch `dgx-state`: upstream v0.46.2
(2026-11-20) with the DGX commits rebased on top. It is
a fork rather than upstream because the branch carries changes ahead of a
release:

- The template browser: example workflows gated by
  `COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST` and grouped by type through
  `COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_CATEGORIES`.
- Blueprint overrides for this repo's profiles, the bundled-template smoke
  harness, two fixes to the Ideogram 4 blueprint, and one to the LTX 2.0 Depth
  to Video blueprint's wiring.
- [PR #14804](https://github.com/Comfy-Org/ComfyUI/pull/14804), an upstream fix
  that is not merged yet, which lets `LTXVAudioVAEEncode` run under
  `--bf16-vae`. At the next rebase, drop it if upstream has merged it or fixed
  the bug another way.
- Float casts in the texture bake and the GLB export, so the Pixal3D templates
  run under `--bf16-vae`. Upstream has no fix for either yet.

```bash
cd ComfyUI
git fetch origin dgx-state
git checkout dgx-state && git pull
cd ..
git add ComfyUI && git commit -m "core: bump comfyui"
```

After a bump:

1. `python3 scripts/smoke/validate_manifest.py`. It harvests every node id the
   pinned checkout registers, so a node that moved or was renamed shows up here.
   It also fails when a blueprint changed under one of the templates that wrap
   it; rebuild them with `python3 scripts/build_blueprint_templates.py` and
   re-run their lanes.
2. `docker compose build --no-cache comfy`, then
   `docker compose --profile setup run --rm comfy-setup` and read its output for
   patches that no longer apply. Set `DOCKER_LOG_DRIVER=local` in `.env`,
   `docker compose up -d`, and read `docker logs comfyui` for custom nodes that
   fail to import and for the `cpu-purge:` line described under
   [PyTorch pin](#pytorch-pin).
3. Re-run the lanes for the profiles you use. `scripts/smoke/sweep.sh` runs
   them unattended, one at a time. See [verifying.md](verifying.md).

Expect patch warnings when the branch already contains a patch's content. The
patches target the older pin so a fresh clone still gets the behaviour.

## Resetting

Rebuild the Python environment, keeping models:

```bash
docker compose down
rm -rf venv/* pip_cache/*
docker compose --profile setup run --rm comfy-setup
docker compose up -d
```

Clear the download caches:

```bash
rm -rf hf_cache/* ultralytics_cache/*
```

The compiled-code caches in `./cache/<container>/` belong to uid 65532 and are
cleared on their own once older than `CACHE_MAX_AGE_DAYS`. To clear them now,
see [security.md](security.md#caches).

Delete models, saved workflows, inputs and outputs. This is not recoverable.
Saved workflows, inputs and outputs belong to uid 65532, so remove those with
`comfy_files.sh`:

```bash
scripts/tools/comfy_files.sh rm input/<name> output/<name> user/<name>
rm -rf ../ComfyData/models/*
```
