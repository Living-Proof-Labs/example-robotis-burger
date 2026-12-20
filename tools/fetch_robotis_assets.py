# SPDX-License-Identifier: Apache-2.0
"""Stage and verify the six files used by the ROBOTIS Burger model."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

REVISION = "f5b599a7dc3a8c4fe228812251bff27ffc6c78a1"
BASE = f"https://raw.githubusercontent.com/ROBOTIS-GIT/robotis_mujoco_menagerie/{REVISION}/robotis_tb3/"
ROOT = Path(__file__).resolve().parents[1] / "src/livingproof_robotis_burger/model"
FILES = {
    "LICENSE", "turtlebot3_burger.xml", "assets/burger_base.stl", "assets/lds.stl",
    "assets/left_tire.stl", "assets/right_tire.stl",
}


def main():
    records = [line.split() for line in (ROOT / "SHA256SUMS").read_text().splitlines()]
    if len(records) != len(FILES) or {name for _, name in records} != FILES:
        raise SystemExit("Unexpected Burger asset inventory")
    for digest, name in records:
        target = ROOT / name
        if target.is_file() and sha256(target.read_bytes()).hexdigest() == digest:
            continue
        with urlopen(BASE + name, timeout=60) as response:
            data = response.read(6_000_001)
        if len(data) > 6_000_000 or sha256(data).hexdigest() != digest:
            raise SystemExit(f"Unexpected content for {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".download")
        temporary.write_bytes(data)
        temporary.replace(target)


if __name__ == "__main__":
    main()
