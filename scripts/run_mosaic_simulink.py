"""Launch the R2026a pilot in batch mode and retain the MATLAB transcript."""
import argparse
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matlab", type=Path,
                        default=Path("C:/Program Files/MATLAB/R2026a/bin/matlab.exe"))
    args = parser.parse_args()
    directory = ROOT / "runtime/mosaic_pilot"
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "matlab.log").open("wb") as log:
        return subprocess.run(
            [str(args.matlab), "-batch", "addpath('matlab'); run_mosaic_pilot"], cwd=ROOT,
            stdout=log, stderr=subprocess.STDOUT, env=os.environ,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
