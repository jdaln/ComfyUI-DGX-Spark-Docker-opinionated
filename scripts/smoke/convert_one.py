#!/usr/bin/env python3
"""Converts one workflow the way wf_smoke.py does and prints the API prompt's nodes, without queueing anything:
for looking at what a lane would send. Needs the server up for /object_info.

    docker exec comfyui python3 /workspace/scripts/smoke/convert_one.py image_qwen_image_2_1_turbo_image_edit
    docker exec comfyui python3 /workspace/scripts/smoke/convert_one.py "/workspace/ComfyUI/custom_nodes/.../X.json"

A bare name is read from the templates package. Each node is printed as: id, class, title, then its inputs, a link
as [node id, output].
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import urllib.request  # noqa: E402

from lane_prompt_diff import TPL_DIR, convert  # noqa: E402

name = sys.argv[1]
path = name if os.path.exists(name) else glob.glob(os.path.join(TPL_DIR, f"{name}.json"))[0]
with open(path, encoding="utf-8") as handle:
    workflow = json.load(handle)
prompt, log = convert(os.path.join(os.path.dirname(os.path.abspath(__file__)), "wf_smoke.py"), workflow, {},
                      json.loads(urllib.request.urlopen("http://127.0.0.1:8188/object_info", timeout=120).read()))
for line in log.splitlines():
    print(f"# {line}")
for key, node in sorted(prompt.items(), key=lambda kv: (len(kv[0]), kv[0])):
    title = node.get("_meta", {}).get("title", "")
    print(f"{key} {node['class_type']} {title!r} {json.dumps(node['inputs'], ensure_ascii=False)[:300]}")
