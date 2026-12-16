#!/usr/bin/env python3
"""Let llama-server's big models and ComfyUI take turns with framework-desktop's memory.

Managed by Ansible (home-cluster/playbooks/local_ai.yml). Every couple of seconds it reads llama-server's model
states and ComfyUI's queue. When one of the big models (--models) starts loading, or is loaded and ComfyUI has just
finished a job, it asks ComfyUI to unload its models, but only while ComfyUI's queue is empty: it never cancels a
job. llama-server puts an idle model to sleep after its --sleep-idle-seconds, which hands the memory back.
"""
import argparse, json, sys, time, urllib.request

p = argparse.ArgumentParser()
p.add_argument("--llama", default="http://127.0.0.1:8080")
p.add_argument("--comfyui", default="http://127.0.0.1:8188")
p.add_argument("--models", nargs="+", required=True, help="llama-server model ids that need ComfyUI's memory")
p.add_argument("--interval", type=float, default=2.0)
a = p.parse_args()


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read())


def free_comfyui():
    req = urllib.request.Request(a.comfyui + "/free", data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10).read()


was_holding, was_busy = False, False
while True:
    try:
        states = {m["id"]: m.get("status", {}).get("value") for m in get(a.llama + "/models")["data"]}
        holding = [m for m in a.models if states.get(m) in ("loading", "loaded")]
        q = get(a.comfyui + "/queue")
        busy = bool(q["queue_running"] or q["queue_pending"])
    except (OSError, ValueError, KeyError):
        time.sleep(a.interval)   # one of them is restarting; try again
        continue
    if holding and not busy and (not was_holding or was_busy):
        try:
            free_comfyui()
            print(f"{', '.join(holding)} needs the memory: asked ComfyUI to unload its models", flush=True)
        except OSError as e:
            print(f"could not ask ComfyUI to unload: {e}", file=sys.stderr, flush=True)
            holding = []   # try again next time round
    was_holding, was_busy = bool(holding), busy
    time.sleep(a.interval)
