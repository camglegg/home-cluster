# home-cluster
Files related to my home cluster

## framework-desktop: local AI

`playbooks/local_ai.yml` sets up the Framework Desktop (192.168.0.126, Ryzen AI Max+ 395, 128 GB) to run local AI as systemd services:

- **GPU memory:** `/etc/modprobe.d/ttm.conf` raises the GTT limit to 96 GiB (the default is half of RAM). Changing it reboots the box, which takes every MicroK8s app down for a few minutes.
- **llama-server** (llama.cpp, Vulkan): OpenAI-compatible API at http://192.168.0.126:8080. It runs in router mode: name a model from `llama_models` in the request and it is downloaded and loaded on first use, one model at a time. Idle models unload after 30 minutes. **Qwen3.8 Flash-Next** (UD-IQ4_XS, 94 GB, fetched by the playbook; Qwen Community License, commercial use allowed) is the coding model for opencode, with tool calls and 262K of context split into three ~87K slots, so three agents can run at once (opencode's context limit is set to match). It takes ~90 GB while loaded, so it and ComfyUI's big models take turns: when it (or gpt-oss-120b) starts loading, `ai-take-turns` restarts ComfyUI, which frees ComfyUI's models at once (ComfyUI's own unload first copies them to system RAM, and on 16 Dec 2026 that ran the box out of memory). It never touches a running or queued job: a busy ComfyUI is restarted after it has been idle for a minute. After 30 idle minutes llama-server puts the model to sleep and the memory is free again. A big ComfyUI job started meanwhile can run out of memory; ComfyUI's guards then make it the process that is killed.
- **ComfyUI** (PyTorch on ROCm, AMD's gfx1151 wheels): http://192.168.0.126:8188. Put models under `/srv/ai/ComfyUI/models/`.
- **Image to textured 3D:** the ComfyUI-3D-rocm node pack (pinned in `comfyui_custom_nodes`) with its models pre-downloaded. In ComfyUI open *Templates → Extensions → comfyui-3d-rocm*, pick `triposg-paint` or `hunyuan3d-2.1-paint`, load an image and run; the GLB lands in `/srv/ai/ComfyUI/output/3d`. The Hunyuan3D-2.1 painter's license does not cover the EU, UK or South Korea. The painter remeshes to ~40K faces, so for detailed assets use Pixal3D.
- **Pixal3D** (Tencent ARC, MIT; DINOv3 image encoder under Meta's DINOv3 License, which allows commercial use): image, or front/back/left/right views, to a ~700K-triangle, UV-unwrapped mesh with 4096 PBR, normal and AO maps, about 3.5 minutes per model. In ComfyUI open *Workflows → Pixal3D - image to model (bf16)* or *Pixal3D - multi-view to model (bf16)*. These are copies of the built-in templates set to the bf16 files the playbook downloads; the built-in single-image template also expects TRELLIS.2, which isn't installed. Clean inputs work best: one subject, full body, even lighting, plain background.
- **FLUX 3 Image Klein** (text to image and editing): the playbook downloads its full-precision (bf16) files, ~50 GB, from a gated repo. Before the first run, accept the licence at https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy, then log the `ai` user in to Hugging Face with the same account (it prints a code to enter at hf.co/oauth/device, then saves the login on the host):

  ```bash
  ssh -t camglegg@192.168.0.126 'sudo -u ai env HF_HOME=/srv/ai/.cache/huggingface /srv/ai/comfyui-venv/bin/python -c "from huggingface_hub import login; login(add_to_git_credential=False)"'
  ```

  In ComfyUI open *Templates → FLUX 3 Image Klein* (base, 50 steps) or *FLUX 3 Image Klein Distilled* (16 steps) and switch the model dropdowns to the `bf16` files; the templates default to int8 copies that aren't downloaded. The FLUX Kommunity License allows commercial use of the images only while yearly revenue is under US$5M, with each image reviewed or filtered before it's shared and AI use disclosed where the law requires it. To generate images from another machine or a Claude Code session, use [`clients/flux3-klein`](clients/flux3-klein/): a standard-library script and a brief on the API, models and settings.

```bash
ansible-playbook -i inventory/framework playbooks/local_ai.yml -K
```

**llama-server's API key.** Every request to llama-server needs a key, except `/health` and the web UI's page. The playbook makes the key once on the server (`/etc/llama-server/api-key`, readable only by root; systemd hands llama-server and `ai-take-turns` their own copy) and copies it to `~/.config/llama-server/api-key` (mode 600, outside this repo) on the computer that runs the playbook. Clients send it as `Authorization: Bearer <key>`:

- **opencode:** `"apiKey": "{file:~/.config/llama-server/api-key}"` in the provider's `options`.
- **The web UI** at http://192.168.0.126:8080: paste it under *Settings → General → API Key*.
- **A phone app:** the base URL is `http://192.168.0.126:8080/v1`. `qrencode -t ansiutf8 < ~/.config/llama-server/api-key` shows the key as a QR code to scan, so it needn't be typed.
- **curl:** `curl -H "Authorization: Bearer $(cat ~/.config/llama-server/api-key)" http://192.168.0.126:8080/v1/models`

To change the key, delete `/etc/llama-server/api-key` on the server, run the playbook again, and give the clients the new one. The key travels over plain HTTP, so anyone who can watch the LAN's traffic can read it: keep port 8080 closed to the internet, and to use llama-server away from home, put a VPN or HTTPS (through Traefik) in front of it first.

Versions (llama.cpp build, ComfyUI tag, torch wheels) and models are pinned in the playbook's `vars`. AMD also recommends shrinking the BIOS VRAM reservation (currently 8 GB) to 0.5 GB; that can only be done at the machine.
