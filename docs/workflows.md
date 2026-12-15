# Workflow catalogue

Every workflow this setup provisions, what it is for, and how to run it.

`asset-profiles.json` defines 127 profiles. The 126 in the category tables below
are verified end to end on a DGX Spark: the models download, the workflow opens
with no missing models, and it produces output. Run times are measured at each
workflow's default settings. The remaining one is listed under
[Provisioned, not yet hardware-verified](#provisioned-not-yet-hardware-verified).

Most of those 126 have an automated smoke lane. Three do not, because their
workflow needs an audio file the repo does not ship, so they were checked by
hand instead: `vibevoice-large`, `heartmula-transcribe` and
`tts-prompted-conversation`. They are marked below. Three more hold only weights
for nodes no bundled workflow uses yet, and were checked by running those
nodes: [Weights for other nodes](#weights-for-other-nodes).

## How to use this

1. Copy a row's profile name into `.env`:

   ```dotenv
   COMFY_ASSET_PROFILES=krea-2-turbo
   ```

   List several comma-separated. Shared models such as text encoders and VAEs
   download once, so two profiles usually cost far less than the sum of their
   sizes.

2. Run the setup, which downloads the models, then start the stack:

   ```bash
   docker compose --profile setup run --rm comfy-setup
   docker compose up -d
   ```

3. Open <http://localhost:8188> and load the workflow named in the table:

   | Type | Where to find it |
   | --- | --- |
   | **Template** | Workflow → Browse Templates, search the name |
   | **Ours** | Browse Templates → Extensions, under its type: Image, Image editing, Video, Video editing, Speech, Music, 3D, Utility or Text. Those named after a ComfyUI blueprint wrap it; the blueprint itself is in the node search box |
   | **Node example** | Browse Templates → Extensions; the ones verified here are under their type, the rest under the custom node's name |

Krea 2, Ideogram 4, FLUX 3 Image Klein, Gemma 3, MuScriptor and six LTX LoRAs are
gated on Hugging Face. Accept the licence on the model page and set `HF_TOKEN` in `.env`, or those profiles
download nothing. See [models.md](models.md) for the current gated list.

---

## Text to image

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Fastest general purpose image model | `z-image-turbo-core` | `image_z_image_turbo` | Template | 19 GB | 20 s |
| High-aesthetic 8-step distilled model | `krea-2-turbo` | `image_krea2_turbo_t2i` | Template | 17 GB | 35 s |
| Same, NVFP4 build; smaller and faster on Blackwell | `krea-2-turbo-nvfp4` | Text to Image (Krea 2 Turbo NVFP4) | Ours | 12 GB | 25 s |
| Krea 2 with nine style LoRAs (ink wash, retro anime, watercolour) | `krea-2-turbo-styleloras` | Text to Image (Krea 2 Turbo Style LoRA) | Ours | 21 GB | 25 s |
| Krea 2 base model, full 52-step sampling; best for LoRA training and variety | `krea-2-raw` | Text to Image (Krea 2 RAW) | Ours | 17 GB | 90 s |
| Qwen-Image, 8-step Lightning LoRA | `qwen-image-t2i-lightning-8step` | Text to Image (Qwen-Image) | Ours | 30 GB | 105 s |
| Qwen-Image 2512, 4-step Lightning LoRA | `qwen-image-2512-t2i-lightning-4step` | `image_qwen_Image_2512` | Template | 30 GB | 230 s |
| Ideogram 4; strongest text rendering in images | `ideogram-4` | Text to Image (Ideogram v4) | Ours | 27 GB | 60 s |
| Same, NVFP4 build | `ideogram-4-nvfp4` | Text to Image (Ideogram v4 NVFP4) | Ours | 20 GB | 70 s |
| 16-megapixel pictures in 6 steps, clean text at any size | `minimax-h3-image-t2i` | Text to Image (MiniMax H3 Image) | Ours | 37 GB | 165 s |
| FLUX 3 Image Klein, 16 steps, strong text in pictures | `flux-3-klein-t2i` | `image_flux3_klein_distilled_t2i` | Template | 18 GB | 25 s |
| Same, base model, 50 steps | `flux-3-klein-base-t2i` | `image_flux3_klein_t2i` | Template | 18 GB | 55 s |
| A picture and its depth map from one prompt, drawn together | `iris-z-small-text-to-image-depth` | Text to Image and Depth (Iris-Z small) | Ours | 27 GB | 335 s |
| A new picture on the layout of a depth map; the prompt says what things are | `iris-z-small-depth-to-image` | Depth to Image (Iris-Z small) | Ours | 27 GB | 310 s |

Upstream ships the Ideogram blueprint with an empty prompt, and Ideogram answers
an empty prompt with a grey card reading "Image blocked by safety filter"; the
card comes from the model, not from ComfyUI. The blueprint here carries the
structured caption from core's `image_ideogram4_t2i` template as its default, so
it renders a collage poster with all of its lettering intact out of the box.
That template loads the same files and works as well.

Text to Image (MiniMax H3 Image) is a copy of core's template as it stands on
Comfy-Org's main branch, which defaults to 16 MP (4096x4096); the released
template package still says 4 MP. Ours loads the w4a8 transformer (12.55 GB
instead of 21 GB) and the NVFP4 text encoder the H3 video profiles already have,
so on a machine with one of those the new download is 21 GB. The int8 names are
linked to those files, so core's own H3 Image templates open too. At 16 MP the
lowest available memory was 62 GiB. A third-party measurement puts w4a8 further
from full precision than int8 (LPIPS 0.27 against 0.13); a same-seed comparison
here is still open. Delete our copy once a released template defaults to 16 MP.
The weights are under MiniMax's H3 community licence.

FLUX 3 Image Klein is Black Forest Labs' 5.6B open model in their own int8
files, from a gated repository: accept the FLUX Kommunity License and set
`HF_TOKEN`. The distilled checkpoint is the one to use; the base one is for
fine-tuning and runs three times the steps. Klein's prompt enhancer, Qwen3.5 9B,
runs before the text encoder in all five FLUX 3 templates, so a run loads three
models one after the other. The licence allows commercial use of the pictures
under US$5M yearly revenue.

In Finnish, a large sign ("Tervetuloa kirjastoon") came out right; on a small
notice in the same picture, "Aukioloajat" became "Autiolajat". Check small
Finnish text before using a picture.

Iris-Z small (Speridlabs) is FLUX.2 Klein base 9B trained to draw a picture and
its depth map in one sequence. Its weights load unchanged into core's FLUX.2
model plus one embedding that marks each token as picture or depth, generated or
given; the template pack's `iris_z_nodes.py` adds that embedding and the grid
positions, and core's sampler does the rest, with a given picture or depth map
as a reference latent at timestep 0. Checked against Speridlabs' SDK: one model
call is within 1.1 % of the SDK in fp32, closer than the SDK's own bf16 (2.2 %);
image to depth end to end agrees to 0.1 to 0.6 % of the depth range. Over 50
steps with CFG 4 the details drift as much as the SDK drifts from itself when
only its attention kernel changes; the scene stays the same. 1024x1024 takes
about 4 minutes after loading. Text to Image and Depth draws the depth with the
picture, a little softer than estimating it afterwards. Depth to Image reads
Depth Anything, Lotus or MoGe maps (bright = near) as well as Iris-Z's own. The
weights are under the FLUX non-commercial licence; the Qwen3 8B text encoder is
Comfy-Org's fp8 build for Klein 9B.

## Editing existing images

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Instruction-driven edits ("make it night", object swaps) | `qwen-image-edit-2511-core` | Image Edit (Qwen 2511) | Ours | 47 GB | 375 s |
| Inpainting and outpainting with a mask | `qwen-image-inpaint-lightning-4step` | Image Inpainting (Qwen-image) | Ours | 34 GB | 30 s |
| Split an image into editable layers | `qwen-image-layered-core` | `image_qwen_image_layered` | Template | 47 GB | 105 s |
| Compose from a control image (canny, depth, pose) | `z-image-turbo-union-control` | `image_z_image_turbo_fun_union_controlnet` | Template | 22 GB | 60 s |
| Instruction-driven edits with up to 16 reference images | `mage-flow-edit` | Image Edit (Mage-Flow) | Ours | 17 GB | 45 s |
| Same, 4-step distilled, about 7x faster | `mage-flow-edit-turbo` | Image Edit (Mage-Flow Turbo) | Ours | 17 GB | 10 s |
| Instruction edits in seconds, 4B distilled | `flux2-klein-4b-edit` | `image_flux2_klein_image_edit_4b_distilled` | Template | 11 GB | 11 s |
| Instruction edits at 16 megapixels | `minimax-h3-image-edit` | Image Edit (MiniMax H3 Image) | Ours | 37 GB | 300 s |
| FLUX 3 Image Klein edits, with layout boxes | `flux-3-klein-edit` | `image_flux3_klein_distilled_image_edit` | Template | 18 GB | 30 s |
| Same, base model, 50 steps | `flux-3-klein-base-edit` | `image_flux3_klein_image_edit` | Template | 18 GB | 65 s |
| Combine up to 10 pictures into one: a person, clothes, a place | `flux-3-klein-multi-reference` | Multi-Reference Edit (FLUX 3 Klein) | Ours | 18 GB | 65 s |

The two Mage-Flow profiles share an 8.3 GB text encoder and a VAE, so whichever
you add second costs 7.7 GB. ComfyUI supports Mage-Flow in core, so neither
template installs a custom node. There is no NVFP4 build that ComfyUI can load.

`flux2-klein-4b-edit` downloads Black Forest Labs' NVFP4 build of FLUX.2 Klein
4B, 2.5 GB against 4.1 GB for fp8, and links the fp8 filename core's template
asks for to it, the same arrangement as Qwen-Image 2.1's text encoder. ComfyUI
reads the format from the file. The text encoder and VAE are the ones Z-Image
and Ideogram 4 already use. Klein ranks low on public edit leaderboards; it is
here for speed. For quality, use Qwen-Image 2.1 Edit or Mage-Flow.

Image Edit (MiniMax H3 Image) scales its input to 16 MP, which also sets the
output size, and needs the same files as the text to image row. Multi-Reference
Edit (FLUX 3 Klein) is core's distilled edit template with two more reference
pictures wired into both reference nodes; each node grows a slot per picture, up
to 10. Black Forest Labs report accuracy falling past about four references.
With three, the sample comes out as one woman, the one in the first picture, in
the gown from the second, on the sofa from the third.

### Qwen-Image 2.1, generation and editing in one model

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Text to image at up to 2K, with dense text and transparent backgrounds | `qwen-image-2.1-t2i` | `image_qwen_image_2_1_t2i` | Template | 24 GB | 25 s |
| Same, on the Turbo model: fewer steps | `qwen-image-2.1-turbo-edit` | `image_qwen_image_2_1_turbo_image_edit` | Template | 31 GB | 20 s |
| Instruction edits with up to ten reference images | `qwen-image-2.1-edit` | `image_qwen_image_2_1_image_edit` | Template | 24 GB | 35 s |
| Background removal by instruction, with a real alpha channel | `qwen-image-2.1-remove-background` | `image_qwen_image_2_1_background_removal` | Template | 14 GB | 30 s |

One set of weights serves both text to image and editing. Output goes up to 2K
natively, small text and dense layouts hold up, and the VAE carries four
channels, so a transparent background comes out of the model instead of being
cut out afterwards. Core ships the three templates; the profiles provision what
they load, and the three share all but a few files.

The templates load the int8 text encoder. These profiles download the smaller
w4a8 build instead, 6.3 GB against 9.4 GB, and link the int8 filename to it, so
the templates open unchanged and run on the smaller file. ComfyUI runs w4a8
natively on the Spark. For the int8 or bf16 encoder, delete the link and fetch
the file from [Comfy-Org/Qwen-Image-2.1](https://huggingface.co/Comfy-Org/Qwen-Image-2.1).
The diffusion model is the int8 build the templates load, the smallest that
repository publishes.

The text to image and edit templates also load a 9.5 GB prompt enhancer, a
Qwen3.5 9B that rewrites the prompt when `refine_prompt` is switched on. It is
off by default, but its loader is in the graph, so those two profiles download
it. That is most of the difference between 24 GB and the 14 GB of background
removal.

The edit template addresses its references from the prompt as `<image1>`,
`<image2>` and so on; `image_1` is the image being edited. With `resolution`
at 0, the template default, each reference keeps its own pixel size, so a large
photo makes a large and slow edit. Set `resolution` to 1024 for a roughly
1 MP canvas. The profiles put Comfy's sample inputs in `input/`: on them the
edit lane dresses the model in the denim shirt from the second image, and the
background removal lane leaves 58% of the broccoli image fully transparent.

Nothing is gated. Core's templates need ComfyUI 0.37 or newer.

## Video

### Wan, the general purpose video models

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Text to video, 14B | `wan2.2-t2v-bundled` | `video_wan2_2_14B_t2v` | Template | 37 GB | 10 min |
| Animate a still image, 14B | `wan2.2-i2v-bundled` | `video_wan2_2_14B_i2v` | Template | 37 GB | 10 min |
| Replace or remove things inside a video | `wan2.1-vace-bundled` | Video Inpainting (Wan2.1 VACE) | Ours | 41 GB | 265 s |
| Drive a character with a reference video | `wananimate-preprocess` | WanAnimate_native_example_01 | Node example | 2 GB | 185 s |
| The person in a video replaced by a character from one picture | `scail-2-int8` | `video_wan21_scail2_character_replacement_int8` | Template | 29 GB | 383 s |
| A character picture moved by a reference video, distilled | `wan-animate-2-distilled` | `video_wan_animate2_distilled` | Template | 25 GB | 396 s |
| Two people in a picture speak two recorded tracks, lips matched | `infinitetalk` | Talking Video (InfiniteTalk Two Speakers) | Ours | 30 GB | 555 s |
| One person in a picture speaks a recording, as long as the speech | `longcat-avatar` | Talking Video (LongCat Avatar 1.6) | Ours | 28 GB | 361 s |

`longcat-avatar` runs Meituan's LongCat-Video-Avatar 1.6 (MIT) through
PedroMarinhoDev/ComfyUI-LongCat-Avatar, on its int8 file and Wan 2.1's text
encoder and VAE. It makes 93-frame segments at 25 fps, each continuing from the
last 13 frames of the one before, for as long as the speech lasts. The 4.4 s
sample took 361 s at 512x768; the mouth follows the speech and the face stays
the picture's. A 13 s Finnish clip (Chatterbox-Finnish speech) took 726 s and
keeps the lip sync on long vowels and double consonants. Give clean speech
without music, and a calm prompt. One speaker only.

`wananimate-preprocess` ships only the pose, detection and segmentation models.
Pair it with a Wan animate checkpoint. The animate checkpoint, LoRAs, text
encoder and VAE the rest of the example loads come from you. The example was
saved on Windows, so its model paths read `WanVideo\2_2\...`; pick each file
again in the GUI. This machine had those files, so the smoke lane runs the
whole example, on Comfy's Wan Animate 2 samples: the doll from
`ref_doll_realistic.png` dances to `drive_doll_street_dance.mp4` in about three
minutes. Before the 2026-11 harness fixes the lane "passed" in seconds, because
the path error dropped everything after the preprocessing.

`scail-2-int8` and `wan-animate-2-distilled` provision core's SCAIL-2 and Wan
Animate 2 templates with their sample inputs, and share the UMT5 encoder and
the Wan 2.1 VAE. In the SCAIL-2 sample the girl in the orchard becomes the
model from the reference picture and keeps every movement.

Talking Video (InfiniteTalk Two Speakers) is core's `video_wan2_1_infinitetalk`
with its two speaker masks preset for the sample picture. Core ships them
empty, and without them neither speaker's lips follow their track and the
second window drifts to another scene. The masks ship with the template pack,
which copies them into `input/` at startup; for your own picture, paint over
each speaker in the two Painter nodes. It extends the clip window by window, so
it covers conversations longer than one LTX-2.5 clip. Each 81-frame window, 3.24
s, takes about four and a half minutes: six steps of the 14B model at about 42 s
each. The wav2vec2 encoder goes in `audio_encoders/`, where core's loader looks.

### MiniMax H3, video with its own soundtrack

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Text to video, with dialogue, effects and music generated with it | `minimax-h3-t2v` | Text to Video (MiniMax H3) | Ours | 42 GB | 291 s |
| Animate a still image, same joint audio | `minimax-h3-i2v` | Image to Video (MiniMax H3) | Ours | 42 GB | 276 s |
| Carry an identity, style, motion or voice over from references | `minimax-h3-ref2v` | Reference to Video (MiniMax H3) | Ours | 42 GB | 316 s |

The first workflows here that produce sound. H3 models audio and video in one
forward pass instead of dubbing a track on afterwards, so speech lands in sync
with the mouth and effects land on the action. Output is 24 fps and about five
seconds at the shipped defaults; the Resolution Selector caps the short edge at
768 px.

Reference to video takes up to nine images, three videos (each able to carry its
own soundtrack) and three loose audio clips, addressed from the prompt by tag
(`<Picture 1>`, `<Video 1>`, `<Audio 1>`) in the order you connected them. It
runs the `ref2va` weights rather than the `fl2va` the other two share, so it
costs a second 21 GB model; all three together are 63 GB.

Core ships its own `video_minimax_h3_t2v` / `_i2v` / `_r2v` templates, loading
the same four files these profiles provision. The bundled copies stay anyway:
core's i2v and r2v default to sample images that are not published anywhere
fetchable (`transparent_rgb_gaming_mouse.png`, `red_superboy_on_city_roof.png`),
so they cannot run unattended, and the exports shared one workflow id. Ours
point at `example.png` and carry distinct ids, which is what makes them smoke
testable. Do not delete them as duplicates.

The weights come to about 40 GB, not the 53 GiB core's template metadata
advertises, but the allocator footprint is much larger: free memory drops to
roughly 6 GiB during VAE decode, so a run wants most of the box. Do not start a
second one alongside it; see "Run these one at a time" below. All three produce
864x480 or 640x640 at 24 fps, 5.2 s, with a stereo AAC track at roughly -14 dB
mean, so the joint audio path really is generating sound rather than padding
silence.

Nothing here is gated. Needs ComfyUI v0.30.0 or newer for the `MiniMaxH3*`
nodes.

### MiniMax H3 acceleration

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Same as `minimax-h3-i2v`, distilled to 8 steps with the turbo LoRA | `minimax-h3-i2v-turbo` | Image to Video (MiniMax H3 Turbo) | Ours | 44 GB | 145 s |
| Same as `minimax-h3-t2v`, 8 steps through VDN hybrid attention | `minimax-h3-vdn-8step` | Text to Video (MiniMax H3 VDN 8-step) | Ours | 48 GB | 235 s |
| Same as `minimax-h3-ref2v`, 8 steps with block-sparse attention (FastH3 Omni) | `fasth3-omni` | `video_fasth3_ominiref_r2v` | Template | 35 GB | 250 s |
| Same as `minimax-h3-i2v`, in 2 steps (pi-H3) | `pi-h3` | Text to Video (pi-H3) | Ours | 47 GB | 85 s |

Faster paths for MiniMax H3. The three profiles above are unchanged and
still run 20 steps. The turbo and VDN paths lose some detail and motion stability, so
keep using the slower ones when the frame matters more than the wait.

Do not combine them. `minimax-h3-i2v-turbo` adds the lightx2v turbo LoRA, 1.96
GB on top of the shared 42 GB stack. `minimax-h3-vdn-8step` adds VDN-H3
instead. Its `stage-dmd-step-250` release is already an 8-step distillation
carrying its own turbo adapter, so adding the LoRA as well distills the model
twice.

Both give 24 fps, 5.2 s, stereo AAC around -14 dB mean, same as the
unaccelerated profiles.

`pi-h3` runs Lakonik's pi-H3 workflow (ComfyUI-piFlow): MiniMax H3's
first-last-frame model with Hansheng Chen's 2-step DWD adapter, which predicts
the frames directly at the last step, so the video VAE decoder is skipped. It
made 124 frames at 1344x768 with sound in 85 s, against 145 s for
`minimax-h3-i2v-turbo`, and on-screen text stayed readable. Set `steps` to 4
on the adapter node for more detail. The first and last frame loaders are
bypassed; switch one on with Ctrl+B. The adapters are under the H3 community
licence.

`fasth3-omni` runs core's template on FastVideo's NVFP4 QAD transformer (13.8 GB
instead of the 22.2 GB int8 file), linked from the file name the template asks
for; its sparse attention node accepts the NVFP4 file. The int8 video VAE name
points at the fp16 VAE the other H3 profiles use. It writes 1376x768, 124
frames, with sound, in 250 s against 316 s for `minimax-h3-ref2v`; lowest
available memory 66 GiB. Its own note says sparse attention pays off near 15 s
clips.

VDN changes how attention scales rather than only cutting steps. Exact softmax
inside a local window, a linear-attention branch outside it, so cost rises
linearly with clip length instead of quadratically. That pays off at 10-15 s
and 720p+. At the ~5 s these templates default to, the turbo LoRA is faster and
wants less disk. VDN picks its memory mode when it loads, from the free VRAM
ComfyUI reports. Here it logged `cache_gpu` and kept its buffers with 17.4 GiB
reported free against a 3.99 GiB stage, and ran the windowed softmax on the
flash SDPA backend. It wants about 10 GiB free for `cache_gpu` and 14 GiB to
keep its buffers. That figure counts the page cache as used, so with a lot of
cached model files it can fall back to its slower streaming mode.

The profile reuses the pruned int8 base the other H3 profiles already
provision, not the 34 GB unpruned checkpoint upstream asks for, so it costs 5.5
GB for the stage directory. The node spots the pruned base and skips its adaln
deltas. Expect one `[vdn] pruned base: 51 adaln deltas cannot merge` per run,
then `stage-dmd-step-250 applied on 50 blocks`. The backbone still merges, 104
default and 208 turbo weights.

`ComfyUI-VDN-H3` needs no extra Python packages. Upstream
`OpenVDN/vdn-minimax-h3` wants its own torch, CUDA and FlashAttention-4 build
and will not run here. The node switches off ComfyUI's model compiler while
sampling on builds that crash with it, including this one, and logs a line
saying so.

#### Run these one at a time

Free memory through each lane, sampled from `/system_stats` every 10 s on an
idle 121.7 GiB box with only the vLLM stack loaded:

| Lane | Run | Lowest free VRAM |
| --- | ---: | ---: |
| `minimax-h3-vdn-8step` | 231 s | 1.7 GiB |
| `minimax-h3-i2v-turbo` | 140 s | 6.4 GiB |
| `minimax-h3-i2v` (unaccelerated) | 301 s | 6.1 GiB |

These were measured before the core bump to v0.38. `vram_free` counts the page
cache as used, so it reads lower than what can actually be allocated. On the
current core `minimax-h3-vdn-8step` bottoms at 3.9 GiB by that measure with
45.6 GiB still available, and `minimax-h3-i2v-turbo` at 2.6 GiB with 50.5 GiB
available. Available is `ram_free` in `/system_stats`, the same figure as the
`available` column of `free -g`.

The low point is VAE decode and it holds for the last 40 s or so. Much of that
is ComfyUI's `cudaMallocAsync` pool sitting on memory it is not using rather
than live weights, but that memory is still unavailable to everything else.

1.7 GiB out of 121.7 GiB leaves no room. If anything allocates during that
window, the vLLM waker loading a model, a second generation, the next lane in
the same script, the driver returns `NV_ERR_NO_MEMORY`. On GB10's unified
memory that means a hard reboot rather than an OOM you can catch. A three-lane
MiniMax script took this machine down. Run one lane at a time, in the
foreground.

`POST /free` releases what ComfyUI holds but not the page cache, so afterwards
`vram_free` sits somewhere between 30 and 60 GiB while available memory is back
at 92 to 97 GiB. Use available memory when working out whether a second job
fits.


### MiniMax H3 Easy, long video in connected segments

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| A longer video built as several connected segments, from mixed media | `minimax-h3-easy` | Context Segments (MiniMax H3 Easy) | Ours | 48 GB | 263 s |

[ComfyUI-MiniMaxH3-Easy](https://github.com/nkxx188/ComfyUI-MiniMaxH3-Easy) by
nkxx188, MIT licensed. It folds the H3 loaders, conditioning and latent setup
into one node, and its Context Segments node generates a long clip as a run of
connected segments rather than one shot. Media goes in through a Media Loader
that takes images, video and audio together and is addressed from the prompt by
tag, so a segment can say `<Picture 1>` and get that subject.

The profile selects the pack as a node example, so **all** its workflows appear
in the template browser, not only the one below: context segments, the refine
and control variants, and the selected-video refine. They carry no download
links of their own, so nothing is fetched behind your back; the profile is what
puts the weights on disk.

`Context Segments (MiniMax H3 Easy)` is our copy of the pack's third workflow,
kept so one of them has a smoke lane. It differs from the original in four
ways: the pruned int8 base this repo already provisions instead of the 34 GB
unpruned one, settings stored in English, `example.png` wired through the Media
Loader as `<Picture 1>`, and 10 seconds instead of 900.

That English point matters if you save your own. The pack's interface shows
Chinese labels, and a workflow saved with those labels in it will not run: the
server validates against the English values. Ours stores the English ones.

Upstream's workflows ask for `minimax_h3_fl2va_int8_convrot.safetensors`, the
34 GB unpruned build. Rather than ship a second base, the profile symlinks that
name onto the pruned one, the same aliasing the LTX-2.3 fp8 name uses, so the
pack's own files open without another download.

Two of its workflows also want an H3 3D latent upscaler in
`latent_upscale_models`. The README names the folder but no source, and it is
not in `Comfy-Org/MiniMax-H3`, so it is recorded in
`scripts/smoke/pending_models.json` and those two refine paths stay incomplete.

The lane runs two five-second segments at 864x480 and returns one 10.1 s clip,
so the segments really are being stitched rather than rendered separately.

Its audio comes out much quieter than the other H3 workflows, about -46 dB mean
against -14 dB, on ambient prompts with no dialogue. Sound is there, at a low
level. Write speech or sharp effects into the segment prompts if you want it to
carry.


### MiniMax H3 Easy refine

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| The same segments, then a pixel-resize and a latent-upscale refine pass | `minimax-h3-easy-refine` | Context Segments Refine (MiniMax H3 Easy) | Ours | 49 GB | 623 s |

Same weights as `minimax-h3-easy` plus the 3D latent upscaler, 659 MB. It writes
the first pass and a latent-upscale refine. A pixel-resize refine is wired in
alongside it but ships bypassed, the way upstream has it; switch the two over to
compare the two ways of adding detail.

It has its own profile rather than sharing one with `minimax-h3-easy` so each
lane can be run on its own. Two MiniMax lanes back to back is what takes this
machine down.

The latent refine is the expensive half: the lane takes 623 s against 263 s for
the plain segments. Free memory once bottomed at 1.5 GiB here; on core v0.46.2 it
stays above 53 GiB. Run it on its own all the same.

Both templates use 73 frames of motion context between segments, the most the
node takes, instead of the pack's 22. In a 30 s text-to-video test of three 10 s
segments, 73 kept one subject where 22 let a second appear, for about a quarter
more time. 22 is faster and enough for short segments. For long image to video
it did not help: the picture is a reference, not the first frame, and the subject
still drifted.


### MiniMax H3 Easy video refine

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Re-render an existing video at higher detail | `minimax-h3-easy-video-refine` | Video Refine (MiniMax H3 Easy) | Ours | 49 GB | 943 s |

Takes a video in rather than generating one, so it is not limited to H3 output;
any clip works. Ships pointed at `minimalist_sky_view_lounge.mp4`, which its
profile downloads, and `example.png`, which ComfyUI ships in `input/`. Same
weights as `minimax-h3-easy-refine`.

Like that one it carries a pixel-resize branch bypassed alongside the
latent-upscale branch, and it gets its own profile so the lane runs alone.

The lane feeds it `minimalist_sky_view_lounge.mp4`, 1280x704 and 4.8 s, and gets
back 2560x1408 over the same 4.8 s with the audio intact, so the upscale is a real
2x rather than a re-encode. It is the slowest thing in the catalogue at 943 s;
budget twenty minutes and do not run anything else while it works.


### Open-H3-Regenerate-2K-IC, H3 clips redrawn at 2K

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Redraw a 768P H3 clip at 2560x1440 in 3 steps, faces, lip sync and text kept | `open-h3-regenerate-2k-ic` | Video Refine 2K (Open-H3 IC) | Ours | 54 GB | 1436 s |

NVlabs' in-context refiner, through slmonker's community port
(ComfyUI-OpenH3Regenerate2KIC, Apache-2.0 nodes). It redraws the draft with the
draft itself as reference, so faces, mouths and lettering stay where they were,
and copies the draft's audio. The template runs on the H3 files this repo
already has (the pruned int8 Ref2VA model, the NVFP4 text encoder, the fp16
video VAE and the 3D latent upscaler) plus three LoRAs: the IC LoRA in ComfyUI
layout, drbaph's HyperFlow 8-step conversion and the LMS LoRA. The draft needs
at least 113 frames at 24 fps, and at 2560x1440 at most 124 here: 243 and 362 frames ran out of memory. On the 1280x720 sample, a real clip, the face
and motion stayed the draft's with more hair and skin detail; 124 frames took
24 minutes with 43 GiB lowest available memory. The weights are under the H3
community licence.

### LTX 2.0, fast video, distilled or full quality

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Text to video, distilled (quickest) | `ltx-2.0-t2v-distilled` | `video_ltx2_t2v_distilled` | Template | 64 GB | 80 s |
| Image to video, distilled | `ltx-2.0-i2v-distilled` | `video_ltx2_i2v_distilled` | Template | 64 GB | 105 s |
| Text to video, full dev checkpoint | `ltx-2.0-t2v-full` | `video_ltx2_t2v` | Template | 71 GB | 165 s |
| Image to video, full dev checkpoint | `ltx-2.0-i2v-full` | `video_ltx2_i2v` | Template | 72 GB | 165 s |
| Image to video with the detailer LoRA | `ltx-2.0-v2v-detailer` | Image to Video with Detailer LoRA (LTX 2.0) | Ours | 88 GB | 340 s |
| Video guided by canny edges | `ltx-2.0-iclora-all-distilled` | Canny to Video (LTX 2.0) | Ours | 59 GB | 255 s |
| Video guided by a depth map | `ltx-2.0-iclora-all-distilled-ref0.5` | Depth to Video (ltx 2.0) | Ours | 61 GB | 275 s |
| Video guided by a pose sequence | `ltx-2.0-iclora-all-bundled` | Pose to Video (LTX 2.0) | Ours | 61 GB | 300 s |

The three control templates take a source video and a first frame. Canny and
Pose draw their control from the video first, edges with core's Canny node and
poses with SDPose, whose 1.8 GB model the pose profile downloads; Depth
estimates depth inside its blueprint with Lotus. Upstream's Depth to Video
blueprint started its first sampling stage from the depth map instead of the
first frame, which turned the clip into a grey clay render, and passed its
height setting to the audio VAE loader; the `dgx-state` fork fixes both. The
Canny and Depth profiles download the dev checkpoint, Gemma encoder and
distilled LoRA those blueprints load, and no longer the distilled checkpoint,
second Gemma encoder and union LoRA nothing in them used.

Image to Video with Detailer LoRA is a copy of core's `video_ltx2_i2v_lora`,
whose subgraph lost the link to its video output in template package 0.11.114.
The copy restores it and loads the detailer LoRA. Delete it once upstream
fixes the template.

### LTX 2.3, newest generation, 22B

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Text to video, two-stage distilled | `ltx-2.3-t2v-i2v-two-stage-distilled` | Text to Video (LTX-2.3) | Ours | 60 GB | 135 s |
| Image to video, single stage | `ltx-2.3-t2v-i2v-single-stage-distilled-full` | Image to Video (LTX-2.3) | Ours | 60 GB | 150 s |
| Aligned control (canny, depth, pose) via IC-LoRA | `ltx-2.3-iclora-union-control-distilled` | `video_ltx2_3_ic_lora` | Template | 61 GB | 190 s |
| Animate an image along drawn motion tracks | `ltx-2.3-iclora-motion-track-distilled` | Motion Track to Video (LTX-2.3) | Ours | 60 GB | 160 s |
| SDR video to HDR, saved as EXR frames | `ltx-2.3-iclora-hdr-distilled` | Video SDR to HDR (LTX-2.3) | Ours | 60 GB | 225 s |
| New speech for a talking clip, lips to match | `ltx-2.3-iclora-lipdub-two-stage-distilled` | Video Dubbing (LTX-2.3 Dub-It) | Ours | 63 GB | 463 s |

Core's IC-LoRA template feeds the union-control LoRA a depth, canny or pose
video. The other three IC-LoRAs each need a guide of their own, so their
profiles come with Lightricks' official examples from ComfyUI-LTXVideo, bundled
here with the sample input each one was made for:

- **Motion Track to Video** animates an image along splines drawn in the LTX
  Sparse Track Editor. The `tracks` video it also saves shows the guide the
  LoRA follows.
- **Video SDR to HDR** writes its result as half-float EXR frames to
  `output/output/hdr_exr3/`, 336 MB for the 121-frame sample. The MP4 it saves
  is the linear result clipped to SDR, so it looks dark with hard highlights;
  open the EXR frames in an HDR viewer such as DJV.
- **Video Dubbing** replaces the speech in a clip with the line written in the
  prompt, in the speaker's own voice, and moves the lips to match. Lightricks
  renamed the LipDub LoRA to Dub-It without changing the file; the profile
  keeps its old name. Its second stage renders at 1920x1088 and bottoms out
  near 20 GiB available, so run it on a quiet machine. The workflow encodes
  the source audio, which fails on a core without the fix in
  [troubleshooting.md](troubleshooting.md#audio-encode-fails-with-a-dtype-mismatch).

### LTX 2.5, 22B, joint audio and video

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Text, image or first/last frame to video, with audio | `ltx-2.5-distilled` | `video_ltx2_5_t2v`, `_i2v`, `_flf2v` | Template | 41 GB | 100 s |
| Same, NVFP4 transformer, 3 GB smaller on disk | `ltx-2.5-distilled-nvfp4` | Text to Video (LTX-2.5 NVFP4) | Ours | 38 GB | 90 s |
| Upscale any existing video 2x, no generator needed | `ltx-2.5-latent-upscale` | Video Upscale (LTX-2.5 Latent 2x) | Ours | 2.3 GB | 160 s |
| Timeline editor: multi-shot sequencing, per-segment prompts | `ltx-2.5-director` | LTX Director 2 (LTX-2.5) | Ours | 38 GB | GUI only |
| Place up to 50 keyframes at chosen frames | `ltx-2.5-sequencer` | Shot Sequencer (LTX-2.5) | Ours | 41 GB | 100 s |
| A picture that speaks a recorded line; the audio drives the video | `ltx-2.5-a2v` | Audio to Video (LTX-2.5) | Ours | 45 GB | 386 s |
| A clip that keeps characters, props and set from one reference sheet | `ltx-2.5-ingredients` | Reference Sheet to Video (LTX-2.5 Ingredients) | Ours | 46 GB | 191 s |
| 30 s from a start picture with sound, the subject held to the end | `ltx-2.5-long-i2v-sound` | Image to Long Video with Sound (LTX-2.5) | Ours | 46 GB | 26 min |
| People removed from a clip, the empty scene left behind | `ltx-2.5-clean-plate` | Remove People from Video (LTX-2.5 Clean Plate) | Ours | 45 GB | 120 s |
| A grayscale alpha matte of a clip, hair and smoke included | `ltx-2.5-alpha-matte` | Video Alpha Matte (LTX-2.5 Alpha Gen) | Ours | 46 GB | 115 s |
| Sound effects for a silent clip, generated to match the picture | `ltx-2.5-foley` | Add Sound to Video (LTX-2.5 Foley) | Ours | 45 GB | 51 s |

LTX 2.5 conditions on Gemma 4, so it needs ComfyUI 0.35.0 or newer. Core ships
the three templates and matching blueprints, all pointing at the int8-convrot
transformer, which is what `ltx-2.5-distilled` provisions. The NVFP4 build is
17.4 GB against 20.0 GB and no core template references it, so it gets a bundled
copy with the loader switched, the same arrangement as Krea 2 and Ideogram
NVFP4. Both profiles share the Gemma 4 encoder, both VAEs, the prompt enhancer
and the spatial upscaler, so the second costs only its transformer.

Output is 1280x704 at 24 fps, about 5 seconds, with a stereo track, so it is
both higher resolution and roughly half the time of MiniMax H3.

NVFP4 saves 3 GB on disk and measured a little faster than int8 here, 90 s
against 100 s. Only the transformer differs.

`LTX Director 2 (LTX-2.5)` is the timeline editor from
[WhatDreamsCost-ComfyUI](https://github.com/WhatDreamsCost/WhatDreamsCost-ComfyUI)
(GPL-3.0), converted off LTX 2.3: `DualCLIPLoader` becomes a single `CLIPLoader`
because 2.5 folds the text projection into its Gemma 4 encoder, the transformer,
both VAEs and the upscaler move to 2.5 builds, and the KJNodes latent-preview
pair is gone because it needed a 2.3-only tiny VAE. The derived file is GPL-3.0
and carries its attribution in a note inside the workflow.

`Shot Sequencer (LTX-2.5)` is core's own `video_ltx2_5_i2v` with one node
swapped: the stage-1 `LTXVImgToVideoInplace` becomes `LTXSequencer` from the same
GPL-3.0 pack, which places up to 50 keyframes into the video latent at chosen
frames. It ships with a single keyframe at frame 0, behaving like plain image to
video; raise `num_images` and set `insert_frame_N` to sequence shots. Everything
else is core's verified two-stage chain, so it uses the int8 transformer and
needs no assets beyond `ltx-2.5-distilled`; `ltx-2.5-sequencer` is an alias of
that profile.

Two constraints are worth knowing before rewiring it. The Sequencer must sit
before `LTXVConcatAVLatent`, because 2.5's combined audio+video latent is a
NestedTensor and the node calls `.clone()`. And `LTXDirectorCropGuides` has to
run after each sampler stage: the Sequencer appends keyframe tokens to the
latent, the stage-2 upscale changes the spatial resolution, and without cropping
the sampler rejects the token count.

`LTX Director 2 (LTX-2.5)` has no smoke lane. `LTXDirector` carries 23 widget values across 11 required
and 12 optional inputs, several link-converted, so the headless UI-to-API
conversion in `wf_smoke.py` maps them positionally and shifts. The upstream
workflow fails the same way for the same reason, so this is the node's design
rather than something the conversion introduced. The ComfyUI frontend builds the
prompt from its own widget model and is unaffected, which is why the row reads
GUI only.

`ltx-2.5-latent-upscale` is the cheap one: the video VAE and the spatial
upscaler only, 2.3 GB and no transformer. It takes a video file, snaps it to a
multiple of 32, upscales the latent 2x and re-muxes the original audio, so it
works on output from any model. Aimed at MiniMax H3, whose `ref2v` carries
identity and voice from references and has no LTX equivalent, but whose 864x480
is below what LTX 2.5 generates natively. Adapted from
[Peter Duncan's MiniMax H3 + LTX 2.5 upscaler workflow](https://github.com/peterducan-hub/PeterDuncan_Comfyui),
rebuilt on core nodes because the original needs eleven node types this repo
does not install.

It decodes in tiles, with the settings core's LTX 2.5 templates use. Decoding
the doubled video in one piece took available memory down to 16 GiB; in tiles it
stays above 80 GiB, for 6 s more run time.

Image to Long Video with Sound is Reference Sheet to Video with the start picture
used both as the held reference and as frame 0, at 30 s: MovieRoll's "sink" idea
on LTX-2.5. On the taxi sample the car kept its shape and markings for all 30 s
and the camera tracked it steadily, with a street soundtrack; the plain Shot
Sequencer at 30 s changed the car's model instead. 26 minutes, 960x544, 63 GiB
lowest available. Against MovieRoll's Image to Long Video it adds sound and a more
photographic light, but is slower and no livelier. At 60 s in one pass it took 73
minutes with 28 GiB lowest available; the car kept its door logo to the end, which
MovieRoll's did not, the sound stayed even, and the light turned dimmer and hazier
in the second half. Chaining two 30 s runs (the second opening on the first's last
frame, with a sheet of the picture and frames at 10 s, 20 s and 30 s as its
reference) took 52 minutes but changed the colour grade and the scene after the
join, and its sound dropped 8 dB there. Its First frame step also
works in Reference Sheet to Video now (off there): the `bypass` and
`img_compression` inputs of Lightricks' Preprocess subgraph are wired to nothing.

Audio to Video, Reference Sheet to Video, Remove People from Video and Video
Alpha Matte are Lightricks' own LTX-2.5 example graphs from ComfyUI-LTXVideo
(LTX-2 Community License), changed in the same ways: the int8 transformer and
Gemma 4 encoder instead of bf16, 31 GB less; no LTX API prompt path, which
needs a paid key and whose encoder node expects a checkpoint name these files
do not have; and sample inputs, so each runs as opened. The last three load
the IC-LoRAs Lightricks has since published for 2.5, where the examples still
pointed at 2.3 builds or at a deblur LoRA. On the `ltx-2.5-distilled` stack
each costs only its LoRA and sample input, at most 1.3 GB. Each template's note
names its source, its licence and every change. The LoRAs are gated; accept
them as [models.md](models.md#gated-models) lists.

Add Sound to Video takes its recipe and prompts from RuneXX's LTX-2.3 Foley
workflow and loads Lightricks' LTX-2.3 Foley V2A LoRA. It is rebuilt on core
nodes: the clip is encoded and frozen with a zero noise mask, the audio is
generated in eight distilled steps, and the original frames go out with the new
track. RuneXX runs the 2.3 dev model at 30 steps; this runs the 2.5 distilled
model, since LTX-2.5 accepts most 2.3 LoRAs. The track is as loud as the prompt
describes: a cloth wiping an apple in a light breeze came back near silent,
the sample's armour and metal claws at -15 dBFS.

LTX 2.5 loads a 15 GB text encoder and a 21 GB transformer. On the v0.38 core
its lanes bottom out at 52 to 56 GiB available, about where MiniMax H3 sits at
43 to 61 GiB. The lowest floors in the catalogue are Video Dubbing's, near 20
GiB available, and the BFS LTX-2.3 edits', 24 to 27 GiB; give those a quiet
machine, and see
[troubleshooting.md](troubleshooting.md#memory-stays-used-after-a-run).

Weights are [Lightricks/LTX-2.5](https://huggingface.co/Lightricks/LTX-2.5),
which is gated. Accept the licence on that page with the `HF_TOKEN` account or
every file 403s. Approval is instant, but it is not automatic.

### HunyuanVideo

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Image to video via the Leapfusion LoRA | `leapfusion-hunyuanvideo-i2v` | `leapfusion_hunyuuanvideo_i2v_native_testing` | Node example | 29 GB | 6 min |
| One long shot of 10 to 60 s from a prompt, people and place kept the whole way | `movieroll-t2v` | Text to Long Video (MovieRoll) | Ours | 46 GB | 15 min |
| The same from a start picture, which stays the first frame and in the cache to the end | `movieroll-i2v` | Image to Long Video (MovieRoll) | Ours | 46 GB | 15 min |

Tencent's MovieRoll is HunyuanVideo 1.5 distilled for long single shots: one prompt gives 10 to 60 s at
864x480, 24 fps, no sound. The template pack's MovieRoll nodes run it on core's HunyuanVideo 1.5 model: a
window of five chunks at five noise levels moves on one chunk per model call, and finished chunks go to a
cache the later ones read. The nodes follow Tencent's sampler: on 129 frames their latents are as close to
Tencent's as Tencent's own sampler is to itself with another attention kernel. Over 30 s such rounding
differences change the motion, not the scene or the people. 30 s took 13 to 15 minutes here with 36 GiB
lowest available memory. The cache is rebuilt from five chunks once it holds 18, so it does not grow with
length: image to video at 60 s took 27 minutes with 34 GiB lowest available. The 33 GB fp32 file loads in bf16.

Image to video uses MovieRoll's i2v weights. The start picture is VAE-encoded into one latent frame, the
first of the video, and goes into the cache before the first chunk, so every chunk reads it; the model has
no separate image encoder. Its context noise is 0, as in its config. Checked against Tencent's sampler: the
start frame is exact, the encode within 0.05 %, single model calls within Tencent's own rounding spread.
30 s took 15 minutes here with 32 GiB lowest available memory; the taxi of the sample stays the same car to
the end while the street changes around it. At 60 s it stays a yellow taxi, but by the last seconds its door
logo and roof sign have changed shape: the start frame holds the scene, not small markings.

Both templates carry a full-quality group, off by default: MiniMax H3 redraws the draft at 2x in 10 s
segments with latent-guided continuity, from the same prompt. Switch it on once a draft is worth keeping;
ComfyUI reuses the draft it already made. The group first unloads the draft's models; without that the
refine ran down to 3 GiB available. On the 30 s draft it added about 40 minutes, 15 GiB lowest available,
and kept the person, pose and motion with sharper eyes, skin and hair; small objects can change shape a little. Of the refiners
compared on that draft, the LTX-2.5 latent 2x only enlarged and smoothed, and Open-H3 2K, at its 124-frame
limit in six parts (2 h 21 min), stayed faithful but added little detail to a 480p draft.

Licence: Tencent Hunyuan Community License, which does not apply in the EU, the UK and South Korea; the
nodes follow Tencent's code, so they carry the same licence (`licenses/` in the pack).

### PAN 2, a world model

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| What happens next in a picture: a start image and a description of the action give a 5 s video | `pan2-i2v` | Image to Video (PAN 2) | Ours | 45 GB | 28 min |

MBZUAI's PAN 2 (29B, Apache-2.0), native in ComfyUI. It reads a structured
world-state caption, not a free prompt, so the template puts a caption writer
in front: Qwen3.5 9B through Generate Text, with the caption policy from
ifm-ai/PAN2. Write the request in plain English; to write a caption by hand,
follow that format and connect it to **Positive**. The negative is PAN 2's
fixed template. Leave the start image unconnected for text to video.

Settings are the model card's: 1248x704, 24 fps, 50 steps, CFG 2.5. The card's
default is 241 frames (10 s); the template makes 121 (5 s), which took 28
minutes here with 51 GiB lowest available memory, so 10 s takes about an hour.
No sound. The sample request walks into the living room of the start picture
and past a cat on the sofa; the room stays consistent and the cat appears where
the request puts it.

### Video editing with LTX-2.3 task LoRAs

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Add, remove or replace things in a clip, or restyle it, from one sentence | `bfs-ltx-2.3-edit-anything` | Video Edit Anything (LTX-2.3) | Ours | 62 GB | 250 s |
| Anime to live action and back, on an existing clip | `bfs-ltx-2.3-style-swap` | Video Style Swap (LTX-2.3 Anime2Real) | Ours | 61 GB | 306 s |
| Repaint a masked region of a clip | `bfs-ltx-2.3-inpaint` | Video Inpainting (LTX-2.3 Masked) | Ours | 61 GB | 255 s |
| Same, driven by a reference image | `bfs-ltx-2.3-masked-ref-inpaint` | Video Inpainting with Reference (LTX-2.3) | Ours | 61 GB | 261 s |
| Swap the head in a clip, keeping the performance | `bfs-ltx-2.3-head-swap` | Video Head Swap (LTX-2.3) | Ours | 62 GB | 225 s |

Rebuilt from [ComfyUI-BFSNodes](https://github.com/alisson-anjos/ComfyUI-BFSNodes)
by Alisson Anjos onto the same LTX-2.3 chain as
`ltx-2.3-t2v-i2v-two-stage-distilled`, so all five share one base checkpoint and
differ only by a 0.3–1.3 GB task LoRA. Where a task has more than one published
capture the profile provisions both and the template loads the higher-fidelity
one; switch on the LoRA node.

Edit Anything, Style Swap and the two inpainting templates add the clip as a
guide in both stages and crop it off after each, as BFS's own graphs do; the first
versions pinned the clip's frames into the video and gave it back unchanged. Edit
Anything wants its prompt in the form it was trained on (Add, Remove, Replace or
Convert ...); weather changes such as "make it snow" do nothing. The reference
inpainting puts its picture in a strip beside every frame with ComfyUI-BFSNodes'
Reserved Region Frame Composer.

A sixth profile, `bfs-ltx-2.3-multishot`, is waiting on upstream weights.

## Speech

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Conversations between up to 4 characters, voices cloned from samples [^h] | `vibevoice-large` | Text to Speech (Multi-Character Conversation) | Ours | 18 GB | 215 s |
| Same, on the small model | `vibevoice-1.5b` | Text to Speech (Multi-Character Conversation) | Ours | 5 GB | 60 s |
| A voice described in words rather than sampled | `ltx-2.3-tts-prompted-voice` | Text to Speech (LTX-2.3 Prompted Voice) | Ours | 60 GB | 95 s |
| Both at once: describe one voice, clone the rest, run the conversation [^h] | `tts-prompted-conversation` | Text to Speech (Prompted Voices to Conversation) | Ours | 78 GB | 311 s |
| A voice described in words from a small model, 10 languages | `qwen3-tts-voice-design` | Text to Speech (Qwen3-TTS Voice Design) | Ours | 4.5 GB | 45 s |
| A voice described in words, 9 languages, no Finnish | `ming-3-tts-voice-design` | Text to Speech (Ming 3.0 Voice Design) | Ours | 3.0 GB | 15 s |
| A script for up to 4 voices, with each line's timing for subtitles, 9 languages | `ming-3-tts-script` | Text to Speech (Ming 3.0 Script) | Ours | 3.0 GB | 11 s |
| Speech in a sampled voice, 23 languages, Finnish from a Finnish fine-tune | `chatterbox-multilingual` | Text to Speech (Chatterbox Multilingual) | Ours | 5.3 GB | 15 s |
| Speech in a cloned voice, 23 languages, 44.1 kHz | `audio8-tts` | Text to Speech (Audio8 Voice Clone) | Ours | 4.6 GB | 40 s |
| Two people in a picture speak a script, subtitles included | `talking-characters` | Talking Characters with Subtitles | Ours | 55 GB | 571 s |
| Subtitles for any video, the default: transcript, .srt and a burned-in copy, 40 languages, Finnish included, recordings up to an hour; Parakeet's word times in the 25 European languages | `nemotron-3.5-transcribe` | Subtitles from Speech (Nemotron 3.5) | Ours | 22.1 GB | 40 s |
| Same with a smaller model, 100 languages, for those Nemotron lacks or when memory is short | `whisper-subtitles` | Subtitles from Speech (Whisper large-v3) | Ours | 3.1 GB | 35 s |
| A voice cleaned of noise, music and room sound, and what was removed | `voice-isolator` | Clean Up Voice (Inworld Voice Isolator) | Ours | 0.3 GB | 10 s |
| Two people talking over each other, split into one track each | `speech-separation` | Separate Two Speakers (MossFormer2) | Ours | 0.7 GB | 10 s |

Pick by what you have. [VibeVoice](https://github.com/Enemyx-net/VibeVoice-ComfyUI)
does real multi-speaker dialogue (`[1]:`/`[2]:` script, up to four voices,
`[pause:800]` tags) but every voice needs an audio sample. LTX-2.3 can be told
what a voice sounds like ("low, hoarse, soft Edinburgh accent") but renders one
utterance at a time at video-model cost. The third template renders speaker 1
with LTX-2.3 and hands that clip to VibeVoice as the clone source, with speakers
2 to 4 on ordinary Load Audio nodes. Qwen3-TTS Voice Design also works from a
description, at a fraction of LTX-2.3's size, in Chinese, English, Japanese,
Korean, German, French, Russian, Portuguese, Spanish and Italian.

Chatterbox Speech, a node of the template pack, runs Resemble AI's multilingual
Chatterbox or Finnish-NLP's
[Chatterbox-Finnish](https://huggingface.co/Finnish-NLP/Chatterbox-Finnish)
fine-tune of it, picked in its `model` widget; both are MIT. Read back with
Whisper large-v3, six Finnish sentences in three voices came out at 1.9 %
character errors from the fine-tune and 5.4 % from the multilingual model, so
the Finnish templates start on the fine-tune. A second run on 2026-11-23, six
other sentences in three voices, scored the fine-tune at 0.3 % and Audio8 at
5.7 %. Audio8 slipped most on vowel length ("tuulei" for "tuulee") and long
compounds ("Kaavinkaiten" for "Kahvinkeitin"), so Chatterbox-Finnish stays the
Finnish default and Audio8 is for the other languages.

Ming 3.0 (inclusionAI, MIT, through Nynxz/ComfyUI-MingTTS) designs a voice from
a description or picks one of its built-in voices (5 English, the rest
Chinese), with emotion, speed, pitch, dialect or free-form direction. Its
script node voices each line in turn and returns a timeline of when each line
starts and ends. Both clips read back word for word in English. It speaks
Chinese, English, German, Spanish, French, Korean, Japanese, Sichuanese and
Cantonese, not Finnish.

Audio8 (Edge0's Audio8-TTS-Realistic-Air, 0.6B, Apache-2.0, through
NidAll/ComfyUI-Audio8) clones a voice from a clip and its exact words. The
template cuts the reference to 10 seconds and transcribes it with Whisper
large-v3; correct the transcript by hand if Whisper misheard.

The Voice Isolator node runs Inworld's offline Voice Isolator v1 (64M, 48 kHz,
Apache-2.0) and returns the voice and the removed background, which add up to
the input. Use it on a reference voice before cloning. On Inworld's noisy
sample it removed the noise; Whisper large-v3 read that clip word for word
with and without it. Do not put it in front of speech to text by default: on
3 minutes of clean Finnish (FLEURS) it raised Whisper's character errors from
2.7 % to 10.3 % (Nemotron unchanged at 6.3 %), as quiet syllables went with the
noise. Other people talking in the background are voices too, so it keeps them:
with four English speakers mixed in at 5 dB, Whisper went from 75 % to 54 % and
Nemotron from 66 % to 91 % errors, neither usable.

Separate Two Speakers is for that case with two voices: it splits a recording of
two people talking over each other into one track each, with MossFormer2 from
Alibaba's ClearerVoice-Studio (Apache-2.0, model code vendored in the template
pack). The model was trained on short mixtures, so the node works in 20 s
windows overlapping by 4 s and keeps each speaker on the same track from window
to window; the whole file at once came out much worse. On 3 minutes of Finnish
read speech with an English speaker over it at the same level, the Finnish
track came out at 18 dB SI-SDR (the mix: -4 dB), the same voice on the same track
throughout, and the character errors fell from 74 % to 27 % with Nemotron and
from 82 % to 22 % with Whisper (clean: 6 % and 3 %), in 30 s. It compared better
than TIGER (+6 dB, 42 % and 33 %) and SepFormer, whose speakers swapped tracks.
None of the three separates four voices at once. The output is 16 kHz. The
Voice Isolator after it made the errors worse (29 % and 31 %): it removes noise,
not other voices, and takes quiet syllables with it.

The node uses the Chatterbox code in filliptm's ComfyUI_Fill-ChatterBox but
samples with upstream Chatterbox's alignment check, which ends a line once the
text has been read. That pack leaves the check out, since it needs attention
weights that SDPA does not return, and its multilingual node then talked on
after the text: in the same read-back test it scored 45 to 207 % word errors in
Finnish, English and Swedish, because the added words count as errors. With
the check the multilingual model scored 12, 0 and 4 %. The node runs the model
on eager attention while it samples.

Talking Characters with Subtitles chains the others. Qwen3-TTS designs a voice
for each character from a description, Chatterbox Speech speaks each line of
the script in that voice, the template pack's Dialogue Script and Join Dialogue
nodes split the script into lines and join the clips, and the LTX-2.5 audio to
video graph makes the picture speak the result. The subtitles come from the
script and the clip lengths, so their text and timing are exact. The sample
script is Finnish; Qwen3-TTS has no Finnish, so the voices are designed in
English. Join Dialogue stops the run when a clip comes back empty or far longer
than its line, before the video model is asked for a runaway length.
Recordings of real voices can replace the designed ones with one switch.

Subtitles from Speech is for audio without a script. The default is the
Nemotron template: NVIDIA's Nemotron 3.5 Transcribe 30B-A4B, run by the
`nemo-speech` CLI of NeMo-Speech.cpp, which `Dockerfile` builds into the image.
It writes punctuation and capitals, knows 40 languages and takes recordings up
to an hour. The node frees ComfyUI's models first and needs about 21 GB while it
runs. Its own word times drift on long recordings, so in the 25 European
languages Parakeet knows, with the language named, the node gives Nemotron's
text Parakeet's times (the profile provisions Parakeet too; the node's
**word times** switch keeps Nemotron's own). Where the two transcripts are far
apart, as when Nemotron leaves out a passage said twice, Parakeet's words are
kept there. The Whisper template is the same graph with Whisper large-v3, for the
languages Nemotron lacks or when memory is short. The Word Timestamps to
Subtitles node groups the words into lines. Burn In Subtitles draws with DejaVu
Sans, so burned-in text covers Latin, Greek and Cyrillic; Chinese, Japanese and
other scripts need the .srt.

On 12 minutes of Finnish read speech from the FLEURS dev set (59 sentences,
women and men), as one recording:

| | CER | WER | CER without numbers | Time |
| --- | ---: | ---: | ---: | ---: |
| Nemotron 3.5 Transcribe, AD-NVFP4 | 4.5 % | 13.1 % | 2.1 % | 50 s |
| Whisper large-v3 | 6.9 % | 14.4 % | 6.8 % | 334 s |

Nemotron writes numbers as words where FLEURS has digits, hence the third
column. Whisper's errors on the long recording are its known long-form ones:
loops, a "kiitos kun katsoit videon" from nowhere, text repeated across 30 s
windows; on short clips it does better (1.89 % in the
[BuzzASR](https://arxiv.org/abs/2609.09554) comparison). On a 4.5 minute
Finnish TV clip both tracks stay in sync with the speech. Whisper ran its 30 s
windows in batches of 8 until this test, which took over 80 GB on two minutes
of speech; it runs them one at a time now.

t a time now.

These add two node packs: filliptm's ComfyUI_Fill-ChatterBox (MIT), for its
Chatterbox code, and 1038lab's ComfyUI-QwenTTS (GPL-3.0). QwenTTS and the
template pack's two speech nodes download a missing model on first use, so read
the startup log for the profile's downloads rather than trusting a passing lane.
TTS Audio Suite, OmniVoice and 1038lab's QwenASR were left out because they need
transformers 5, which VibeVoice-ComfyUI rules out. kaushiknishchay's
ComfyUI-Qwen3-ASR was tried and dropped: through its Japanese tokenizer, nagisa,
it loads the DyNet library, and with DyNet in the process core's Paint Mesh
node crashes ComfyUI.

`ltx-2.3-tts-prompted-voice` adds no new weights. It reuses the
`ltx-2.3-t2v-i2v-two-stage-distilled` base and reads the audio VAE out of that
checkpoint.

## Audio

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Text to music and song, with lyrics and style tags | `ace-step-1.5-core` | Text to Audio (ACE-Step 1.5) | Ours | 14 GB | 40 s |
| Full songs with lyrics and style tags, up to 5 minutes | `heartmula-oss-3b` | Text to Music (HeartMuLa 3B) | Ours | 21 GB | 145 s |
| Transcribe sung lyrics out of a track [^h] | `heartmula-transcribe` | Lyrics Transcription (HeartMuLa) | Ours | 3 GB | 10 s |

[HeartMuLa](https://huggingface.co/HeartMuLa) is a 3B music model, better than
`ace-step-1.5-core` at vocals and song structure for about 1.5x the disk.
Section markers (`[Verse]`, `[Chorus]`) shape the arrangement; English, Chinese,
Japanese, Korean and Spanish lyrics all work.

The transcription template needs a track you put in `ComfyUI/input/`. The repo
ships no sample audio, so its run time was measured with a supplied clip.

### YuE2, songs planned as a score first

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| A full song from a style prompt and lyrics | `yue2` | `audio_yue2_text2music` | Template | 13 GB | 50 s |
| A new version of an existing song, keeping its melody | `yue2-cover` | `audio_yue2_music_cover` | Template | 13 GB | 45 s |
| A full song on the bf16 weights, from comfyanonymous's test workflow | `yue2-bf16` | Text to Music (YuE2 bf16) | Ours | 13 GB | 70 s |
| Eight takes of a song in one run, to pick from | `yue2-bo8` | Text to Music (YuE2 Best of 8) | Ours | 13 GB | 370 s |

[YuE2](https://huggingface.co/m-a-p/YuE2-3B) is a 3B music model from M-A-P. It
writes a song in two passes: an ABC score first, the melody and optionally the
chords, then the audio, 48 kHz stereo. Style and lyrics are separate inputs, and
section tags in the lyrics (`[Verse]`, `[Chorus]`) set the structure. `full` mode
plans melody and chords; `melody` plans only the melody and is the mode for
covers. The score is plain text: the generate node takes an edited one in its
`abc` input.

The four profiles provision the same files, and any one of them covers all four
workflows. There are four only so that each workflow has its own lane.

Core's two templates load the int8 build of the checkpoint. Ours load the bf16
build, the unquantized weights the model card measures, which is twice the size.

The cover template transcribes the melody of a recording into a score with
SheetSage2, then has YuE2 sing your lyrics over it in a new style. The profile
puts Comfy's sample song, `yue2_reference_song.flac`, in `input/`, which is what
the lane runs on; load your own song in its Load Audio node. The lane's cover
comes back at 101 s against the sample's 100 s.

`Text to Music (YuE2 bf16)` is the test workflow comfyanonymous attached to
[ComfyUI PR #16250](https://github.com/Comfy-Org/ComfyUI/pull/16250), which
added YuE2 to ComfyUI, found through
[AI Search's video](https://www.youtube.com/watch?v=9RtywbN--QE) on YouTube. This
copy loads the bf16 checkpoint and decodes with the regular VAE decoder instead
of the tiled one. It also carries a cover path, bypassed; the note beside it
says how to switch it on.

The model card's headline score is best-of-8: eight candidate songs per prompt,
ranked by a musicality judge, then by prompt adherence, then by phoneme error
rate. ComfyUI has none of those judges, so `Text to Music (YuE2 Best of 8)`
renders the eight candidates in one run and leaves the choice to you. A Seed
List node gives each take its own seed for the score, the music tokens and the
audio, so the takes differ in length as well as sound: the lane's ran from 25 s
to 63 s. All eight are saved together when the run ends.

HeartMuLa's lyrics transcriber, run over the lane outputs, returns the lyrics
almost word for word.

YuE2 and SheetSage2 are licensed CC BY-NC 4.0, non-commercial use only. Nothing
here is gated. Core's templates need ComfyUI 0.36.0 or newer.

### MiniMax Music 3

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| A full song from a structured description and lyrics, up to 5 minutes | `minimax-music-3` | `audio_minimax_music_3` | Template | 14 GB | 200 s |

MiniMax Music 3 plans a song with an 8B language model for the long-range
structure and a 0.6B one for frame-level detail, then renders 32 kHz stereo with
a flow-matching DiT and a Flow-VAE. The template asks for 60 seconds; the model
goes to about five minutes, and run time grows with the length.

It takes a caption and lyrics. The caption works best in the three parts the
template uses: global metadata (genre, BPM, key, mood), vocal details, and
arrangement. Section tags in the lyrics (`[Intro]`, `[Verse]`, `[Chorus]`,
`[Bridge]`, `[Outro]`) set the structure. The same graph is also the
`Text to Music (MiniMax Music 3)` blueprint, whose caption starts empty.

The lane renders the template's 60 s song in 200 s. HeartMuLa's lyrics
transcriber returns its lyrics almost word for word.

The profile provisions the fp16 DiT the template loads. Comfy-Org also
publishes an int8 DiT for small GPUs, which the Spark does not need.

The weights are under the MiniMax-Music3 Community License: commercial use is
allowed for companies under 20 million USD in yearly revenue, and above that
MiniMax sells a commercial licence through Comfy. Nothing is gated.

### MuScriptor, recordings to MIDI

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| A multi-instrument MIDI file from a recording, drums included | `muscriptor` | Audio to MIDI (MuScriptor) | Ours | 5.5 GB | 145 s |

[MuScriptor](https://github.com/muscriptor/muscriptor), from Kyutai and Mirelo,
transcribes a recording into notes. A decoder-only transformer reads the audio
five seconds at a time and writes note events: pitch, start, end and one of 35
instrument groups, drums included. Velocity is not recovered, so every note
comes out at the same loudness. The nodes are
[ComfyUI-muscriptor](https://github.com/jtydhr88/ComfyUI-muscriptor) by
jtydhr88. They need no Python packages beyond ComfyUI's own.

The profile provisions the large model, 1.4B parameters, as
`models/muscriptor/muscriptor-large.safetensors`. The loader also lists `small`,
`medium` and `large` by name. Those download from Hugging Face into its cache
when the workflow runs, outside any profile, so picking `large` there stores the
same weights a second time.

The MIDI file goes to `output/midi/` and the preview node shows its path.
ComfyUI cannot play MIDI; open it in a DAW or MuseScore.

The lane transcribes `yue2_reference_song.flac`, the sample the YuE2 cover lane
uses. The 99.9 s song takes 137 s, slower than real time, and the time grows
with the length of the recording. It comes back as 2380 notes on five tracks:
guitar, drums, voice, bass, and strings in the intro. Note starts line up with
onsets in the audio to within 23 ms, one analysis frame. Loading the weights as
`float16` instead of `auto` saved 4% and wrote the same file, so the template
keeps the default.

The weights are CC BY-NC 4.0, non-commercial use only, and gated: accept the
licence on [MuScriptor/muscriptor-large](https://huggingface.co/MuScriptor/muscriptor-large)
with the `HF_TOKEN` account. Approval is instant. `small` and `medium` are
separate repositories and need their own acceptance. The code is MIT.

## 3D

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Turn one image into an untextured 3D shape (`.glb`) | `hunyuan3d-2.1-core` | Image to Model (Hunyuan3d 2.1) | Ours | 7.3 GB | 50 s |
| Front, side and back views to an untextured 3D shape | `hunyuan3d-2.0-mv-turbo` | `3d_hunyuan3d_multiview_to_model_turbo` | Template | 4.9 GB | 35 s |
| One picture to a textured 3D model with clean geometry | `pixal3d-trellis2` | `3d_pixal3d_trellis2_image_to_model` | Template | 15 GB | 100 s |
| A four-view character sheet to a 3D model | `pixal3d-multiview` | `3d_pixal3d_multi_views` | Template | 9.3 GB | 145 s |
| A game-ready model of about 30,000 triangles with PBR maps | `pixal3d-game-asset` | 3D Game Asset (Pixal3D) | Ours | 15 GB | 70 s |
| A figurine as one solid piece for 3D printing | `pixal3d-figurine` | 3D Figurine for Printing (Pixal3D) | Ours | 15 GB | 135 s |
| Motion capture from a clip: a mesh overlay video and an animated `.glb` | `sam3d-body-mocap` | `utility_sam3d_body` | Template | 5.5 GB | 155 s |

Core's two Pixal3D templates save a model of about 700,000 triangles with PBR
textures, about 65 MB, to `output/3d/`. The weights are Comfy-Org's repackaged
files in [Comfy-Org/Pixal3D](https://huggingface.co/Comfy-Org/Pixal3D), made
from TencentARC's [Pixal3D](https://github.com/TencentARC/Pixal3D) (MIT). The
background cut before it uses BiRefNet, which comes from a separate repository,
[Comfy-Org/BiRefNet](https://huggingface.co/Comfy-Org/BiRefNet). The two
profiles share the TRELLIS.2 VAEs, the DINOv3 encoder and BiRefNet, so the
second costs 5.6 GB. They need the `dgx-state` fork: with `--bf16-vae`,
upstream ComfyUI stops at the texture bake and again at the GLB export with
`Got unsupported ScalarType BFloat16`. See
[3D export fails on bf16](troubleshooting.md#3d-export-fails-on-bf16).

3D Game Asset and 3D Figurine for Printing are core's TRELLIS.2 template with a
different finish, on the same weights. Each has its own profile so its lane
runs on its own. The game asset reduces the mesh to about 30,000 triangles with
2048 px textures; the normal map is baked from the full-detail mesh, so the
surface detail survives, and the sample axe comes out at 16 MB. The figurine
version drops the inner shell that core's remesh leaves inside the model, which
a slicer would print as a second wall, so the result is one piece. It is not
fully watertight: about one edge in a thousand still has a gap, mostly at thin
parts such as a blade, and slicers flag these as errors that most can repair.
ComfyUI writes `.glb` only; convert to STL in Blender or open the file in a
slicer that reads glTF. Its sample picture, a knight figurine, ships with the
template pack.

Image to Model (Hunyuan3d 2.1) is ComfyUI's blueprint of that name with a
picture loader, background removal and a save around it, so it can be opened
from the template browser as well as found in the node search. Without the
background removal, Hunyuan3D models the picture's backdrop as a wall behind
the object; the profile includes BiRefNet for that, 0.4 GB.

Hunyuan3D 2.1 with PBR textures is not here yet: the native paint port, ComfyUI
PR #15020, is still open, and the wrapper packs compile CUDA extensions.

`sam3d-body-mocap` fits a 3D body to each person in a clip with core's SAM 3D
Body nodes and writes the overlay video and a skinned `.glb` with one keyframe
per frame. Set **Build Pose File**'s fps to the clip's: the template's 24 makes
a 30 fps clip play slower. The export runs under `--bf16-vae` without a fork
patch.

## Text

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Text from a prompt in many languages, also about a picture, video or audio | `gemma-4-12b` | Text Generation (Gemma 4 12B) | Ours | 12 GB | 15 s |
| Finnish text without the grammar slips of multilingual models | `poro-2-8b` | Text Generation (Poro 2 8B) | Ours | 16 GB | 126 s |

Core ComfyUI's Generate Text runs Gemma 4 itself. Google's 12B instruct model
(Apache-2.0), in Comfy-Org's int8 build, writes about 17 tokens a second here
and reads pictures, video and audio as well as text. It is not the Gemma 4 file
LTX-2.5 uses as its text encoder: that one is fine-tuned for LTX, and as a chat
model it returns letter salad.

In Finnish, Gemma 4 12B made grammar mistakes in every text it wrote
("kurkkukipuon", "Olemaan hyväksi"). LumiOpen's Poro 2 8B Instruct, Llama 3.1
8B trained further on Finnish and English (Llama 3.3 Community Licence), wrote
the same dialogue and word list in correct Finnish when it was asked in
Finnish; asked in English, its Finnish is poor. Core cannot run it, so the
template pack's Generate Text (Transformers) node runs it through transformers
from a model folder in `models/LLM/`. It loads in about 1.5 minutes and writes
7 to 9 tokens a second. Both models wrote wrong grammar tables, so check any
rule they state.

## Utility

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Depth maps of pictures, the recommended one: cleanest edges here; 10 s a photo once loaded | `iris-z-small-depth` | Image to Depth (Iris-Z small) | Ours | 19 GB | 146 s |
| Fast depth maps, for video frames and as control input | `lotus-depth-support` | Image Depth Estimation (Lotus Depth) | Ours | 2 GB | 5 s |
| Background removal tuned for glass, glow, camouflage, text and print designs | `lucida-background-removal` | Remove Background (Lucida) | Ours | 0.9 GB | 5 s |
| Smoother motion by frame interpolation (FILM) | `frame-interpolation-film` | `utility_video_frame_interpolation` | Template | 0.1 GB | 111 s |
| Video upscale and restoration, SeedVR2 3B int8 | `seedvr2-video-upscale` | `utility_seedvr2_3b_int8_upscale_video` | Template | 4.0 GB | 356 s |
| Video upscale and restoration 2x in one step, RelayVSR | `relayvsr-x2` | `utility_relayvsr_video_x2_upscale` | Template | 5.3 GB | 20 s |
| Same at 4x | `relayvsr-x4` | `utility_relayvsr_video_x4_upscale` | Template | 5.3 GB | 61 s |
| A pose-guide video from a clip: a 2D skeleton with hands on black | `sam3d-body-pose-guide` | Video to Pose Guide (SAM 3D Body) | Ours | 5.5 GB | 150 s |
| Same with FAB, 4x faster, its own person detector, non-commercial weights | `fab-pose-guide` | Video to Pose Guide (FAB) | Ours | 6.1 GB | 35 s |

Image to Depth (Iris-Z small) was compared with Lotus and core's Depth Anything 3
and MoGe blueprints on five sample photos (figurines, a staircase interior, the
taxi street, a lounge, a puppy). Iris-Z gave the cleanest object edges, with no
halo; Depth Anything 3 haloed around the figurines' heads, MoGe left a dark patch
under the puppy, and Lotus kept the finest detail (a chandelier, chair legs) but
showed grain on plain backgrounds. Iris-Z takes 10 s a photo against 1 to 5 s,
and 18 GB of weights against 1 to 2 GB; the 146 s of the lane is mostly loading.
So Iris-Z is the one to use for pictures, and Lotus stays the fast default inside
the video depth workflows, where 10 s a frame would add about 20 minutes to a
5 s clip.

Lucida is a BiRefNet-HR fine-tune for the mattes the bundled
`Remove Background (BiRefNet)` blueprint struggles with: semi-transparent
objects, camouflaged subjects, text and logos with shadows, illustrations,
stickers, tee designs. Same nodes, different checkpoint, so both can sit side by
side and you pick in the loader.

RelayVSR's factor comes from the weights, so 2x and 4x each have their own pair
of files and profile. On the 576x736 samples, 124 frames, 2x took 20 s and 4x
(2304x2944) 61 s, lowest available memory 88 GiB, with frame rate and audio
kept; SeedVR2 takes 356 s. Both core templates keep the first 5 seconds.

Video to Pose Guide is core's SAM 3D Body template with the render set to
`openpose_2d` on black and the 3D export removed. It feeds pose-driven video
workflows; face dots and the `scail` style are one widget away.

Video to Pose Guide (FAB) swaps SAM 3D Body Predict, SAM 3.1 tracking and
RT-DETR for the template pack's FAB Body Pose node. FAB-L (noahcao/FAB) is a
distilled SAM 3D Body with its own person detector; the node returns core's MHR
pose data, so Face Expression, Smooth and Render are unchanged, and core's SAM 3D
Body model only gives the mesh faces and colours. On the same 5 s clip it took
35 s against 150 s, and the skeletons match frame for frame; the hands are a
little tighter, because FAB has no separate hand pass. The setup fetches FAB's
source at a pinned commit into `models/fab/code/` instead of installing the
package, with MHR's model and SPIN's joint regressor, which no profile entry can
take out of their archives (`fab_fetch.py` in the template pack); the node loads
every plain-data checkpoint with `weights_only=True`. It
needs the SAM 3D Body licence accepted (for one config file) and SMPL 1.1.0
placed by hand ([models.md](models.md#gated-models)). FAB's weights are for
non-commercial research.

[^h]: Checked by hand, not by an automated lane. These workflows need an audio
    file the repo does not ship, so there is nothing for `run_lanes.py` to run
    unattended.

---

## Weights for other nodes

No workflow in this repo uses these yet; the template pack's newer speech nodes,
nodes of your own, or a node pack you mount can. Pick the profile so the weights
are there before ComfyUI starts offline.

| What you get | Profile | Used for | Disk |
| --- | --- | --- | ---: |
| Parakeet TDT 0.6B v3 for NeMo-Speech.cpp (CC-BY-4.0) | `parakeet-tdt-0.6b-v3` | word times that stay right on long recordings, 25 European languages | 0.7 GB |
| Cohere Transcribe 2 (2B, Apache-2.0) for CrispASR | `cohere-transcribe-2` | Cohere Transcribe 2 Speech to Text: 14 languages, 0.8-1.0 % character errors in Arabic, French, Spanish and German, about 4 s for 8 min | 2.3 GB |
| Canary 1B v2 (CC-BY-4.0) and its CTC aligner for CrispASR | `canary-1b-v2` | Canary Speech to Text: 25 European languages, the best Swedish (3.0 %) | 1.7 GB |

Parakeet comes from NVIDIA's own repository. On 12 minutes of Finnish its word
times stayed right to the end, where Nemotron 3.5 Transcribe's drifted by up to
94 s, at 4.6 % character errors in 11 s; Nemotron's text on Parakeet's times
kept the better text and the right times.

---

## Provisioned, not yet hardware-verified

These follow the same rules as everything above: pick the profile, start the
stack, open the workflow. None has a run on a DGX Spark that produced the
output it should, so the Run column is blank; the note under each table says
what is missing.

Promote a row into its category table once `run_lanes.py` and `audit_refs.py`
both pass and the output looks right. Commands in [verifying.md](verifying.md).

### Video editing with LTX-2.3 task LoRAs

| What you get | Profile | Workflow | Type | Disk | Run |
| --- | --- | --- | --- | ---: | ---: |
| Plan a multi-shot clip from one caption plus a keyframe per shot | `bfs-ltx-2.3-multishot` | Multishot ShotPlan (LTX-2.3) | Ours | 60 GB | |

The `LTX Multishot Prompt + Refs` node landed on 2026-08-01 but its
`multishot_strata_r128_v1` LoRA is not published, so the template reports one
missing LoRA and has no smoke lane. The profile provisions the rest of the
stack. Tracked in `scripts/smoke/pending_models.json`.


---

## Choosing quickly

- **A good picture, fast**: `z-image-turbo-core`, or `krea-2-turbo` for nicer
  aesthetics. Prefer the `-nvfp4` variants on Blackwell.
- **Text inside the image**: `ideogram-4`.
- **Editing a photo you already have**: `qwen-image-edit-2511-core`.
- **A depth map of a picture**: `iris-z-small-depth`, 10 s a photo once loaded;
  `lotus-depth-support` (5 s, 2 GB) when speed or memory matters.
- **First video**: `ltx-2.0-i2v-distilled` at 80 s, before committing to Wan 2.2
  at around 10 minutes a clip.
- **Best video quality**: the LTX 2.3 pair, or Wan 2.2 for motion.
- **Long video, 30 s and more in one shot**: `movieroll-t2v` or `movieroll-i2v`, 15 min for 30 s
  at 864x480; the same person, car or room the whole way. For the final version, switch on its H3 refine
  group (+41 min, 1728x960, sharper faces). For a livelier camera, the LTX-2.5 Shot Sequencer at 30 s
  (9 min, 1280x704), but objects drift over that length.
  With sound from a start picture: `ltx-2.5-long-i2v-sound`, 26 min, the subject held to the end; at 60 s
  73 min, small markings still held where MovieRoll's changed (27 min for 60 s).
  Measured on one prompt each, seed 4890.
- **Tight on disk**: image profiles are 12–30 GB, LTX profiles 60–75 GB each.

## Beyond this list

ComfyUI also ships hundreds of upstream templates and 90 blueprints for models
this repo does not provision, including API and cloud nodes. They stay visible
in the template browser and work if you supply the models yourself. The tables
above are the set that is provisioned and verified here.

To re-verify after changing profiles or updating ComfyUI, see
[verifying.md](verifying.md).
