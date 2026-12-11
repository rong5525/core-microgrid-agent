"""Download the small, directly-public battery datasets used by the H1-H7 study.

Raw files are stored below research/public_data/raw, which is excluded from Git.
Every Figshare file is discovered from its public API and checked against the
publisher-provided MD5 before it is accepted.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "research" / "public_data" / "raw"

STORENET_ARTICLES = {
    "H1": 25927156, "H2": 25927165, "H3": 25927177, "H4": 25927180,
    "H5": 25927150, "H6": 25927159, "H7": 25927153, "H8": 25927186,
    "H9": 25927129, "H10": 25927174, "H11": 25927171,
    "H12": 25927138, "H13": 25927162, "H14": 25927132,
    "H15": 25927168, "H16": 25927147, "H17": 25927144,
    "H18": 25927141, "H19": 25927135, "H20": 25927183,
}

DINGLE_FILES = {
    "energy/id01_merged_30min.csv": (61423201, "2a0707335efba5e14a65a72bbc49858b"),
    "energy/id02_merged_30min.csv": (61423204, "5041bf402525bead5c0bf064604cee39"),
    "energy/id03_merged_30min.csv": (61423207, "dccf83b617d51d6ef59e5c431711851a"),
    "energy/id04_merged_30min.csv": (61423210, "74ef2ba58d0acdf0b4fe6e4ffa2af064"),
    "mobility/id01_Sorted_Mobility.csv": (61423186, "b379f94f288325ca2f44b9e4bf4c80cc"),
    "mobility/id02_Sorted_Mobility.csv": (61423192, "06fe5b329fea19fd2b31ae138cdd2747"),
    "mobility/id03_Sorted_Mobility.csv": (61423195, "c23d1b8aad1085ad2e1ddc24fdd68821"),
    "mobility/id04_Sorted_Mobility.csv": (61423198, "070fb3de6bdbb56070d66b5416ff1a78"),
}


def md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch_json(url: str) -> dict:
    req = Request(url, headers={"User-Agent": "CORE-Microgrid-Research/1.0"})
    with urlopen(req, timeout=60) as response:
        return json.load(response)


def download(url: str, target: Path, expected_md5: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and md5(target) == expected_md5:
        print(f"cached {target.name} ({target.stat().st_size:,} bytes)", flush=True)
        return
    partial = target.with_suffix(target.suffix + ".part")
    req = Request(url, headers={"User-Agent": "CORE-Microgrid-Research/1.0"})
    with urlopen(req, timeout=180) as response, partial.open("wb") as handle:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            handle.write(block)
    actual = md5(partial)
    if actual != expected_md5:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"MD5 mismatch for {target.name}: {actual} != {expected_md5}")
    partial.replace(target)
    print(f"downloaded {target.name} ({target.stat().st_size:,} bytes)", flush=True)


def main() -> None:
    manifest = {"storenet": {}, "dingle": {}}
    for house, article_id in STORENET_ARTICLES.items():
        metadata = fetch_json(f"https://api.figshare.com/v2/articles/{article_id}")
        file_info = metadata["files"][0]
        target = RAW / "storenet" / file_info["name"]
        download(file_info["download_url"], target, file_info["computed_md5"])
        manifest["storenet"][house] = {
            "article_id": article_id,
            "file_id": file_info["id"],
            "name": file_info["name"],
            "size": file_info["size"],
            "md5": file_info["computed_md5"],
            "license": metadata["license"]["name"],
        }
    for relative, (file_id, expected_md5) in DINGLE_FILES.items():
        target = RAW / "dingle_ambassadors" / relative
        download(f"https://ndownloader.figshare.com/files/{file_id}", target, expected_md5)
        manifest["dingle"][relative] = {
            "file_id": file_id, "size": target.stat().st_size, "md5": expected_md5
        }
    manifest_path = RAW / "battery_public_data_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"manifest {manifest_path}")


if __name__ == "__main__":
    main()
