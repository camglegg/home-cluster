# Generating art with FLUX 3 Image Klein on the home ComfyUI server

## Server
- **ComfyUI 0.48:** `http://192.168.0.126:8188`
  - It runs on framework-desktop (Radeon 8060S, 96 GiB of GPU memory).
  - You can reach it only from the home LAN. There's no login.
- **Queue:** ComfyUI runs one job at a time, so jobs from several clients wait their turn.
- **Shared host:** don't change files on the server. To install a model, update the playbook in the home-cluster repo.

## The easy way: `flux3_klein.py`
This script is in this folder (`clients/flux3-klein/` in the home-cluster repo); the server side is set up by `playbooks/local_ai.yml`. It needs only the Python standard library and talks to the ComfyUI API. It:
1. sends the job;
2. waits for it to finish;
3. downloads the PNG;
4. prints JSON with the paths, the seed, the time taken and, if `--upsample` is on, the expanded prompt.

```bash
python3 flux3_klein.py "a treasure chest game item, plain white background" -o chest.png --transparent
python3 flux3_klein.py "misty swamp level, concept art" --model base --width 1344 --height 768 -o swamp.png
python3 flux3_klein.py "a cozy tavern interior" --upsample --seed 42 -o tavern.png
```

| Option | Meaning |
|---|---|
| `--model distilled` (default) | Fast: 16 steps, CFG 1, no negative prompt. Use it for most work. |
| `--model base` | 50 steps, CFG 3.5, supports `--negative`. About 4× slower, but follows instructions more closely and looks more painterly. |
| `--width/--height` | Multiples of 16. The default is 1024×1024. Wide shapes such as 1344×768 work. |
| `--seed` | The same seed and prompt reproduce the same image. If you leave it out, the seed is random and printed. |
| `--batch N` | N images in one job, saved as `name_1.png`, `name_2.png`, and so on. |
| `--upsample` | The 9B prompt upsampler expands a short prompt into a detailed caption first. It adds about 1 min per job. Skip it when your prompt is already detailed. |
| `--transparent` | Cuts out the subject with BiRefNet and saves an RGBA PNG. Prompt for a plain background, which suits sprites and items. |
| `--no-text-guard` | By default the script adds the sentence ComfyUI's templates use: "no text, no logos, no watermark…". This option turns it off, for when you want lettering. |

## Timings, measured at 1024×1024
| Job | Time |
|---|---|
| Distilled, models already loaded | ~35 s; `--transparent` adds a second or two |
| Distilled, first job after the models load | ~100 s |
| Base, 50 steps | ~3 min 10 s for sampling |
| `--upsample` | adds ~55–65 s |

## Prompting tips
- Describe the image in full sentences, like a caption. Cover:
  - the subject;
  - the art style ("stylized hand-painted", "pixel art", "cel-shaded", "isometric");
  - the camera or composition;
  - the palette and lighting.
- For consistent game assets, keep one style sentence and reuse it word for word in every prompt.
- For sprites and items, add "centered, plain white background" and use `--transparent`.

## The raw API, for building your own graphs
These are standard ComfyUI endpoints:
- `POST /prompt` with `{"prompt": <API-format graph>, "client_id": "<uuid>"}` returns `{"prompt_id": ...}`.
- `GET /history/<prompt_id>` returns nothing until the job finishes. After that, `outputs.<SaveImage node id>.images[]` lists `{filename, subfolder, type}` for each image.
- `GET /view?filename=..&subfolder=..&type=output` returns the PNG bytes.
- `GET /queue` lists running and pending jobs. `POST /interrupt` stops the running job.
- `GET /object_info/<NodeClass>` gives a node's inputs. `POST /upload/image` (multipart field `image`) uploads input images, e.g. for editing.
- The built-in templates are listed at `GET /templates/index.json` and served at `GET /templates/<name>.json`, in UI format with subgraphs, not API format.

Model files, all bf16 (the templates default to int8 files that aren't installed, so use these names):

| Part | File | Notes |
|---|---|---|
| Diffusion model, distilled | `diffusion_models/flux3-image-klein-bf16.safetensors` | UNETLoader, weight_dtype `default` |
| Diffusion model, base | `diffusion_models/flux3-image-klein-base-bf16.safetensors` | UNETLoader |
| Text encoder | `text_encoders/qwen3vl_4b_bf16.safetensors` | CLIPLoader, type `flux3` |
| Prompt upsampler | `text_encoders/qwen3.5_9b_flux3_prompt_upsampler_bf16.safetensors` | CLIPLoader `flux3`, then TextGenerateV2. The system prompt is in the template. |
| VAE | `vae/flux2-vae.safetensors` | VAELoader |
| Background removal | `background_removal/birefnet.safetensors` | LoadBackgroundRemovalModel, then RemoveBackground, then InvertMask, then JoinImageWithAlpha |

The graph:
1. `EmptyFlux2LatentImage` and `CLIPTextEncode` (positive and negative) feed `KSampler`, which uses euler / simple.
2. `KSampler` feeds `VAEDecode`, which feeds `SaveImage`.

The server also has image-editing templates, `image_flux3_klein_image_edit` and `image_flux3_klein_distilled_image_edit`, which take one input image and a prompt. They haven't been tested here yet.

## Licence: FLUX Kommunity License
You may use the images commercially in the game only while all of these hold:
- yearly revenue stays under US$5M;
- each image is reviewed by a person, or filtered, for unlawful or infringing content before it's shared;
- AI use is disclosed where the law requires it.

Keep a human review step before any image ships.
