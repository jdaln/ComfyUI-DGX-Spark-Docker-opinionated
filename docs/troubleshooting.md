# Troubleshooting

## Start here

| What you see | Likely cause | Go to |
| --- | --- | --- |
| Port 8188 refuses connections after `docker compose up` | The setup has not run, or ComfyUI is still starting | [Nothing is listening](#nothing-is-listening-yet) |
| `421 Misdirected Request` in the browser | The Host name is not in `COMFY_GATEWAY_HOSTS` | [Nothing is listening](#nothing-is-listening-yet) |
| `model: 'X' not in ['No models found']` | The model directory does not exist yet | [Models never downloaded](#models-never-downloaded) |
| A model family is empty after a full start | Provisioning never ran for it | [Models never downloaded](#models-never-downloaded) |
| A node fails trying to download its own weights | ComfyUI has no route out | [Models never downloaded](#models-never-downloaded) |
| `403` or an auth warning in the setup's output | Gated repository, token missing or not approved | [Gated download refused](#gated-download-refused) |
| `Permission denied` deleting a file in input or output | The files belong to ComfyUI's uid | [Deleting your files](#deleting-your-files) |
| `weight_dtype: 'bf16' not in [...]` | Template predates a node schema change | [Widget value not in list](#widget-value-not-in-list) |
| `FileNotFoundError` on a path that looks almost right | Two layers appended the same path segment | [Path segment joined twice](#path-segment-joined-twice) |
| Tensor size mismatch inside an `...Inplace` node | Two latents being merged have different lengths | [Latent length mismatch](#latent-length-mismatch) |
| `[Errno 21] Is a directory: '.../input'` | The workflow needs a file you have not supplied | [Workflow needs your own input](#workflow-needs-your-own-input) |
| Black images, or a hang at `Requested to load WanVAE` | The SAM3 pack | [Black output or a VAE hang](#black-output-or-a-vae-hang) |
| `Input type (float) and bias type (c10::BFloat16)` in `LTXVAudioVAEEncode` | `--bf16-vae` on a core without the audio encode fix | [Audio encode fails with a dtype mismatch](#audio-encode-fails-with-a-dtype-mismatch) |
| `Got unsupported ScalarType BFloat16` in a 3D node | `--bf16-vae` on a core without the 3D export fixes | [3D export fails on bf16](#3d-export-fails-on-bf16) |
| ComfyUI dies with a segmentation fault in Paint Mesh | A node pack that loads the DyNet library | [Paint Mesh crashes ComfyUI](#paint-mesh-crashes-comfyui) |
| Free memory never returns after a render | ComfyUI still holds the model | [Memory stays used after a run](#memory-stays-used-after-a-run) |
| The whole machine locks up or reboots during a big run | Two large models resident at once | [Memory stays used after a run](#memory-stays-used-after-a-run) |
| A model that exists nowhere | The weights may not be published | [Weights not published yet](#weights-not-published-yet) |

## Nothing is listening yet

ComfyUI installs and downloads nothing at start; the setup does that
beforehand. When nothing listens, either the setup has not run (ComfyUI exits
with `no venv in /workspace/venv. Run the setup first`) or ComfyUI is still
loading its node packs.

```bash
docker compose ps
docker exec comfyui bash -lc "curl -sf http://127.0.0.1:8188/system_stats -m 5 >/dev/null && echo UP || echo DOWN"
docker logs -f comfyui        # only with DOCKER_LOG_DRIVER=local in .env
```

The containers keep no logs by default. Set `DOCKER_LOG_DRIVER=local` in `.env`
and recreate them (`docker compose up -d`) to read them. If `comfyui` keeps
restarting, run the setup:

```bash
docker compose --profile setup run --rm comfy-setup
docker compose up -d
```

If the UI is unreachable from another machine but `UP` inside the container,
`COMFY_HOST_BIND` is still `127.0.0.1`. If the browser gets
`421 Misdirected Request`, the gateway does not know the name or address you
typed: add it to `COMFY_GATEWAY_HOSTS`. See [configuration.md](configuration.md).

## Models never downloaded

Check whether the directory exists at all before assuming the workflow is
broken:

```bash
docker exec comfyui bash -lc "ls /workspace/ComfyUI/models/<expected family>"
```

Empty or missing means provisioning never ran for that family. Check `.env`:

- `COMFY_ASSET_PROFILES` must name the profile that provisions it. See
  [workflows.md](workflows.md).
- `COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST` must contain only custom node
  **directory** names. Profile names there download nothing. The setup warns
  about entries matching no directory, so look for `WARNING:` in its output
  first.

Then run the setup, which does the downloading, and recreate the containers. A
restart keeps the old environment:

```bash
docker compose --profile setup run --rm comfy-setup
docker compose up -d
```

This failure looks exactly like a broken workflow. It has produced
`FileNotFoundError` and `model not in list` across fourteen workflows at once
while every graph and node type was fine.

A node that downloads its own weights at first use fails in ComfyUI, which has
no route out and runs with Hugging Face offline. Give the file a profile group,
so the setup fetches it. To let one container out for a while, see
[security.md](security.md#relaxing-a-container).

## Gated download refused

The setup warns that Hugging Face access may be gated. Set `HF_TOKEN` in `.env`
for an account that has accepted that specific repository's licence, then run
the setup again. Approval is per repository. The current list is in
[models.md](models.md).

## Deleting your files

Input, output and user files belong to uid 65532, the uid ComfyUI runs as. You
can read them, not remove them. Use `comfy_files.sh`:

```bash
scripts/tools/comfy_files.sh rm output/video/old_00001.mp4
scripts/tools/comfy_files.sh take output/audio ~/Music/comfy   # copy out, as yours
```

See [security.md](security.md#your-files).

## Widget value not in list

```
weight_dtype: 'bf16' not in ['default', 'fp8_e4m3fn', 'fp8_e4m3fn_fast', 'fp8_e5m2']
```

The template was authored against an older node schema. Core's `UNETLoader` in
`ComfyUI/nodes.py` used to accept `bf16` and no longer does; `default` loads the
file's own dtype, and bf16 safetensors load as bf16 either way.

Fix: open the failing node's `INPUT_TYPES` or `define_schema` in its source
file, compare the allowed values against the workflow's `widgets_values`, and
correct the value in the JSON. This is a data fix, not a code change.

## Path segment joined twice

```
Failed to load HeartMuLa Transcriptor: Expected to find checkpoint for
HeartTranscriptor at .../HeartMuLa/HeartTranscriptor-oss/HeartTranscriptor-oss
but not found.
```

Two layers each appended the same segment. `resolve_model_path()` in
`ComfyUI-HeartMuLa/nodes.py` resolves the widget value to the real model folder,
then `HeartTranscriptorPipeline.from_pretrained()` joins `HeartTranscriptor-oss`
onto whatever it is given.

Fix: trace every function the widget value passes through between the widget and
the final `os.path.exists` or `from_pretrained` call, not only the first, and
compute the resulting path by hand at each step. Compare against the real layout
with `find /workspace/ComfyUI/models/<family> -maxdepth 3`. In this case the
widget had to name the parent folder so the pipeline's own join landed correctly.

## Latent length mismatch

```
The expanded size of the tensor (10) must match the existing size (25) at
non-singleton dimension 2. ... LTXVImgToVideoInplace
```

`LTXVImgToVideoInplace.execute()` in `ComfyUI/comfy_extras/nodes_lt.py` does
`samples[:, :, :t.shape[2]] = t`. It only works when the source-encoded latent
has fewer or equal temporal frames than the target latent.

The BFS LTX-2.3 templates once computed their target length from fixed `Duration`
x `Frame Rate` primitives, decoupled from the clip actually loaded; they now take
it from the clip and add the clip as a guide instead. A 3 s x 25 fps
target is 10 latent frames; a 200-frame clip at 30 fps encodes to 25.

Fix: find the two tensors being merged, trace each back through the graph's
`links` array to whatever sets its length, and make target >= source. Prefer
raising a length-controlling default over rewiring the graph, unless the
mismatch must also hold for arbitrary user clips.

## Workflow needs your own input

```
[Errno 21] Is a directory: '/workspace/ComfyUI/input'
```

The `LoadAudio` or `LoadImage` widget default is empty by design, for templates
the repo ships no sample for. Supply a file (upload it in the UI, or send it in
as below) and patch a scratch copy of the workflow, never the checked-in
default. `docker cp` does not work here: the container's root is read-only and
its `/tmp` is in RAM.

```bash
docker exec -i comfyui sh -c 'cat > /workspace/ComfyUI/input/your-file.mp3' < your-file.mp3
docker exec comfyui python3 -c "
import json
wf = json.load(open('/workspace/ComfyUI/custom_nodes/ComfyUI-DGX-Spark-Templates/example_workflows/<name>.json'))
for n in wf['nodes']:
    if n['type'] in ('LoadAudio', 'LoadImage'):
        n['widgets_values'] = ['your-file.mp3']
json.dump(wf, open('/tmp/scratch.json', 'w'))"
docker exec comfyui python3 -u /workspace/scripts/smoke/wf_smoke.py /tmp/scratch.json 1800
```

## Black output or a VAE hang

On recent ComfyUI builds the SAM3 pack causes black images and hangs around
`Requested to load WanVAE`. Disable that pack and keep the rest:

```dotenv
DISABLE_ALL_CUSTOM_NODES=false
COMFY_NODE_BLACKLIST=ComfyUI-SAM3-DGX-Spark
```

```bash
docker compose down && docker compose up -d
```

The name must match the directory under `custom_nodes/`, not the pack's
project name. This one clones from `dr-vij/ComfyUI-SAM3-DGX-Spark`, so the
directory is `ComfyUI-SAM3-DGX-Spark`. A name that matches no directory
disables nothing; startup warns when that happens, and `ls custom_nodes/` is the
authoritative list.

## Audio encode fails with a dtype mismatch

`LTXVAudioVAEEncode` stops with `Input type (float) and bias type
(c10::BFloat16) should be the same`. The default `COMFY_CMDLINE_EXTRA` passes
`--bf16-vae`, which loads the LTX audio VAE in bf16, while core computes the
mel spectrogram it encodes in float32. Decoding takes another path, so
text-to-video workflows with sound work and only those that encode audio fail,
such as Video Dubbing (LTX-2.3 Dub-It).

Upstream tracks it in issues #13550 and #14811. The `dgx-state` fork carries
the fix from upstream PR #14804, which casts the spectrogram to the encoder's
dtype, so this only shows up on a ComfyUI checkout older than the current
submodule pin. Update the submodule, run the setup and `docker compose up -d`.

## 3D export fails on bf16

Core's Pixal3D templates stop with `Got unsupported ScalarType BFloat16`, first
in the texture bake and then in `MeshToFile3D`. With `--bf16-vae` the TRELLIS.2
decoders produce bf16 colours, both steps convert them to NumPy, and NumPy has
no bf16. The `dgx-state` fork casts them to float first, so as with the audio
encode error, update the submodule, run the setup and restart.

On upstream ComfyUI, which has neither cast, start without `--bf16-vae`. The
TRELLIS.2 VAEs then run in float16, which NumPy reads, and the multi-view
template completes. That flag sets the precision of every VAE, though, not only
these two, so this repo keeps it and carries the casts instead. For float32
data, which is what worked before, the casts change nothing: a Hunyuan3D
multi-view model saved before and after them is byte for byte the same.

## Paint Mesh crashes ComfyUI

The server dies with a segmentation fault in core's Paint Mesh node, the
vertex-colour preview at the end of the Pixal3D templates, and the container
restarts. The workflow is not at fault. Paint Mesh searches a SciPy KD-tree,
and that search crashes once the DyNet library is loaded into the process.
DyNet came in with ComfyUI-Qwen3-ASR, through its Japanese tokenizer nagisa,
and that pack has been removed. If the crash returns after you add a pack,
check whether DyNet is loaded:

```bash
docker exec comfyui bash -c 'grep -l libdynet /proc/[0-9]*/maps'
```

Any output names a process that has it. `pip show dyNET38` in the container
lists the package that requires it.

A crash like this writes a core dump the size of the process, 20 to 30 GB.
`docker-compose.yml` sets the container's core size limit to 0 so a crash
cannot fill the disk.

## Memory stays used after a run

ComfyUI keeps the last model resident so a rerun skips the load. On a discrete
GPU that is free; on a Spark the GPU shares host memory, so a finished 40 GB
video render keeps 40 GB away from everything else until something unloads it.
It does not time out on its own.

Check what is actually held, and reclaim it:

```bash
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv

docker exec -i comfyui python3 -c "
import urllib.request, json
req = urllib.request.Request('http://127.0.0.1:8188/free',
      data=json.dumps({'unload_models': True, 'free_memory': True}).encode(),
      headers={'Content-Type': 'application/json'})
urllib.request.urlopen(req, timeout=60).read()"
```

Memory that stays used after `/free` is usually the page cache. `free -g` and
the `vram_free` figure in `/system_stats` both count cached model files as used,
so after a few runs they read 30 to 60 GiB below what is really available. Go by
the `available` column of `free -g`, which is `ram_free` in `/system_stats`.

CPU memory that a workflow frees stays with the process too. PyTorch's aarch64
build allocates CPU tensors through a copy of mimalloc inside `libc10.so`, and
mimalloc returns freed pages to the system only during its own later
allocation work, which an idle server never does. Workflows that move their own
models between CPU and GPU leave the most behind: after a HeartMuLa run and
`/free` the server holds 17 GiB, against 1.1 GiB fresh. A sequence of Z-Image,
LTX-2.5, YuE2 and the MiniMax H3 Easy refine took it from 1.1 to 9.8 GiB, LTX-2.5
being the largest step at about 4.5 GiB. `/free` does not reach this memory.
PyTorch tracks the retention in
[issue #178726](https://github.com/pytorch/pytorch/issues/178726).

The templates pack gives it back. Once the queue has been empty for a minute,
`cpu_memory.py` calls mimalloc's own collect function, which `libc10.so` does
not export; the pack finds it in the library's symbol table. A minute after a
HeartMuLa run the server is back to 2.3 GiB. Jobs queued back to back keep
reusing the memory in between, so a batch runs at full speed.
`COMFY_CPU_PURGE_IDLE_SECONDS` sets the wait (`0` turns the watcher off), and a
`RAM Cleanup` node purges at once. The startup log says which applies (with
`DOCKER_LOG_DRIVER=local`, `docker logs comfyui 2>&1 | grep cpu-purge`):

```
cpu-purge: mimalloc 2.2.4 found; returning freed CPU memory after 60 s idle
cpu-purge: disabled, libc10.so carries no mimalloc symbols
```

When it is disabled, restarting the container is what returns the memory:
`docker restart comfyui`.

`MIMALLOC_PURGE_DELAY: "0"` under `services.comfy.environment` in
`docker-compose.override.yml` purges on every free instead (it is not read from
`.env`: an empty value would mean 0), and costs
speed, because memory that used to be reused is faulted in afresh: LTX-2.5
lanes ran about 20% slower, the MiniMax H3 Easy refine about 8% slower, and a
repeated HeartMuLa run took 144 s instead of 66 s. A longer delay is no middle
ground: with 60 s the purge still waits for allocation work, and the memory
stayed until a restart.

Ways to unload:

- `COMFY_IDLE_UNLOAD_MINUTES` (default 60) unloads after an idle spell. See
  [configuration.md](configuration.md).
- `run_lanes.py` frees before every lane and once at the end, and holds the
  next lane until available memory is back above 85 GiB.
- `VRAM Cleanup`, a node, if you want the same thing inside a graph. Put it
  after the output. It calls the same unload and empty-cache pair the endpoint
  does, so mid-graph it will unload models the rest of the run still needs and
  they reload.
- `RAM Cleanup` sits beside it and hands glibc's free heap back to the OS with
  `malloc_trim`, then has PyTorch's allocator return what it has freed. Its
  `clean_processes` and `clean_dlls` switches are Windows-only and do nothing
  here; they exist so workflows saved against `Comfyui-Memory_Cleanup` load
  unchanged. Neither node can touch memory outside ComfyUI.

The failure this prevents is worse than wasted memory. Running two large
profiles back to back without unloading asks for both models at once, and a
Spark answers that by locking up rather than raising an OOM. A three-lane
MiniMax batch took this machine down that way; the driver logged
`NVRM ... NV_ERR_NO_MEMORY` and the box hard-rebooted. Individually each lane
peaks near 40 GB and finishes with 20 GB to spare.

## Weights not published yet

Before accepting that a model is unavailable, search Hugging Face directly and
check the author's profile for the exact repository the template expects.
Availability changes. If nothing turns up, record it in
`scripts/smoke/pending_models.json` with a link to watch, and leave the loader
alone. Do not substitute a different file.

## Reading a failure you do not recognise

The traceback names a `node_id` and a `class_type`. Grep that class in
`custom_nodes/<pack>/**/*.py` or `ComfyUI/comfy_extras/*.py`, read what it does
with its actual inputs, and compute the real values by hand: frame counts, path
joins, dtype lists. A similar-looking template that solves a different
sub-problem is not evidence that the same fix applies.

## Command reference

```bash
# Is the server accepting requests, or still starting?
docker exec comfyui bash -lc "curl -sf http://127.0.0.1:8188/system_stats -m 5 >/dev/null && echo UP || echo DOWN"

# What actually downloaded
docker exec comfyui bash -lc "du -sh /workspace/ComfyUI/models/<family>"

# Clear stale queued prompts before a rerun
docker exec comfyui python3 -c "
import urllib.request, json
req = urllib.request.Request('http://127.0.0.1:8188/queue', data=json.dumps({'clear': True}).encode(), headers={'Content-Type': 'application/json'})
urllib.request.urlopen(req, timeout=30).read()"

# Most recent outputs
docker exec comfyui bash -lc "ls -lt /workspace/ComfyUI/output | head"
```
