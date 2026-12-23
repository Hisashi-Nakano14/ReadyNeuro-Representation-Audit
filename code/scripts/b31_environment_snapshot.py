#!/usr/bin/env python
"""X2: record the analysis environment (and the difference from the pilot-time record). No computation."""

from __future__ import annotations

import json
import platform
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
PILOT = Path("/data1/test/readyneuro/pilot/pilot_v1_rerun/provenance.json")
EXTRACT = Path("/data1/test/readyneuro/embeddings/b31_primary_v1/readyneuro-747h/seed42/extraction_run.json")


def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
    except Exception as error:  # noqa: BLE001
        return f"unavailable: {error}"


def main() -> int:
    freeze_main = sh("uv", "pip", "freeze", "--python", str(REPO / ".venv/bin/python")).splitlines()
    freeze_probe = sh("uv", "pip", "freeze", "--python", "/data1/test/venvs/b31-probe/bin/python").splitlines()
    torch_info = json.loads(sh(str(REPO / ".venv/bin/python"), "-c",
                               "import json,torch,sys;print(json.dumps({'python':sys.version.split()[0],"
                               "'torch':torch.__version__,'cuda':torch.version.cuda,'cudnn':torch.backends.cudnn.version()}))"))
    probe_info = json.loads(sh("/data1/test/venvs/b31-probe/bin/python", "-c",
                               "import json,sys,numpy,sklearn,scipy;print(json.dumps({'python':sys.version.split()[0],"
                               "'numpy':numpy.__version__,'sklearn':sklearn.__version__,'scipy':scipy.__version__}))"))
    cfg = __import__("yaml").safe_load((ART / "b31_representation_probe_config_v1.yaml").read_text())
    snap = {
        "os": {"pretty_name": next((l.split("=", 1)[1].strip('"') for l in open("/etc/os-release") if l.startswith("PRETTY_NAME")), None),
               "kernel": platform.release(), "machine": platform.machine()},
        "gpu": sh("nvidia-smi", "--query-gpu=index,name,driver_version,memory.total", "--format=csv,noheader").splitlines(),
        "repo_env": {"path": str(REPO / ".venv"), **torch_info, "uv": sh("uv", "--version"), "packages": freeze_main},
        "probe_env": {"path": "/data1/test/venvs/b31-probe", **probe_info, "packages": freeze_probe},
        "repo": {"branch": sh("git", "-C", str(REPO), "branch", "--show-current"),
                 "commit": sh("git", "-C", str(REPO), "rev-parse", "HEAD"),
                 "upstream_base": sh("git", "-C", str(REPO), "rev-parse", "main"),
                 "tags": sh("git", "-C", str(REPO), "tag", "-l", "b31-*").splitlines()},
        "external_repos": {"ReadyNeuro (manifests, cloned, code not executed)":
                           sh("git", "-C", "/data1/test/readyneuro/sources/ReadyNeuro", "rev-parse", "HEAD")},
        "checkpoints": [{k: c[k] for k in ("id", "hf_repo", "hf_revision", "file", "sha256", "step")} for c in cfg["checkpoints"]],
        "datasets": {"ReadyNeuro b31 shards": "https://openneuro.sophont.med/v1/openneuro-pretrain-shards-v6-b31/train/native/ "
                     "(anonymous HTTPS; size + multipart ETag + local sha256 verified, see b31_primary_v1_freeze_checks.json)",
                     "HF dataset medarc/ReadyNeuro": "3f56867e2d42107dfa4dda99f4cb4a91be6d9712 (pilot shard only)",
                     "OpenNeuro metadata": "s3://openneuro.org via anonymous HTTPS, unversioned (current files)"},
    }
    diff = {}
    if PILOT.exists():
        pilot_env = json.loads(PILOT.read_text())["environment"]
        now = {"python": torch_info["python"], "torch": torch_info["torch"], "torch_cuda_build": torch_info["cuda"],
               "cudnn": torch_info["cudnn"], "cuda_driver": snap["gpu"][0].split(", ")[2] if snap["gpu"] else None,
               "platform_kernel": platform.release()}
        before = {"python": pilot_env["python"].split()[0], "torch": pilot_env["torch"],
                  "torch_cuda_build": pilot_env["torch_cuda_build"], "cudnn": pilot_env["cudnn"],
                  "cuda_driver": pilot_env.get("cuda_driver"),
                  "platform_kernel": platform.release() if platform.release() in pilot_env["platform"] else pilot_env["platform"]}
        main_pkgs = dict(l.split("==", 1) for l in freeze_main if "==" in l)
        for mod in ("numpy", "webdataset", "safetensors", "einops", "huggingface_hub"):
            before[mod] = pilot_env.get(mod)
            now[mod] = main_pkgs.get(mod.replace("_", "-"), main_pkgs.get(mod))
        diff = {k: {"pilot": before[k], "now": now[k]} for k in before if str(before[k]) != str(now[k])}
        snap["pilot_record"] = str(PILOT)
    snap["difference_from_pilot_record"] = diff
    snap["new_since_pilot"] = {"probe_env": "/data1/test/venvs/b31-probe created after the pilot (scikit-learn etc.)"}
    (ART / "b31_environment_snapshot_v1.json").write_text(json.dumps(snap, indent=1))
    print(json.dumps({k: v for k, v in snap.items() if k not in ("repo_env", "probe_env")}, indent=1))
    print("repo_env:", {k: v for k, v in snap["repo_env"].items() if k != "packages"}, len(freeze_main), "packages")
    print("probe_env:", {k: v for k, v in snap["probe_env"].items() if k != "packages"}, len(freeze_probe), "packages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
