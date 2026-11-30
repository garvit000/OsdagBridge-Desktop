"""Download/build the pip-only wheels that get bundled into the installer.

openseespy, opsvis, and setu are not available as conda packages, so the
installer ships their wheels (``extra_files`` in construct.yaml) and installs
them offline in the post-install step. construct.yaml is the single source of
truth for PyPI wheels, while ``setu`` is built from source (local ``../setu``
clone if present, or the upstream GitHub repo).

Usage (from the repository root, before running ``constructor``):

    python constructor/fetch_wheels.py --platform win
    python constructor/fetch_wheels.py --platform linux
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
CONSTRUCT_YAML = HERE / "construct.yaml"
WHEEL_DIR = HERE / "wheels"

PIP_PLATFORM = {"win": "win_amd64", "linux": "manylinux2014_x86_64"}
# Must match the python pinned in construct.yaml `specs`.
PYTHON_VERSION = "3.12"
DEFAULT_SETU_URL = "git+https://github.com/nishikantmandal007/setu.git@main"

ENTRY_RE = re.compile(
    r"^\s*-\s*wheels/(?P<file>[^\s:]+\.whl)\s*:[^\n#]*(?:#\s*\[(?P<sel>\w+)\])?"
)


def wanted_pypi_wheels(platform: str) -> list[str]:
    files = []
    for line in CONSTRUCT_YAML.read_text(encoding="utf-8").splitlines():
        m = ENTRY_RE.match(line)
        if not m:
            continue
        fname = m.group("file")
        if fname.startswith("setu-"):
            continue
        sel = m.group("sel")
        if sel is None or sel == platform:
            files.append(fname)
    if not files:
        sys.exit(f"No PyPI 'wheels/*.whl' entries found for '{platform}' in {CONSTRUCT_YAML}")
    return files


def default_setu_source() -> str:
    local_setu = REPO_ROOT.parent / "setu"
    if (local_setu / "pyproject.toml").is_file():
        return str(local_setu)
    return DEFAULT_SETU_URL


def build_setu_wheel(setu_source: str) -> None:
    for old in WHEEL_DIR.glob("setu-*.whl"):
        old.unlink()

    print("Building setu wheel from:", setu_source)
    subprocess.check_call([
        sys.executable, "-m", "pip", "wheel",
        "--no-deps", "--ignore-requires-python",
        "--wheel-dir", str(WHEEL_DIR),
        setu_source,
    ])

    built = sorted(WHEEL_DIR.glob("setu-*.whl"))
    if len(built) != 1:
        sys.exit(f"Expected 1 setu wheel in {WHEEL_DIR}, found: {built}")

    wheel_name = built[0].name
    text = CONSTRUCT_YAML.read_text(encoding="utf-8")
    updated = re.sub(
        r"wheels/setu-[^\s:]+\.whl:\s*osdagbridge_wheels/setu-[^\s#]+\.whl",
        f"wheels/{wheel_name}: osdagbridge_wheels/{wheel_name}",
        text,
    )
    if updated != text:
        CONSTRUCT_YAML.write_text(updated, encoding="utf-8")
        print(f"Updated construct.yaml setu wheel entry to {wheel_name}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", choices=sorted(PIP_PLATFORM), required=True)
    parser.add_argument("--setu-source", default=None)
    args = parser.parse_args()

    WHEEL_DIR.mkdir(exist_ok=True)

    files = wanted_pypi_wheels(args.platform)
    # Wheel filename: {name}-{version}-{python}-{abi}-{platform}.whl
    pins = [f"{f.split('-')[0]}=={f.split('-')[1]}" for f in files]
    print("Downloading:", " ".join(pins))

    subprocess.check_call([
        sys.executable, "-m", "pip", "download",
        "--no-deps", "--only-binary=:all:",
        "--platform", PIP_PLATFORM[args.platform],
        "--python-version", PYTHON_VERSION,
        "--dest", str(WHEEL_DIR),
        *pins,
    ])

    missing = [f for f in files if not (WHEEL_DIR / f).is_file()]
    if missing:
        sys.exit(
            "pip downloaded different files than construct.yaml expects "
            f"(update the filenames there): {missing}"
        )

    setu_source = args.setu_source or default_setu_source()
    build_setu_wheel(setu_source)

    print("All wheels present in", WHEEL_DIR)


if __name__ == "__main__":
    main()
