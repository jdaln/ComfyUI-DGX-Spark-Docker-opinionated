---
name: comfyui-workflow-debug
description: 'Debug a failing, broken, or missing-model ComfyUI workflow in this DGX Spark ComfyUI Docker repo. Use when: a smoke lane fails, run_lanes.py or audit_refs.py reports a problem, a template errors on load or execution, models silently did not download, provisioning seems stuck, or output from a workflow looks wrong. Covers COMFY_ASSET_PROFILES / COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST provisioning, wf_smoke.py/run_lanes.py/audit_refs.py, and root-cause tracing through node source code.'
---

# Debug a ComfyUI Workflow (this repo)

Deep background, full command reference, and the real-incident catalog live in
[docs/troubleshooting.md](../../docs/troubleshooting.md) and
[docs/verifying.md](../../docs/verifying.md).
This skill is the condensed triage procedure.

## Triage order

**1. Is this actually a provisioning problem, not a workflow bug?**

```bash
docker exec comfyui bash -lc "ls /workspace/ComfyUI/models/<expected family>"
```

Empty or missing → check `.env`:
- `COMFY_ASSET_PROFILES` must list the profile that provisions this family.
- `COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST` must contain only
  **custom-node module folder names** (e.g. `ComfyUI-DGX-Spark-Templates`),
  never profile names — profile names silently no-op there.
- Downloads happen only in the setup. After editing `.env`, run
  `docker compose --profile setup run --rm comfy-setup` (its output shows the
  downloads and any `WARNING:`), then `docker compose up -d` (recreate, not
  restart) to read the new environment.
- ComfyUI itself is offline: no route out, Hugging Face offline, no `HF_TOKEN`.
  A node that fetches its own weights at first use fails there; give the file a
  profile group so the setup fetches it.
- Confirm the server finished booting before testing:
  `docker exec comfyui bash -lc "curl -sf http://127.0.0.1:8188/system_stats -m 5 >/dev/null && echo UP || echo DOWN"`
  — nothing listening means the setup has not run (ComfyUI exits with
  `no venv ... Run the setup first`) or it is still starting. Check
  `docker compose ps`; `docker logs comfyui` works only with
  `DOCKER_LOG_DRIVER=local` in `.env` (recreate after setting it).

**2. The harness is already in the container**, mounted read-only at
`/workspace/scripts/smoke` (the checkout's current copy). `docker cp` does not
work: the root is read-only and `/tmp` is in RAM. `run_lanes.py` reads
`lanes.json` and `wf_smoke.py` beside it and writes `/tmp/lane_report.json`.

**3. Reproduce with the smallest scope:**

```bash
# clear stale queue first
docker exec comfyui python3 -c "
import urllib.request, json
req = urllib.request.Request('http://127.0.0.1:8188/queue', data=json.dumps({'clear': True}).encode(), headers={'Content-Type': 'application/json'})
urllib.request.urlopen(req, timeout=30).read()"

docker exec comfyui python3 -u /workspace/scripts/smoke/run_lanes.py <profile>
docker exec comfyui cat /tmp/lane_report.json
docker exec comfyui python3 /workspace/scripts/smoke/audit_refs.py <profile>
```

For a workflow with no lane, run `wf_smoke.py` directly. Bundled templates are
visible inside the container; any other file goes in through `docker exec -i`:

```bash
docker exec comfyui python3 -u /workspace/scripts/smoke/wf_smoke.py \
  "/workspace/ComfyUI/custom_nodes/ComfyUI-DGX-Spark-Templates/example_workflows/<name>.json" 1800

docker exec -i comfyui sh -c 'cat > /tmp/scratch.json' < scratch.json
docker exec comfyui python3 -u /workspace/scripts/smoke/wf_smoke.py /tmp/scratch.json 1800
```

**4. Classify the error by signature, then trace to source — never guess:**

| Signature | Likely cause | Where to look |
| --- | --- | --- |
| `value not in list` (e.g. `weight_dtype: 'bf16' not in [...]`) | Template widget value predates a node schema change | The node's `INPUT_TYPES`/`define_schema` in its source file — compare allowed values |
| `model: 'X' not in ['No models found']` | Model folder genuinely not on disk yet | Re-check step 1; don't touch the workflow JSON |
| `FileNotFoundError` naming a path that looks *almost* right | A path segment got appended twice by two different layers | Read every function the widget value passes through, in order, and compute the resulting path by hand at each step |
| Tensor/shape mismatch inside an `...Inplace` or latent-merge node | Two latents being merged have incompatible lengths | Trace both latents back through the graph's `links` array to their length sources; target must be ≥ source |
| `Is a directory: '.../input'` from `LoadAudio`/`LoadImage` | Widget default is intentionally empty; workflow needs a real file | Copy a real file into `ComfyUI/input/`, patch a **scratch copy** of the JSON, never the checked-in default |
| Missing model with no working download URL anywhere | Weights may not be published yet | Search Hugging Face directly before accepting "pending"; check `scripts/smoke/pending_models.json` |
| `403` on every file of one repo, token valid elsewhere | That repo's licence is not accepted | `gated: auto` means instant approval, not no approval. HEAD-probe the repo with the token; accept the licence on its HF page |
| `einops` "can't divide axis of length N in chunks of 2" | Source dimensions not divisible by what the patchifier needs | LTX latents are pixels/4 then patched 2x2, so pixel dims must divide by 8, and 32 is the safe snap. Insert a resize rather than changing the source |
| A widget receives its neighbour's value (`invalid literal for int()`, a combo string in a float) | `widgets_values` mapped positionally against a mismatched schema | Compare `len(widgets_values)` to required+optional widget-bearing inputs from `/object_info`. Run the upstream original through `wf_smoke.py` to prove it is the node, not your edit |
| Free memory never returns after a render; box locks up on the next big model | ComfyUI keeps the last model resident | POST `/free`; see the memory section in docs/troubleshooting.md |
| Lane passes but the output ignores the workflow's prompt; the harness log says `using inner node defaults` or `defaulted <Node>.prompt = ''` | `wf_smoke.py` could not place the workflow's own widget values: a subgraph node saved its promoted widgets in an order the harness cannot verify, or a widget type it does not know | Compare the outer node's `widgets_values` with the subgraph's `inputs` and `/object_info`; `lane_prompt_diff.py` shows what a harness change does to every lane |
| Lane passes but the output is from the wrong input (another clip, the lounge sample); the harness log says `fed unconnected ...` | An IMAGE/VIDEO/AUDIO input had no link, so `wf_smoke.py` fed it a stub sample. Often a builder wired a misnamed input (`video` instead of `selected_video`) and the real one stayed empty | Grep every lane log for `fed unconnected`. In builder scripts, refuse unknown input names instead of creating them |
| Third-party node failing on this machine only: `Error finding free GPU: invalid literal for int() ... '[N/A]'`, or a model left on the CPU | It parses `nvidia-smi` memory, which the GB10 reports as `[N/A]` | Move the model to the device yourself after loading; do not trust the pack's GPU probe |
| `Required input is missing: X` then `Output will be ignored`, yet the lane passes | The server dropped that one output node and ran the rest. Usually a widget the workflow stores no value for, which the frontend fills in | The input's spec in `/object_info`. Socketless display widgets such as ImageCompare's `compare_view` are now filled by the harness |
| An image that is only "Image blocked by safety filter" on grey | Ideogram 4 given an empty prompt. No ComfyUI code produces it; it is the model's learned placeholder | The prompt that was sent. Upstream's `Text to Image (Ideogram v4)` blueprint starts empty; the fork's copy carries a default caption |
| Available memory stays 10 to 15 GiB lower after a HeartMuLa run, a few GiB after other heavy workflows, even after `/free` and RAM Cleanup; the server's `RssAnon` stays high | Freed CPU tensors kept by the mimalloc inside PyTorch's `libc10.so` (aarch64 builds), which purges only during later allocation work. CUDA allocations do not show in `RssAnon` on GB10, and `malloc_trim` cannot reach mimalloc | The templates pack's `cpu_memory.py` returns it a minute after the queue empties. If it has not, read the startup log (`docker logs comfyui`, needs `DOCKER_LOG_DRIVER=local`): `cpu-purge: disabled, ...` says why it could not find mimalloc in this torch, and `cannot read the prompt queue` means a core change broke its idle check. Until fixed, restart the container (`docker restart comfyui`) |
| `Input type (float) and bias type (c10::BFloat16) should be the same` in `LTXVAudioVAEEncode` | `--bf16-vae` loads the LTX audio VAE in bf16 while core's mel spectrogram stays float32; only audio encode hits it | The fork carries upstream PR #14804. On a checkout without it, update the submodule rather than dropping `--bf16-vae` |
| `vram_free` in `/system_stats` far below the available column of `free -g` | `vram_free` counts the page cache as used, and model files stay cached after loading | Go by `ram_free` (available memory), as `run_lanes.py`'s gate does |

**Before blaming the workflow, check memory.** ComfyUI does not release a
model when a prompt finishes. Two large profiles run back to back ask for both
at once, and a Spark answers that by locking up rather than raising an OOM.
`run_lanes.py` frees before every lane, waits until available memory is back
above 85 GiB before starting the next, and interrupts the server after a failed
lane; `COMFY_IDLE_UNLOAD_MINUTES` handles the GUI case. A hand-run sequence
still needs:

```bash
docker exec -i comfyui python3 -c "
import urllib.request, json
req = urllib.request.Request('http://127.0.0.1:8188/free',
      data=json.dumps({'unload_models': True, 'free_memory': True}).encode(),
      headers={'Content-Type': 'application/json'})
urllib.request.urlopen(req, timeout=60).read()"
```

Watch available memory during an unfamiliar workflow rather than discovering
the floor by crashing: `MemAvailable`, or `ram_free` in `/system_stats`, never
`vram_free`, which also counts the page cache. On the v0.38 core the heaviest
lanes bottom out at roughly 45 to 55 GiB available: the MiniMax H3 lanes near
45, LTX 2.5 near 52. `run_lanes.py` records each lane's low point in its
report.

**The one technique that always works:** the traceback names a `node_id` and
`class_type`. Grep that class name in `custom_nodes/<pack>/**/*.py` or
`ComfyUI/comfy_extras/*.py`, read what it does with its actual inputs, and
compute the real values by hand (frame counts, path joins, dtype lists) rather
than pattern-matching against a similar-looking template. A "same family"
template that solves a *different* sub-problem is not evidence the same fix
applies here — verify structurally before copying a pattern.

**5. Fix at the smallest safe scope.** Prefer a one-value widget/default
correction in the template JSON over rewiring the graph, unless correctness
genuinely requires new node connections. Never use `wf_smoke.py`'s
substitution mechanism to paper over a real missing model or template bug —
that only hides the problem from the next person.

**6. Re-run lane + audit, then look at the actual output file once** (image,
video, audio, or text) before calling it fixed. A `COMPLETED` result only
proves the graph executed. `contact_sheet.py` lays out images and video
frames, `audio_check.py` tells music from noise by spectral flatness, and
`transcribe_lyrics.py` reads sung lyrics back out of a song. For many lanes at
once, `scripts/smoke/sweep.sh` runs them unattended and leaves the report, the
audit and a contact sheet in `tmp/sweep/`.

## Input-dependent workflows

Input is writable by the container; send the file in (or upload it in the UI)
and patch a scratch copy inside the container:

```bash
docker exec -i comfyui sh -c 'cat > /workspace/ComfyUI/input/your-file.ext' < your-file.ext
docker exec comfyui python3 -c "
import json
wf = json.load(open('/workspace/ComfyUI/custom_nodes/ComfyUI-DGX-Spark-Templates/example_workflows/<name>.json'))
for n in wf['nodes']:
    if n['type'] in ('LoadAudio', 'LoadImage'):
        n['widgets_values'] = ['your-file.ext']
json.dump(wf, open('/tmp/scratch.json', 'w'))"
docker exec comfyui python3 -u /workspace/scripts/smoke/wf_smoke.py /tmp/scratch.json 1800
```

Files in input and output belong to uid 65532. To delete them or copy them out
as yours: `scripts/tools/comfy_files.sh rm|take` (see its header).
