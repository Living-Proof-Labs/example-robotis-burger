# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import burger_image  # noqa: E402


def _completed(args, returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr=stderr)


def test_read_project_version_and_base_image_match_repo():
    assert burger_image.read_project_version() == "0.1.0"
    full_ref, base_name, base_digest = burger_image.read_base_image()
    assert base_name == "ghcr.io/living-proof-labs/livingproof:17.8.3-development"
    assert base_digest.startswith("sha256:")
    assert full_ref == f"{base_name}@{base_digest}"
    assert burger_image.expected_base_version(base_name) == "17.8.3"


def test_check_absent_accepts_only_missing_immutable_tags():
    def missing_runner(cmd, **kwargs):
        return _completed(cmd, returncode=1, stderr="ERROR: manifest unknown")

    burger_image.check_absent(
        f"{burger_image.IMAGE_REPO}:0.1.0-amd64", runner=missing_runner
    )
    burger_image.check_absent(
        f"{burger_image.IMAGE_REPO}:0.1.0", runner=missing_runner
    )

    for bad_ref in (
        f"{burger_image.IMAGE_REPO}:latest",
        f"{burger_image.IMAGE_REPO}:main",
        "ghcr.io/other-org/example-robotis-burger:0.1.0",
    ):
        with pytest.raises(ValueError, match="Refusing unexpected or moving"):
            burger_image.check_absent(bad_ref, runner=missing_runner)

    def present_runner(cmd, **kwargs):
        return _completed(cmd, returncode=0, stdout="Name: exists")

    with pytest.raises(ValueError, match="already exists"):
        burger_image.check_absent(f"{burger_image.IMAGE_REPO}:0.1.0", runner=present_runner)

    def auth_error_runner(cmd, **kwargs):
        return _completed(cmd, returncode=1, stderr="unauthorized: authentication required")

    with pytest.raises(ValueError, match="Could not confirm tag absence"):
        burger_image.check_absent(f"{burger_image.IMAGE_REPO}:0.1.0", runner=auth_error_runner)


def test_verify_manifest_requires_amd64_and_arm64():
    amd64_digest = "sha256:" + "a" * 64
    arm64_digest = "sha256:" + "b" * 64
    payload = {
        "manifests": [
            {"platform": {"os": "linux", "architecture": "amd64"}, "digest": amd64_digest},
            {"platform": {"os": "linux", "architecture": "arm64"}, "digest": arm64_digest},
            {"platform": {"os": "unknown", "architecture": "unknown"}, "digest": "sha256:" + "c" * 64},
        ]
    }

    def ok_runner(cmd, **kwargs):
        return _completed(cmd, stdout=json.dumps(payload))

    platforms = burger_image.verify_manifest(f"{burger_image.IMAGE_REPO}:0.1.0", runner=ok_runner)
    assert platforms == {"amd64": amd64_digest, "arm64": arm64_digest}

    single = {"manifests": payload["manifests"][:1]}

    def single_runner(cmd, **kwargs):
        return _completed(cmd, stdout=json.dumps(single))

    with pytest.raises(ValueError, match="missing linux platforms: \\['arm64'\\]"):
        burger_image.verify_manifest(f"{burger_image.IMAGE_REPO}:0.1.0", runner=single_runner)


def test_verify_image_checks_metadata_and_offline_demo():
    _, base_name, base_digest = burger_image.read_base_image()
    calls = []

    def runner(cmd, **kwargs):
        calls.append(cmd)
        if cmd[:3] == ["docker", "image", "inspect"]:
            return _completed(
                cmd,
                stdout=json.dumps(
                    [
                        {
                            "Architecture": "amd64",
                            "Config": {
                                "User": "vscode",
                                "Labels": {
                                    "org.opencontainers.image.source": "https://github.com/Living-Proof-Labs/example-robotis-burger",
                                    "org.opencontainers.image.title": "example-robotis-burger",
                                    "org.opencontainers.image.version": "0.1.0",
                                    "org.opencontainers.image.base.name": base_name,
                                    "org.opencontainers.image.base.digest": base_digest,
                                    "org.opencontainers.image.licenses": "Apache-2.0",
                                },
                            },
                        }
                    ]
                ),
            )
        if "verifier" in cmd:
            mount = cmd[cmd.index("-v") + 1]
            out_dir = Path(mount.split(":", 1)[0])
            run_dir = out_dir / "runs" / "run-1"
            run_dir.mkdir(parents=True)
            (out_dir / "index.json").write_text(json.dumps({"runs": [{"id": "run-1"}]}))
            (run_dir / "run.json").write_text(
                json.dumps(
                    {
                        "provenance": {
                            "robot": {"name": "robotis-burger", "version": "0.1.0"},
                            "simulator": {"name": "mujoco", "version": "9.3.14"},
                            "image": {"version": "17.8.3"},
                        }
                    }
                )
            )
            (run_dir / "trial.mcap").write_bytes(b"mcap-bytes")
        return _completed(cmd)

    burger_image.verify_image(
        image_ref="example-robotis-burger:test",
        expected_version="0.1.0",
        expected_base_name=base_name,
        expected_base_digest=base_digest,
        expected_arch="amd64",
        runner=runner,
    )
    assert len(calls) == 3
    assert "--network" in calls[1] and "none" in calls[1]
    assert "--read-only" in calls[2]
    assert "--network" in calls[2] and "none" in calls[2]
