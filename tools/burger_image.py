# SPDX-License-Identifier: Apache-2.0
"""Check, inspect, and verify the example-robotis-burger multi-arch image."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE_REPO = "ghcr.io/living-proof-labs/example-robotis-burger"
BASE_REPO = "ghcr.io/living-proof-labs/livingproof"
SUPPORTED_ARCHES = ("amd64", "arm64")
INDEX_MEDIA_TYPES = frozenset(
    {
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
    }
)
SEMVER = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
SAFE_RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
TAG_REF = re.compile(
    rf"{re.escape(IMAGE_REPO)}:(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-(?:{'|'.join(SUPPORTED_ARCHES)}))?"
)
INDEX_REF = re.compile(
    rf"{re.escape(IMAGE_REPO)}(?::(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)|@sha256:[0-9a-f]{{64}})"
)
BASE_IMAGE_REF = re.compile(
    rf"({re.escape(BASE_REPO)}:[A-Za-z0-9_][A-Za-z0-9_.-]{{0,127}})@(sha256:[0-9a-f]{{64}})"
)
ABSENT_MARKERS = (
    "manifest unknown",
    "name unknown",
    "no such manifest",
    "manifest not found",
    "repository does not exist",
    "404 not found",
)


def read_project_version(pyproject_path=ROOT / "pyproject.toml"):
    """Return and validate ``[project].version`` from ``pyproject.toml``."""
    data = tomllib.loads(Path(pyproject_path).read_text(encoding="utf-8"))
    version = data.get("project", {}).get("version", "")
    if not isinstance(version, str) or SEMVER.fullmatch(version) is None:
        raise ValueError(f"Expected semantic version X.Y.Z in {pyproject_path}, got {version!r}")
    return version


def _unquote(value):
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def read_base_image(dockerfile_path=ROOT / "Dockerfile"):
    """Return ``(full_ref, base_name, base_digest)`` from ``ARG BASE_IMAGE=``."""
    for line in Path(dockerfile_path).read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("ARG BASE_IMAGE="):
            value = _unquote(stripped.split("=", 1)[1].strip())
            match = BASE_IMAGE_REF.fullmatch(value)
            if match is None:
                raise ValueError(
                    f"ARG BASE_IMAGE must pin a {BASE_REPO} tag and sha256 digest, got {value!r}"
                )
            base_name, base_digest = match.group(1), match.group(2)
            expected_base_version(base_name)
            return value, base_name, base_digest
    raise ValueError(f"Missing ARG BASE_IMAGE= in {dockerfile_path}")


def expected_base_version(base_name):
    """Extract the Living Proof runtime version from ``repo:<version>-development``."""
    tag = base_name.rsplit(":", 1)[-1]
    version = tag.removesuffix("-development")
    if SEMVER.fullmatch(version) is None:
        raise ValueError(f"Could not extract Living Proof version from {base_name!r}")
    return version


def is_absent_error(output, image_ref, returncode):
    """Return True when ``imagetools inspect`` failed because the tag does not exist."""
    if returncode == 127:
        return False
    lowered = output.lower()
    if any(marker in lowered for marker in ABSENT_MARKERS):
        return True
    ref_lower = image_ref.lower()
    return any(
        line.strip().endswith(f"{ref_lower}: not found")
        or line.strip().endswith(f"{ref_lower}: not found.")
        for line in lowered.splitlines()
    )


def check_absent(image_ref, runner=subprocess.run):
    """Fail unless ``docker buildx imagetools inspect`` confirms the tag is absent."""
    if TAG_REF.fullmatch(image_ref) is None:
        raise ValueError(
            f"Refusing unexpected or moving image tag: {image_ref}. "
            f"Expected {IMAGE_REPO}:<X.Y.Z> or <X.Y.Z>-amd64/-arm64."
        )
    result = runner(
        ["docker", "buildx", "imagetools", "inspect", image_ref],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0:
        raise ValueError(
            f"Immutable image tag already exists: {image_ref}. "
            "Bump [project].version in pyproject.toml to publish a new image."
        )
    combined = f"{result.stdout}\n{result.stderr}".strip()
    if is_absent_error(combined, image_ref, result.returncode):
        print(f"confirmed absent: {image_ref}")
        return
    raise ValueError(f"Could not confirm tag absence for {image_ref}: {combined}")


def verify_manifest(image_ref, runner=subprocess.run):
    """Confirm a registry reference is a multi-arch index with distinct amd64 and arm64 digests."""
    if INDEX_REF.fullmatch(image_ref) is None:
        raise ValueError(
            f"Refusing unexpected manifest reference: {image_ref}. "
            f"Expected {IMAGE_REPO}:<X.Y.Z> or {IMAGE_REPO}@sha256:<64 hex>."
        )
    inspected = runner(
        ["docker", "buildx", "imagetools", "inspect", "--raw", image_ref],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(inspected.stdout)
    if not isinstance(payload, dict):
        raise TypeError("Manifest index payload must be a JSON object")
    media_type = payload.get("mediaType")
    if media_type is not None and media_type not in INDEX_MEDIA_TYPES:
        raise ValueError(f"Unexpected manifest index mediaType for {image_ref}: {media_type!r}")
    manifests = payload.get("manifests")
    if not isinstance(manifests, list) or not manifests:
        raise ValueError(f"Expected a multi-arch manifest index for {image_ref}")
    platforms = {}
    for entry in manifests:
        if not isinstance(entry, dict):
            raise TypeError(f"Manifest index entry must be a JSON object, got {type(entry).__name__}")
        platform = entry.get("platform")
        if not isinstance(platform, dict):
            continue
        if platform.get("os") != "linux":
            continue
        arch = platform.get("architecture")
        digest = entry.get("digest")
        if arch in SUPPORTED_ARCHES:
            if not isinstance(digest, str) or DIGEST.fullmatch(digest) is None:
                raise ValueError(f"Invalid digest for linux/{arch} in {image_ref}: {digest!r}")
            if arch in platforms:
                raise ValueError(f"Duplicate linux/{arch} manifest entry in {image_ref}")
            platforms[arch] = digest
    missing = [arch for arch in SUPPORTED_ARCHES if arch not in platforms]
    if missing:
        raise ValueError(f"Manifest index {image_ref} is missing linux platforms: {missing}")
    if len(set(platforms.values())) != len(SUPPORTED_ARCHES):
        raise ValueError(f"Manifest index {image_ref} reuses the same digest across architectures")
    print(f"verified manifest index {image_ref}: {platforms}")
    return platforms


def _sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_image(
    image_ref,
    expected_version,
    expected_base_name,
    expected_base_digest,
    expected_arch,
    expected_revision=None,
    runner=subprocess.run,
    repo_root=ROOT,
    run_demo=True,
):
    """Check metadata, licenses, contributor tooling, and the offline Burger demo."""
    if SEMVER.fullmatch(expected_version) is None:
        raise ValueError(f"Invalid expected version: {expected_version!r}")
    if DIGEST.fullmatch(expected_base_digest) is None:
        raise ValueError(f"Invalid expected base digest: {expected_base_digest!r}")
    if expected_arch not in SUPPORTED_ARCHES:
        raise ValueError(f"Unsupported architecture: {expected_arch!r}")

    base_version = expected_base_version(expected_base_name)
    inspected = runner(
        ["docker", "image", "inspect", image_ref],
        capture_output=True,
        text=True,
        check=True,
    )
    infos = json.loads(inspected.stdout)
    if not isinstance(infos, list) or not infos or not isinstance(infos[0], dict):
        raise ValueError(f"Expected non-empty JSON array from docker image inspect for {image_ref}")
    info = infos[0]
    if info.get("Architecture") != expected_arch:
        raise ValueError(f"Expected architecture {expected_arch}, got {info.get('Architecture')!r}")
    config = info.get("Config") or {}
    if config.get("User") != "vscode":
        raise ValueError(f"Expected default user 'vscode', got {config.get('User')!r}")
    labels = config.get("Labels") or {}
    expected_labels = {
        "org.opencontainers.image.source": "https://github.com/Living-Proof-Labs/example-robotis-burger",
        "org.opencontainers.image.title": "example-robotis-burger",
        "org.opencontainers.image.version": expected_version,
        "org.opencontainers.image.base.name": expected_base_name,
        "org.opencontainers.image.base.digest": expected_base_digest,
        "org.opencontainers.image.licenses": "Apache-2.0",
    }
    if expected_revision is not None:
        expected_labels["org.opencontainers.image.revision"] = expected_revision
    for key, value in expected_labels.items():
        if labels.get(key) != value:
            raise ValueError(f"Label {key}: expected {value!r}, got {labels.get(key)!r}")

    expected_license_sha = _sha256_file(repo_root / "LICENSE")
    expected_robotis_license_sha = _sha256_file(
        repo_root / "src/livingproof_robotis_burger/model/LICENSE"
    )
    expected_sums_sha = _sha256_file(
        repo_root / "src/livingproof_robotis_burger/model/SHA256SUMS"
    )

    probe = r"""
set -euo pipefail
test "$(id -u)" = "1000"
test "$(id -un)" = "vscode"
test "$LIVINGPROOF_IMAGE_VERSION" = "$EXPECTED_BASE_VERSION"
test "$LIVINGPROOF_BURGER_IMAGE_VERSION" = "$EXPECTED_VERSION"
test "$LIVINGPROOF_BURGER_VERIFY_CONFIG" = "/opt/livingproof-burger/verify.json"

for tool in gh task node npm uv mcap jq git curl livingproof; do
  command -v "$tool" >/dev/null
  "$tool" --version >/dev/null 2>&1 || "$tool" --help >/dev/null
done

echo "${EXPECTED_LICENSE_SHA}  /opt/livingproof-burger/LICENSE" | sha256sum -c -
echo "${EXPECTED_ROBOTIS_LICENSE_SHA}  /opt/livingproof-burger/ROBOTIS-model-LICENSE" | sha256sum -c -
echo "${EXPECTED_SUMS_SHA}  /opt/livingproof-burger/ROBOTIS-model-SHA256SUMS" | sha256sum -c -

/opt/livingproof/bin/python - <<'PY'
import hashlib
import importlib.metadata as metadata
import os
from pathlib import Path
from livingproof_robot import load_robot
import livingproof_robotis_burger

expected_version = os.environ["EXPECTED_VERSION"]
expected_base_version = os.environ["EXPECTED_BASE_VERSION"]
assert metadata.version("livingproof") == expected_base_version
assert metadata.version("livingproof-robotis-burger") == expected_version

dist = metadata.distribution("livingproof-robotis-burger")
license_files = [p for p in (dist.files or []) if p.name == "LICENSE" and "licenses" in p.parts]
assert license_files, "wheel LICENSE notice missing from dist-info"
wheel_license = dist.locate_file(license_files[0]).read_bytes()
assert hashlib.sha256(wheel_license).hexdigest() == os.environ["EXPECTED_LICENSE_SHA"]

model_dir = Path(livingproof_robotis_burger.__file__).with_name("model")
sums_text = (model_dir / "SHA256SUMS").read_text(encoding="utf-8")
assert hashlib.sha256((model_dir / "SHA256SUMS").read_bytes()).hexdigest() == os.environ["EXPECTED_SUMS_SHA"]
entries = [line.split() for line in sums_text.splitlines() if line.strip()]
assert len(entries) == 6
for digest, relpath in entries:
    target = model_dir / relpath
    assert target.is_file(), f"missing model file: {target}"
    assert hashlib.sha256(target.read_bytes()).hexdigest() == digest, f"checksum mismatch: {relpath}"
assert hashlib.sha256((model_dir / "LICENSE").read_bytes()).hexdigest() == os.environ["EXPECTED_ROBOTIS_LICENSE_SHA"]

robot = load_robot("robotis-burger")
assert robot.model().actuators == ("wheel_left_actuator", "wheel_right_actuator")
assert robot.model().base_body == "base"
print("burger wheel, licenses, assets, and entry point verified")
PY
"""
    runner(
        [
            "docker",
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            "-e",
            f"EXPECTED_VERSION={expected_version}",
            "-e",
            f"EXPECTED_BASE_VERSION={base_version}",
            "-e",
            f"EXPECTED_LICENSE_SHA={expected_license_sha}",
            "-e",
            f"EXPECTED_ROBOTIS_LICENSE_SHA={expected_robotis_license_sha}",
            "-e",
            f"EXPECTED_SUMS_SHA={expected_sums_sha}",
            "--entrypoint",
            "bash",
            image_ref,
            "-c",
            probe,
        ],
        check=True,
    )

    if not run_demo:
        return

    results_dir = Path(tempfile.mkdtemp(prefix="burger-demo-verify-"))
    try:
        uid = os.getuid()
        gid = os.getgid()
        runner(
            [
                "docker",
                "run",
                "--rm",
                "--pull",
                "never",
                "--network",
                "none",
                "--read-only",
                "--tmpfs",
                "/tmp",
                "--user",
                f"{uid}:{gid}",
                "-e",
                "HOME=/tmp",
                "-e",
                "TMPDIR=/tmp",
                "-v",
                f"{results_dir}:/results",
                image_ref,
                "livingproof",
                "verifier",
                "run",
                "--config",
                "/opt/livingproof-burger/verify.json",
                "--output",
                "/results",
            ],
            check=True,
        )
        index_path = results_dir / "index.json"
        if not index_path.is_file():
            raise ValueError(f"Offline demo did not write {index_path}")
        index_data = json.loads(index_path.read_text(encoding="utf-8"))
        runs = index_data.get("runs") or []
        if len(runs) != 1:
            raise ValueError(f"Expected 1 recorded demo run in index.json, found {len(runs)}")
        run_id = runs[0].get("id")
        if not isinstance(run_id, str) or SAFE_RUN_ID.fullmatch(run_id) is None:
            raise ValueError(f"Recorded demo run has invalid id: {run_id!r}")
        run_json_path = results_dir / "runs" / run_id / "run.json"
        if not run_json_path.is_file():
            raise ValueError(f"Missing recorded run.json at {run_json_path}")
        run_data = json.loads(run_json_path.read_text(encoding="utf-8"))
        provenance = run_data.get("provenance") or {}
        robot_prov = provenance.get("robot") or {}
        sim_prov = provenance.get("simulator") or {}
        image_prov = provenance.get("image") or {}
        if robot_prov.get("name") != "robotis-burger":
            raise ValueError(f"Unexpected robot provenance: {robot_prov!r}")
        if robot_prov.get("version") != expected_version:
            raise ValueError(
                f"Expected robot version {expected_version!r}, got {robot_prov.get('version')!r}"
            )
        if sim_prov.get("name") != "mujoco":
            raise ValueError(f"Unexpected simulator provenance: {sim_prov!r}")
        if image_prov.get("version") != base_version:
            raise ValueError(
                f"Expected base image version {base_version!r}, got {image_prov.get('version')!r}"
            )
        run_dir = run_json_path.parent
        mcap_files = [p for p in run_dir.rglob("*.mcap") if p.stat().st_size > 0]
        if not mcap_files:
            raise ValueError(f"Offline demo did not record a non-empty MCAP file under {run_dir}")
        print(
            f"verified offline Burger MuJoCo demo run {run_id}: "
            f"{len(mcap_files)} MCAP file(s), robot={robot_prov.get('name')}@{robot_prov.get('version')}, "
            f"sim={sim_prov.get('name')}@{sim_prov.get('version')}"
        )
    finally:
        shutil.rmtree(results_dir, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("read-version", help="Print validated [project].version")
    subparsers.add_parser("read-base-image", help="Print ARG BASE_IMAGE fields as JSON")

    absent_parser = subparsers.add_parser(
        "check-absent", help="Fail unless an immutable tag is absent in the registry"
    )
    absent_parser.add_argument("--image", required=True)

    manifest_parser = subparsers.add_parser(
        "verify-manifest", help="Confirm a published index covers linux/amd64 and linux/arm64"
    )
    manifest_parser.add_argument("--image", required=True)

    verify_parser = subparsers.add_parser(
        "verify", help="Verify image labels, licenses, tooling, and the offline Burger demo"
    )
    verify_parser.add_argument("--image", required=True)
    verify_parser.add_argument("--arch", required=True, choices=SUPPORTED_ARCHES)
    verify_parser.add_argument("--version", required=True)
    verify_parser.add_argument("--base-name", required=True)
    verify_parser.add_argument("--base-digest", required=True)
    verify_parser.add_argument("--revision", default=None)
    verify_parser.add_argument("--skip-demo", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.command == "read-version":
            print(read_project_version())
        elif args.command == "read-base-image":
            full_ref, base_name, base_digest = read_base_image()
            print(json.dumps({"image": full_ref, "base_name": base_name, "base_digest": base_digest}))
        elif args.command == "check-absent":
            check_absent(args.image)
        elif args.command == "verify-manifest":
            verify_manifest(args.image)
        elif args.command == "verify":
            verify_image(
                image_ref=args.image,
                expected_version=args.version,
                expected_base_name=args.base_name,
                expected_base_digest=args.base_digest,
                expected_arch=args.arch,
                expected_revision=args.revision,
                run_demo=not args.skip_demo,
            )
    except (ValueError, TypeError, subprocess.SubprocessError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
