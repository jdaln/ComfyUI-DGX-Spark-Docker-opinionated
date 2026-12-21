#!/usr/bin/env python3
"""Prints a UI workflow's links into the given node types, at the top level and in every subgraph: which node and
output each input comes from. For tracing a wrong conversion in wf_smoke.py.

    docker exec comfyui python3 /workspace/scripts/smoke/show_links.py image_qwen_image_2_1_turbo_image_edit \\
        TextEncodeQwenImage21 ImageCompare SaveImageAdvanced
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lane_prompt_diff import TPL_DIR  # noqa: E402

name, types = sys.argv[1], set(sys.argv[2:])
path = name if os.path.exists(name) else glob.glob(os.path.join(TPL_DIR, f"{name}.json"))[0]
with open(path, encoding="utf-8") as handle:
    workflow = json.load(handle)


def links_of(graph):
    out = {}
    for link in graph.get("links", []):
        if isinstance(link, dict):
            out[link["id"]] = (link["origin_id"], link["origin_slot"], link["target_id"], link["target_slot"])
        else:
            out[link[0]] = (link[1], link[2], link[3], link[4])
    return out


def show(graph, where):
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    links = links_of(graph)
    for node in graph.get("nodes", []):
        if node.get("type") not in types:
            continue
        print(f"{where} node {node['id']} {node['type']} mode={node.get('mode')}")
        for slot, put in enumerate(node.get("inputs", [])):
            if put.get("link") is None:
                continue
            origin, origin_slot, _, _ = links.get(put["link"], ("?", "?", None, None))
            kind = nodes.get(origin, {}).get("type", "subgraph input" if origin == -10 else "?")
            print(f"   {put['name']} <- node {origin} ({kind}) output {origin_slot}")


show(workflow, "top")
for sg in workflow.get("definitions", {}).get("subgraphs", []):
    show(sg, f"subgraph {sg.get('name', sg['id'])[:30]}")
    for put in sg.get("outputs", []):
        print(f"   subgraph output {put.get('name')} <- links {put.get('linkIds')}")
