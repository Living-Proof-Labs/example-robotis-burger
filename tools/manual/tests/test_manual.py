# SPDX-License-Identifier: Apache-2.0
"""Verify the Burger manual links and evidence boundary."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[3]
HTML = ROOT / "artifacts/manual/html"


def test_manual_has_source_identity_and_required_pages():
    for name in (
        "index.html", "overview.html", "docs/demo.html", "docs/contribute.html",
        "tasks.html", "version.html", "LICENSE.html", "build.json", "assets/brand.css",
        ".nojekyll",
    ):
        assert (HTML / name).is_file(), name

    record = json.loads((HTML / "build.json").read_text())
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    assert record["repository"] == "example-robotis-burger"
    assert record["source_commit"] == commit
    release = os.environ.get("MANUAL_VERSION") or None
    assert record["version"] == release
    assert record["edition"] == ("release" if release else "development")
    assert record["generator"] == "zensical==0.1.5"
    assert record["sources"]["docs/demo.md"] == hashlib.sha256(
        (ROOT / "docs/demo.md").read_bytes()
    ).hexdigest()
    assert (HTML / "assets/brand.css").read_bytes() == (
        Path(os.environ.get("DOCS_BRAND_CSS") or ROOT / "artifacts/manual/brand.css")
    ).read_bytes()


def test_demo_and_task_reference_match_the_source():
    demo = (HTML / "docs/demo.html").read_text()
    for expected in (
        "Run Integrity",
        "left-world", "mission-done", "0.18 m/s", "verify.json",
    ):
        assert expected in demo
    assert 'href="https://docs.livingprooflabs.com/example-robotis-burger/index.html"' in demo
    assert "burger-mujoco-report.living-proof-0894.chatgpt.site" not in demo
    reference = (HTML / "tasks.html").read_text()
    for task in ("setup", "check", "test", "verify", "manual:build"):
        assert f"<code>{task}</code>" in reference


def test_internal_navigation_and_assets_resolve():
    for page in HTML.rglob("*.html"):
        for target in re.findall(r'(?:href|src)="([^"]+)"', page.read_text()):
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path or parsed.path.startswith("/"):
                continue
            path = page.parent / unquote(parsed.path)
            assert path.exists(), f"{page.relative_to(HTML)}: broken local link {target}"
