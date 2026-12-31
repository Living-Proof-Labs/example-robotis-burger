# SPDX-License-Identifier: Apache-2.0
import json
import re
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
    assert base_name == "ghcr.io/living-proof-labs/livingproof:17.9.33-development"
    assert base_digest.startswith("sha256:")
    assert full_ref == f"{base_name}@{base_digest}"
    assert burger_image.expected_base_version(base_name) == "17.9.33"


def test_read_version_and_base_image_reject_invalid_inputs(tmp_path):
    bad_pyproject = tmp_path / "pyproject.toml"
    bad_pyproject.write_text('[project]\nversion = "latest"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="semantic version"):
        burger_image.read_project_version(bad_pyproject)

    bad_dockerfile = tmp_path / "Dockerfile"
    bad_dockerfile.write_text(
        "ARG BASE_IMAGE=ghcr.io/living-proof-labs/livingproof:17.8.3-development\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="sha256 digest"):
        burger_image.read_base_image(bad_dockerfile)

    no_arg = tmp_path / "Dockerfile.empty"
    no_arg.write_text("FROM scratch\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Missing ARG BASE_IMAGE"):
        burger_image.read_base_image(no_arg)

    bad_version = tmp_path / "Dockerfile.badver"
    bad_version.write_text(
        f"ARG BASE_IMAGE={burger_image.BASE_REPO}:dev@sha256:{'0' * 64}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Could not extract Living Proof version"):
        burger_image.read_base_image(bad_version)


def test_check_absent_accepts_only_missing_immutable_tags():
    def missing_runner(cmd, **kwargs):
        return _completed(cmd, returncode=1, stderr="ERROR: manifest unknown")

    burger_image.check_absent(
        f"{burger_image.IMAGE_REPO}:0.1.0-amd64", runner=missing_runner
    )
    burger_image.check_absent(
        f"{burger_image.IMAGE_REPO}:0.1.0", runner=missing_runner
    )

    def not_found_runner(cmd, **kwargs):
        return _completed(
            cmd,
            returncode=1,
            stderr=f"ERROR: {burger_image.IMAGE_REPO}:0.1.0: not found",
        )

    burger_image.check_absent(
        f"{burger_image.IMAGE_REPO}:0.1.0", runner=not_found_runner
    )

    def missing_binary_runner(cmd, **kwargs):
        return _completed(cmd, returncode=127, stderr="manifest unknown")

    with pytest.raises(ValueError, match="Could not confirm tag absence"):
        burger_image.check_absent(
            f"{burger_image.IMAGE_REPO}:0.1.0", runner=missing_binary_runner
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


def test_verify_manifest_requires_distinct_amd64_and_arm64():
    amd64_digest = "sha256:" + "a" * 64
    arm64_digest = "sha256:" + "b" * 64
    payload = {
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {"platform": {"os": "linux", "architecture": "amd64"}, "digest": amd64_digest},
            {"platform": {"os": "linux", "architecture": "arm64"}, "digest": arm64_digest},
            {"platform": {"os": "unknown", "architecture": "unknown"}, "digest": "sha256:" + "c" * 64},
        ],
    }

    def ok_runner(cmd, **kwargs):
        return _completed(cmd, stdout=json.dumps(payload))

    platforms = burger_image.verify_manifest(f"{burger_image.IMAGE_REPO}:0.1.0", runner=ok_runner)
    assert platforms == {"amd64": amd64_digest, "arm64": arm64_digest}

    with pytest.raises(ValueError, match="Refusing unexpected manifest reference"):
        burger_image.verify_manifest(f"{burger_image.IMAGE_REPO}:latest", runner=ok_runner)

    for bad_payload, exc_type, match in (
        ([], TypeError, "JSON object"),
        ({"mediaType": "application/vnd.oci.image.manifest.v1+json", "manifests": []}, ValueError, "mediaType"),
        ({"manifests": ["not-a-dict"]}, TypeError, "entry must be a JSON object"),
        ({"manifests": payload["manifests"][:1]}, ValueError, "missing linux platforms: \\['arm64'\\]"),
        (
            {"manifests": payload["manifests"][:2] + [payload["manifests"][0]]},
            ValueError,
            "Duplicate linux/amd64",
        ),
        (
            {
                "manifests": [
                    {"platform": {"os": "linux", "architecture": "amd64"}, "digest": amd64_digest},
                    {"platform": {"os": "linux", "architecture": "arm64"}, "digest": amd64_digest},
                ]
            },
            ValueError,
            "reuses the same digest",
        ),
    ):
        def bad_runner(cmd, data=bad_payload, **kwargs):
            return _completed(cmd, stdout=json.dumps(data))

        with pytest.raises(exc_type, match=match):
            burger_image.verify_manifest(f"{burger_image.IMAGE_REPO}:0.1.0", runner=bad_runner)


def _inspect_payload(base_name, base_digest, *, arch="amd64", user="vscode", revision="abc123"):
    return json.dumps(
        [
            {
                "Architecture": arch,
                "Config": {
                    "User": user,
                    "Labels": {
                        "org.opencontainers.image.source": "https://github.com/Living-Proof-Labs/example-robotis-burger",
                        "org.opencontainers.image.title": "example-robotis-burger",
                        "org.opencontainers.image.version": "0.1.0",
                        "org.opencontainers.image.base.name": base_name,
                        "org.opencontainers.image.base.digest": base_digest,
                        "org.opencontainers.image.revision": revision,
                        "org.opencontainers.image.licenses": "Apache-2.0",
                    },
                },
            }
        ]
    )


def test_verify_image_checks_metadata_and_offline_demo():
    _, base_name, base_digest = burger_image.read_base_image()
    calls = []
    recorded_dir = None

    def runner(cmd, **kwargs):
        nonlocal recorded_dir
        calls.append(cmd)
        if cmd[:3] == ["docker", "image", "inspect"]:
            return _completed(cmd, stdout=_inspect_payload(base_name, base_digest))
        if "verifier" in cmd:
            mount = cmd[cmd.index("-v") + 1]
            out_dir = Path(mount.split(":", 1)[0])
            recorded_dir = out_dir
            run_dir = out_dir / "runs" / "run-1"
            run_dir.mkdir(parents=True)
            (out_dir / "index.json").write_text(json.dumps({"runs": [{"id": "run-1"}]}))
            (run_dir / "run.json").write_text(
                json.dumps(
                    {
                        "provenance": {
                            "robot": {"name": "robotis-burger", "version": "0.1.0"},
                            "simulator": {"name": "mujoco", "version": "9.5.11"},
                            "image": {"version": "17.9.33"},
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
        expected_revision="abc123",
        runner=runner,
    )
    assert len(calls) == 3
    assert "--pull" in calls[1] and "never" in calls[1]
    assert "--network" in calls[1] and "none" in calls[1]
    assert "--read-only" in calls[2]
    assert "--tmpfs" in calls[2] and "/tmp" in calls[2]
    assert "HOME=/tmp" in calls[2] and "TMPDIR=/tmp" in calls[2]
    assert "--network" in calls[2] and "none" in calls[2]
    assert recorded_dir is not None and not recorded_dir.exists()


def test_verify_image_rejects_bad_metadata_and_demo_outputs():
    _, base_name, base_digest = burger_image.read_base_image()

    def wrong_user(cmd, **kwargs):
        return _completed(cmd, stdout=_inspect_payload(base_name, base_digest, user="root"))

    with pytest.raises(ValueError, match="default user 'vscode'"):
        burger_image.verify_image("img:t", "0.1.0", base_name, base_digest, "amd64", runner=wrong_user)

    def bad_run_id(cmd, **kwargs):
        if cmd[:3] == ["docker", "image", "inspect"]:
            return _completed(cmd, stdout=_inspect_payload(base_name, base_digest))
        if "verifier" in cmd:
            out_dir = Path(cmd[cmd.index("-v") + 1].split(":", 1)[0])
            (out_dir / "index.json").write_text(json.dumps({"runs": [{"id": "../escape"}]}))
        return _completed(cmd)

    with pytest.raises(ValueError, match="invalid id"):
        burger_image.verify_image("img:t", "0.1.0", base_name, base_digest, "amd64", runner=bad_run_id)

    def empty_mcap(cmd, **kwargs):
        if cmd[:3] == ["docker", "image", "inspect"]:
            return _completed(cmd, stdout=_inspect_payload(base_name, base_digest))
        if "verifier" in cmd:
            out_dir = Path(cmd[cmd.index("-v") + 1].split(":", 1)[0])
            run_dir = out_dir / "runs" / "run-1"
            run_dir.mkdir(parents=True)
            (out_dir / "index.json").write_text(json.dumps({"runs": [{"id": "run-1"}]}))
            (run_dir / "run.json").write_text(
                json.dumps(
                    {
                        "provenance": {
                            "robot": {"name": "robotis-burger", "version": "0.1.0"},
                            "simulator": {"name": "mujoco", "version": "9.5.11"},
                            "image": {"version": "17.9.33"},
                        }
                    }
                )
            )
            (run_dir / "trial.mcap").write_bytes(b"")
        return _completed(cmd)

    with pytest.raises(ValueError, match="non-empty MCAP"):
        burger_image.verify_image("img:t", "0.1.0", base_name, base_digest, "amd64", runner=empty_mcap)


def test_main_cli_outputs_and_error_handling(capsys):
    assert burger_image.main(["read-version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"
    assert burger_image.main(["read-base-image"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["base_name"] == "ghcr.io/living-proof-labs/livingproof:17.9.33-development"
    assert burger_image.main(["check-absent", "--image", f"{burger_image.IMAGE_REPO}:latest"]) == 1
    assert "Refusing unexpected or moving" in capsys.readouterr().err


def test_published_image_pin_and_docs_stay_aligned():
    devcontainer = json.loads((ROOT / ".devcontainer/devcontainer.json").read_text(encoding="utf-8"))
    pinned = devcontainer["image"]
    match = re.fullmatch(
        rf"({re.escape(burger_image.IMAGE_REPO)}:(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))@sha256:[0-9a-f]{{64}}",
        pinned,
    )
    assert match is not None, pinned
    published_tag = match.group(1)

    _, base_name, _ = burger_image.read_base_image()
    base_tag = base_name.rsplit("/", 1)[-1]
    contrib_path = ROOT / ".github/workflows/contributor-checks.yml"
    contrib_text = contrib_path.read_text(encoding="utf-8")
    assert f"DEMO_TAG: {published_tag}" in contrib_text
    assert f"PINNED_IMAGE: {pinned}" in contrib_text

    for workflow in (contrib_path, ROOT / ".github/workflows/manual.yml"):
        text = workflow.read_text(encoding="utf-8")
        assert f"image: {pinned}" in text, f"{workflow} does not pin {pinned}"
        assert base_tag not in text

    digest_pattern = re.compile(rf"{re.escape(burger_image.IMAGE_REPO)}:[^\s`]+@sha256:")
    for doc in (ROOT / "README.md", ROOT / "docs/demo.md"):
        text = doc.read_text(encoding="utf-8")
        assert published_tag in text, f"{doc} missing {published_tag}"
        assert digest_pattern.search(text) is None, f"{doc} should reference version tag, not digest"
        assert f"{burger_image.IMAGE_REPO}:latest" not in text

    contribute_text = (ROOT / "docs/contribute.md").read_text(encoding="utf-8")
    assert published_tag.rsplit("/", 1)[-1] in contribute_text
    assert digest_pattern.search(contribute_text) is None
    assert f"{burger_image.IMAGE_REPO}:latest" not in contribute_text

