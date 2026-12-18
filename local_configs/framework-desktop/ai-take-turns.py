#!/usr/bin/env python3
"""Let llama-server's big models and ComfyUI take turns with framework-desktop's memory.

Managed by Ansible (home-cluster/playbooks/local_ai.yml). Every couple of seconds it reads llama-server's model
states and ComfyUI's queue. When one of the big models (--models) starts loading, it restarts ComfyUI so ComfyUI's
models are gone before llama-server needs the room; if ComfyUI was busy, it waits until ComfyUI has been idle for
--grace seconds, so clients can fetch their results first. It never touches a running or queued job, and it
leaves an idle ComfyUI alone if ComfyUI has run nothing since it was last restarted. llama-server puts an idle
model to sleep after its --sleep-idle-seconds, which hands the memory back.

It restarts ComfyUI rather than calling ComfyUI's /free: that first copies the weights to system RAM, which on
this unified-memory box doubles them for a moment, and on 16 Dec 2026 it ran the box out of memory. Ending the
process frees them at once, and systemd starts ComfyUI again (Restart=always).

llama-server's model list needs its API key, which systemd passes in as a file (--llama-key-file).
"""
import argparse, json, os, signal, subprocess, sys, time, urllib.request

p = argparse.ArgumentParser()
p.add_argument("--llama", default="http://127.0.0.1:8080")
p.add_argument("--llama-key-file", help="file holding llama-server's API key")
p.add_argument("--comfyui", default="http://127.0.0.1:8188")
p.add_argument("--models", nargs="+", required=True, help="llama-server model ids that need ComfyUI's memory")
p.add_argument("--grace", type=float, default=60, help="seconds ComfyUI stays idle after a job before a restart")
p.add_argument("--interval", type=float, default=2.0)
a = p.parse_args()
key = open(a.llama_key_file).read().strip() if a.llama_key_file else None


def get(url, key=None):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"} if key else {})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def restart_comfyui():
    pid = subprocess.run(["systemctl", "show", "--property=MainPID", "--value", "comfyui"],
                         capture_output=True, text=True).stdout.strip()
    if pid and pid != "0":
        os.kill(int(pid), signal.SIGTERM)
        return True
    return False


was_holding = False
used = True           # whether ComfyUI may hold models: unknown at start, so assume it does
idle_since = time.monotonic()
while True:
    try:
        states = {m["id"]: m.get("status", {}).get("value") for m in get(a.llama + "/models", key)["data"]}
        holding = [m for m in a.models if states.get(m) in ("loading", "loaded")]
        q = get(a.comfyui + "/queue")
        busy = bool(q["queue_running"] or q["queue_pending"])
    except (OSError, ValueError, KeyError) as e:
        if getattr(e, "code", None) == 401:
            sys.exit("llama-server refused the API key in --llama-key-file")
        time.sleep(a.interval)   # one of them is (re)starting; try again
        continue
    now = time.monotonic()
    if busy:
        used, idle_since = True, None
    elif idle_since is None:
        idle_since = now
    if holding and used and not busy and (not was_holding or now - idle_since >= a.grace):
        try:
            if restart_comfyui():
                used = False
                print(f"{', '.join(holding)} needs the memory: restarted the idle ComfyUI", flush=True)
        except OSError as e:
            print(f"could not restart ComfyUI: {e}", file=sys.stderr, flush=True)
    was_holding = bool(holding)
    time.sleep(a.interval)
