# home-cluster
Files related to my home cluster

## framework-desktop: local AI

`playbooks/local_ai.yml` sets up the Framework Desktop (192.168.0.126, Ryzen AI Max+ 395, 128 GB) to run local AI as systemd services:

- **GPU memory:** `/etc/modprobe.d/ttm.conf` raises the GTT limit to 96 GiB (the default is half of RAM). Changing it reboots the box, which takes every MicroK8s app down for a few minutes.
- **llama-server** (llama.cpp, Vulkan): OpenAI-compatible API at http://192.168.0.126:8080. It runs in router mode: name a model from `llama_models` in the request and it is downloaded and loaded on first use. Idle models unload after 30 minutes.
- **ComfyUI** (PyTorch on ROCm, AMD's gfx1151 wheels): http://192.168.0.126:8188. Put models under `/srv/ai/ComfyUI/models/`.
- **Image to textured 3D:** the ComfyUI-3D-rocm node pack (pinned in `comfyui_custom_nodes`) with its models pre-downloaded. In ComfyUI open *Templates → Extensions → comfyui-3d-rocm*, pick `triposg-paint` or `hunyuan3d-2.1-paint`, load an image and run; the GLB lands in `/srv/ai/ComfyUI/output/3d`. The Hunyuan3D-2.1 painter's license does not cover the EU, UK or South Korea.

```bash
ansible-playbook -i inventory/framework playbooks/local_ai.yml -K
```

Versions (llama.cpp build, ComfyUI tag, torch wheels) and models are pinned in the playbook's `vars`. AMD also recommends shrinking the BIOS VRAM reservation (currently 8 GB) to 0.5 GB; that can only be done at the machine.
