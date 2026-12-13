"""Which large model files nothing refers to, to choose what to delete when the disk fills. Read-only:
    docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --user 1000:1000 \
        -v "$HOME/ComfyData/models:/models:ro" -v "$PWD":/repo:ro --entrypoint python3 <image> \
        /repo/scripts/tools/model_refs.py
Prints one row per file of 1 GB or more: size, where its name is found, path. Groups: apps (lesson apps),
active (a profile in .env, or an allowlisted pack's example workflow, which the entrypoint downloads again),
profile (some other profile), template (a public or core template), lane (a smoke lane), none."""
import glob
import json
import os
import re

MODELS, REPO = "/models", "/repo"


def text_of(paths):
    out = {}
    for path in paths:
        try:
            out[path] = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            pass
    return out


env = open(os.path.join(REPO, ".env"), encoding="utf-8").read()
active = set(re.search(r"^COMFY_ASSET_PROFILES=(.*)$", env, re.M).group(1).split(","))
allowed = set(re.search(r"^COMFY_CUSTOM_NODE_EXAMPLE_WORKFLOWS_ALLOWLIST=(.*)$", env, re.M).group(1).split(","))
profiles = json.load(open(os.path.join(REPO, "asset-profiles.json"), encoding="utf-8"))
groups = profiles["groups"]


def profile_names(names):
    found = set()
    for profile in names:
        for group in profiles["profiles"].get(profile, []):
            for entry in groups.get(group, []):
                for key in ("dest", "target"):
                    if entry.get(key):
                        found.add(os.path.basename(entry[key].rstrip("/")))
                if entry.get("type") == "hf_snapshot":
                    found.add(os.path.basename(entry["dest"].rstrip("/")))
    return found


active_names = profile_names(active)
all_names = profile_names(profiles["profiles"])
for module, wanted in profiles.get("custom_node_example_workflow_profiles", {}).items():
    if module in allowed:
        active_names |= profile_names(wanted if isinstance(wanted, list) else [wanted])

apps = "\n".join(text_of(glob.glob(f"{REPO}/apps/workflows/**/*.json", recursive=True)).values())
apps += "\n".join(text_of(glob.glob(f"{REPO}/apps/catalog/*.py") + glob.glob(f"{REPO}/apps/appkit/*.py")
                         + glob.glob(f"{REPO}/apps/nodes/**/*.py", recursive=True)
                         + glob.glob(f"{REPO}/apps/asset-profiles.json")).values())
allowed_examples = "\n".join(text_of([p for m in allowed for p in
                                      glob.glob(f"{REPO}/custom_nodes/{m}/example_workflows/**/*.json",
                                                recursive=True)]).values())
templates = "\n".join(text_of(glob.glob(f"{REPO}/custom_nodes/*/example_workflows/**/*.json", recursive=True)
                              + glob.glob(f"{REPO}/venv/lib/python3*/site-packages/comfyui_workflow_templates*"
                                          "/templates/*.json")
                              + glob.glob(f"{REPO}/ComfyUI/blueprints/**/*.json", recursive=True)).values())
lanes = open(os.path.join(REPO, "scripts/smoke/lanes.json"), encoding="utf-8").read()

# a symlink's name counts for the file it points at
aliases = {}
for root, dirs, files in os.walk(MODELS):
    for name in files + dirs:
        path = os.path.join(root, name)
        if os.path.islink(path):
            target = os.path.realpath(path)
            aliases.setdefault(target, set()).add(name)


def size_of(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs
               if not os.path.islink(os.path.join(r, f)))


# units: every file, and a folder that is one model (a snapshot: has config.json or model_index.json)
units = []
for root, dirs, files in os.walk(MODELS):
    if os.path.islink(root):
        continue
    if root != MODELS and ({"config.json", "model_index.json"} & set(files)) and root.count("/") >= 3:
        units.append(root)
        dirs[:] = []
        continue
    for name in files:
        path = os.path.join(root, name)
        if not os.path.islink(path) and os.path.getsize(path) >= 1e9:
            units.append(path)

rows = []
for path in units:
    size = size_of(path)
    if size < 1e9:
        continue
    names = {os.path.basename(path)} | aliases.get(os.path.realpath(path), set())
    where = []
    for label, test in (("apps", lambda n: n in apps), ("active", lambda n: n in active_names or n in allowed_examples),
                        ("profile", lambda n: n in all_names), ("template", lambda n: n in templates),
                        ("lane", lambda n: n in lanes)):
        if any(test(n) for n in names):
            where.append(label)
    rows.append((size, ",".join(where) or "none", path.replace(MODELS + "/", "")))

rows.sort(key=lambda r: (r[1].split(",")[0] in ("apps", "active"), -r[0]))
for size, where, path in rows:
    print(f"{size / 1e9:7.1f} GB  {where:32s} {path}")
free = sum(r[0] for r in rows if "apps" not in r[1] and "active" not in r[1])
print(f"\nnot used by apps or active profiles: {free / 1e9:.0f} GB in {sum('apps' not in r[1] and 'active' not in r[1] for r in rows)} items")
