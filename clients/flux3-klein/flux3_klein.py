#!/usr/bin/env python3
"""Generate images with FLUX 3 Image Klein on the home ComfyUI server (framework-desktop).

Standard library only. Examples:
  python3 flux3_klein.py "a treasure chest game item, plain white background" -o chest.png --transparent
  python3 flux3_klein.py "misty swamp level concept art" --model base --width 1344 --height 768 -o swamp.png
  python3 flux3_klein.py "..." --upsample      # let the 9B prompt upsampler expand a short prompt (~1 min extra)

Prints the output path(s), the seed, the time taken and, with --upsample, the expanded prompt.
"""
import argparse, json, random, sys, time, urllib.parse, urllib.request, uuid

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("prompt")
p.add_argument("-o", "--out", default="klein.png", help="output PNG path; batches get _1, _2, ... suffixes")
p.add_argument("--model", choices=["distilled", "base"], default="distilled",
               help="distilled: 16 steps, fast, no negative prompt. base: 50 steps, CFG, negative prompt, ~4x slower")
p.add_argument("--width", type=int, default=1024, help="multiple of 16")
p.add_argument("--height", type=int, default=1024, help="multiple of 16")
p.add_argument("--seed", type=int, default=None, help="random if omitted")
p.add_argument("--steps", type=int, default=None, help="default 16 (distilled) or 50 (base)")
p.add_argument("--cfg", type=float, default=None, help="default 1 (distilled) or 3.5 (base)")
p.add_argument("--negative", default="", help="negative prompt (base model only; ignored at CFG 1)")
p.add_argument("--batch", type=int, default=1, help="images per job")
p.add_argument("--upsample", action="store_true", help="expand the prompt with the FLUX 3 prompt upsampler first")
p.add_argument("--transparent", action="store_true", help="remove the background (BiRefNet) and save RGBA PNGs")
p.add_argument("--no-text-guard", action="store_true",
               help="don't append the 'no text, no logos, no watermark' sentence ComfyUI's templates add")
p.add_argument("--host", default="http://192.168.0.126:8188")
a = p.parse_args()

TEXT_GUARD = (" Absolutely no text, no typography, no letters, no words, no numbers, no logos, no watermark, "
              "no captions, pure imagery only.")
base = a.model == "base"
seed = a.seed if a.seed is not None else random.randrange(2**48)
prompt = a.prompt + ("" if a.no_text_guard else TEXT_GUARD)


def call(path, data=None):
    req = urllib.request.Request(a.host + path, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


g = {
    "unet": {"class_type": "UNETLoader", "inputs": {
        "unet_name": "flux3-image-klein-base-bf16.safetensors" if base else "flux3-image-klein-bf16.safetensors",
        "weight_dtype": "default"}},
    "clip": {"class_type": "CLIPLoader", "inputs": {
        "clip_name": "qwen3vl_4b_bf16.safetensors", "type": "flux3", "device": "default"}},
    "vae": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
    "neg": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": a.negative}},
    "latent": {"class_type": "EmptyFlux2LatentImage", "inputs": {
        "width": a.width, "height": a.height, "batch_size": a.batch}},
    "sample": {"class_type": "KSampler", "inputs": {
        "model": ["unet", 0], "positive": ["pos", 0], "negative": ["neg", 0], "latent_image": ["latent", 0],
        "seed": seed, "steps": a.steps or (50 if base else 16), "cfg": a.cfg if a.cfg is not None else (3.5 if base else 1.0),
        "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
    "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sample", 0], "vae": ["vae", 0]}},
    "save": {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "klein_api"}},
}

if a.upsample:
    # Same upsampler settings and system prompt as ComfyUI's own FLUX 3 Klein template.
    tmpl = json.loads(call("/templates/image_flux3_klein_t2i.json" if base else
                           "/templates/image_flux3_klein_distilled_t2i.json"))
    nodes = tmpl["definitions"]["subgraphs"][0]["nodes"]
    system_prompt = next(n for n in nodes if n["type"] == "PrimitiveStringMultiline" and n["widgets_values"][0])["widgets_values"][0]
    tg = next(n for n in nodes if n["type"] == "TextGenerateV2")["widgets_values"]
    g["upclip"] = {"class_type": "CLIPLoader", "inputs": {
        "clip_name": "qwen3.5_9b_flux3_prompt_upsampler_bf16.safetensors", "type": "flux3", "device": "default"}}
    g["upsample"] = {"class_type": "TextGenerateV2", "inputs": {
        "clip": ["upclip", 0], "prompt": prompt, "max_length": tg[1], "sampling_mode": tg[2],
        "sampling_mode.temperature": tg[3], "sampling_mode.top_k": tg[4], "sampling_mode.top_p": tg[5],
        "sampling_mode.min_p": tg[6], "sampling_mode.repetition_penalty": tg[7],
        "sampling_mode.presence_penalty": tg[8], "sampling_mode.seed": tg[9], "thinking": tg[10],
        "use_default_template": tg[11], "mtp": tg[12], "system_prompt": system_prompt}}
    g["caption"] = {"class_type": "PreviewAny", "inputs": {"source": ["upsample", 0]}}
    g["pos"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": ["caption", 0]}}
else:
    g["pos"] = {"class_type": "CLIPTextEncode", "inputs": {"clip": ["clip", 0], "text": prompt}}

if a.transparent:
    g["bgmodel"] = {"class_type": "LoadBackgroundRemovalModel", "inputs": {"bg_removal_name": "birefnet.safetensors"}}
    g["bgmask"] = {"class_type": "RemoveBackground", "inputs": {"bg_removal_model": ["bgmodel", 0], "image": ["decode", 0]}}
    # ComfyUI masks mark what to cut away, so invert the foreground mask before using it as alpha.
    g["bginv"] = {"class_type": "InvertMask", "inputs": {"mask": ["bgmask", 0]}}
    g["rgba"] = {"class_type": "JoinImageWithAlpha", "inputs": {"image": ["decode", 0], "alpha": ["bginv", 0]}}
    g["save"]["inputs"]["images"] = ["rgba", 0]

try:
    pid = json.loads(call("/prompt", {"prompt": g, "client_id": str(uuid.uuid4())}))["prompt_id"]
except urllib.error.HTTPError as e:
    sys.exit(f"ComfyUI rejected the job: {e.read().decode()[:2000]}")

t0 = time.time()
while True:
    time.sleep(2)
    h = json.loads(call(f"/history/{pid}"))
    if pid in h:
        h = h[pid]
        break
    if time.time() - t0 > 1800:
        sys.exit(f"timed out waiting for job {pid}")

if h["status"].get("status_str") != "success":
    err = next((m[1] for m in h["status"].get("messages", []) if m[0] == "execution_error"), h["status"])
    sys.exit(f"job failed: {json.dumps(err)[:2000]}")

imgs = h["outputs"]["save"]["images"]
paths = []
for i, img in enumerate(imgs, 1):
    path = a.out if len(imgs) == 1 else a.out.replace(".png", f"_{i}.png")
    q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img["subfolder"], "type": img["type"]})
    with open(path, "wb") as f:
        f.write(call(f"/view?{q}"))
    paths.append(path)

print(json.dumps({"images": paths, "seed": seed, "model": a.model, "seconds": round(time.time() - t0, 1),
                  "upsampled_prompt": h["outputs"].get("caption", {}).get("text", [None])[0]}, indent=1))
