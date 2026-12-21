"""What FAB Body Pose needs that an asset profile cannot fetch: FAB's source (a git fetch at a pinned commit), MHR's
model (one file of a release zip) and SPIN's J_regressor_h36m.npy (one file of a tar). The fab-pose-guide profile
fetches the rest. Each is pinned and checked against its sha256 or commit.

The setup runs this once the profile's weights are there, so the server, which has no internet, finds everything
in place:

    python fab_fetch.py /workspace/ComfyUI/models

It needs nothing of ComfyUI. body_nodes uses the same functions when a file is still missing at first use (where
the server can reach the internet). SPIN's data.tar.gz is a plain tar despite its name; tarfile reads either.
"""
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

FAB_REPO = "https://github.com/noahcao/FAB.git"
FAB_COMMIT = "ec65caf40632b4d36eb48f58ab45ea56d3cba21a"
MHR_ASSETS = "https://github.com/facebookresearch/MHR/releases/download/v1.0.1/assets.zip"
MHR_MODEL_SHA256 = "352e271a6c42729c68554ceaea0c955e866970160c31e35506d782dc0f7377bc"
SPIN_DATA = "https://visiondata.cis.upenn.edu/spin/data.tar.gz"
J_REGRESSOR_SHA256 = "c655cd7013d7829eb9acbebf0e43f952a3fa0305a53c35880e39192bfb6444a0"
SETUP_HINT = ("The server has no internet: run the setup with the fab-pose-guide profile "
              "(docker compose --profile setup run --rm comfy-setup), which fetches it.")


def paths(models_dir):
    """FAB's folders under a ComfyUI models folder."""
    fab = os.path.join(models_dir, "fab")
    return {"code": os.path.join(fab, "code", f"FAB-{FAB_COMMIT[:7]}"), "weights": os.path.join(fab, "weights"),
            "sam3d": os.path.join(fab, "sam-3d-body-dinov3"), "body": os.path.join(models_dir, "body_models"),
            "smpl": os.path.join(models_dir, "body_models", "smpl")}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()


def _read(url):
    try:
        return urllib.request.urlopen(url, timeout=120).read()
    except OSError as error:
        raise RuntimeError(f"{url} could not be downloaded ({type(error).__name__}). {SETUP_HINT}") from None


def fetch_code(code_dir):
    """FAB's source at FAB_COMMIT in code_dir, unless it is there."""
    if os.path.exists(os.path.join(code_dir, "fab", "predictor.py")):
        return
    print(f"[fab] fetching FAB's source at {FAB_COMMIT[:7]} into {code_dir}")
    os.makedirs(code_dir, exist_ok=True)
    git = ["git", "-C", code_dir]
    try:
        subprocess.run(["git", "init", "-q", code_dir], check=True)
        subprocess.run(git + ["fetch", "-q", "--depth", "1", FAB_REPO, FAB_COMMIT], check=True)
        subprocess.run(git + ["checkout", "-q", "FETCH_HEAD"], check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        raise RuntimeError(f"FAB's source could not be fetched from {FAB_REPO} ({type(error).__name__}). "
                           f"{SETUP_HINT}") from None
    head = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    if head != FAB_COMMIT:
        raise RuntimeError(f"FAB source at {head}, expected {FAB_COMMIT}")


def fetch_mhr_model(sam3d_dir):
    """MHR's model out of its v1.0.1 assets.zip, unless it is there."""
    mhr = os.path.join(sam3d_dir, "assets", "mhr_model.pt")
    if os.path.exists(mhr):
        return
    os.makedirs(os.path.dirname(mhr), exist_ok=True)
    print(f"[fab] {mhr} is missing, downloading MHR's assets.zip")
    with zipfile.ZipFile(io.BytesIO(_read(MHR_ASSETS))) as z, open(mhr + ".part", "wb") as out:
        out.write(z.read("assets/mhr_model.pt"))
    if sha256(mhr + ".part") != MHR_MODEL_SHA256:
        os.remove(mhr + ".part")
        raise RuntimeError("mhr_model.pt: sha256 mismatch")
    os.replace(mhr + ".part", mhr)


def fetch_regressor(smpl_dir):
    """SPIN's J_regressor_h36m.npy out of its data.tar.gz, unless it is there."""
    regressor = os.path.join(smpl_dir, "J_regressor_h36m.npy")
    if os.path.exists(regressor):
        return
    os.makedirs(smpl_dir, exist_ok=True)
    print(f"[fab] {regressor} is missing, downloading SPIN's data.tar.gz")
    with tarfile.open(fileobj=io.BytesIO(_read(SPIN_DATA))) as tar:
        member = tar.extractfile("data/J_regressor_h36m.npy").read()
    if hashlib.sha256(member).hexdigest() != J_REGRESSOR_SHA256:
        raise RuntimeError("J_regressor_h36m.npy: sha256 mismatch")
    with open(regressor + ".part", "wb") as out:
        out.write(member)
    os.replace(regressor + ".part", regressor)


def main(models_dir):
    """All three, when the fab-pose-guide profile's weights are there; nothing otherwise."""
    where = paths(models_dir)
    if not os.path.isdir(where["weights"]):
        return 0
    fetch_code(where["code"])
    fetch_mhr_model(where["sam3d"])
    fetch_regressor(where["smpl"])
    print("[fab] source, MHR model and J_regressor in place")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "/workspace/ComfyUI/models"))
