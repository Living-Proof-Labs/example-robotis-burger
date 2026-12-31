# SPDX-License-Identifier: Apache-2.0
"""Simulation-only differential-drive mapping for the vendor Burger MJCF."""

from hashlib import sha256
from math import isclose
import os
from pathlib import Path
import stat
import tempfile
import xml.etree.ElementTree as ET

from livingproof_robot import (
    RobotCapability,
    RobotModel,
    RobotObservation,
    validate_command,
    validate_model,
    validate_targets,
)

_MODEL = Path(__file__).with_name("model") / "turtlebot3_burger.xml"
_DERIVED_DIR_PREFIX = "livingproof-robotis-burger"
_WHEELS = ("wheel_left_actuator", "wheel_right_actuator")
_RADIUS_M = 0.033
_HALF_TRACK_M = 0.08
_WHEEL_LIMIT_RAD_S = 0.22 / _RADIUS_M


def _runtime_cache_dir() -> Path:
    """Return a user-owned temporary directory for the derived MJCF wrapper."""
    base = Path(tempfile.gettempdir())
    uid = os.geteuid() if hasattr(os, "geteuid") else None
    cache_dir = base / (f"{_DERIVED_DIR_PREFIX}-{uid}" if uid is not None else _DERIVED_DIR_PREFIX)
    if cache_dir.exists() or cache_dir.is_symlink():
        info = cache_dir.lstat()
        if stat.S_ISLNK(info.st_mode):
            raise RuntimeError(
                f"Refusing symlinked model cache directory: {cache_dir}. "
                "Set TMPDIR to a private user-owned directory."
            )
        if not stat.S_ISDIR(info.st_mode):
            raise RuntimeError(
                f"Model cache path is not a regular directory: {cache_dir}. "
                "Set TMPDIR to a private user-owned directory."
            )
    else:
        cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        dir_fd = os.open(cache_dir, flags)
    except OSError as exc:
        raise RuntimeError(
            f"Refusing unsafe model cache directory: {cache_dir}. "
            "Set TMPDIR to a private user-owned directory."
        ) from exc
    try:
        info = os.fstat(dir_fd)
        if not stat.S_ISDIR(info.st_mode):
            raise RuntimeError(
                f"Model cache path is not a regular directory: {cache_dir}. "
                "Set TMPDIR to a private user-owned directory."
            )
        if uid is not None and info.st_uid != uid:
            raise RuntimeError(
                f"Model cache directory is not owned by current user: {cache_dir}. "
                "Set TMPDIR to a private user-owned directory."
            )
        if hasattr(os, "fchmod") and uid is not None and stat.S_IMODE(info.st_mode) != 0o700:
            os.fchmod(dir_fd, 0o700)
    finally:
        os.close(dir_fd)
    return cache_dir


def _derived_model_bytes(upstream_model: Path = _MODEL) -> bytes:
    """Build the runtime MJCF bytes from the unmodified upstream Burger XML.

    The upstream ROBOTIS robotis_tb3 0.2.0 model has no explicit base
    ``<inertial>`` (MuJoCo infers ~4.38 kg from the mesh geometry, rear of the
    drive axle) and its ``burger_base`` mesh extends to z = -0.00012 m, below
    both the wheels (z = 0) and the rear caster box (z = 0.00049 m). With
    default friction (1.0), the rear chassis drags at ~16 N and cuts steady
    forward speed from 0.18 m/s to ~0.126 m/s. Setting
    ``priority="1" condim="1"`` on the base mesh and rear caster box preserves
    solid floor/wall contact while removing tangential drag to approximate a
    free-rolling rear ball caster (tangential wall-scrape friction on
    ``burger_base`` is also removed).
    """
    tree = ET.parse(upstream_model)
    root = tree.getroot()
    compiler = root.find("compiler")
    if compiler is None:
        raise ValueError(f"Missing <compiler> element in {upstream_model}")
    meshdir = compiler.get("meshdir", "assets")
    compiler.set("meshdir", (upstream_model.parent / meshdir).resolve().as_posix())

    base_meshes = 0
    caster_boxes = 0
    for geom in root.findall("./worldbody/body[@name='base']/geom"):
        if geom.get("mesh") == "burger_base":
            geom.set("priority", "1")
            geom.set("condim", "1")
            base_meshes += 1
        elif geom.get("type") == "box":
            geom.set("priority", "1")
            geom.set("condim", "1")
            caster_boxes += 1
    if base_meshes != 1 or caster_boxes != 1:
        raise ValueError(
            f"Expected 1 burger_base mesh and 1 rear caster box in {upstream_model}, "
            f"found {base_meshes} mesh(es) and {caster_boxes} box(es)"
        )

    header = (
        b"<!-- Derived from unmodified upstream turtlebot3_burger.xml: "
        b"priority=1 condim=1 on burger_base mesh and rear caster box -->\n"
    )
    return header + ET.tostring(root, encoding="utf-8") + b"\n"


def _derived_model_path(upstream_model: Path = _MODEL) -> tuple[Path, str]:
    """Write (if needed) and return the derived MJCF path and SHA-256 digest."""
    xml_bytes = _derived_model_bytes(upstream_model)
    digest = sha256(xml_bytes).hexdigest()
    cache_dir = _runtime_cache_dir()
    target = cache_dir / f"turtlebot3_burger-{digest[:16]}.xml"
    uid = os.geteuid() if hasattr(os, "geteuid") else None
    try:
        fd_read = os.open(target, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        fd_read = None
    if fd_read is not None:
        try:
            info = os.fstat(fd_read)
            if (
                stat.S_ISREG(info.st_mode)
                and (uid is None or info.st_uid == uid)
                and os.read(fd_read, len(xml_bytes) + 1) == xml_bytes
            ):
                return target, digest
        finally:
            os.close(fd_read)

    fd, tmp_name = tempfile.mkstemp(prefix=".burger-", suffix=".xml", dir=cache_dir)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(xml_bytes)
        os.replace(tmp_name, target)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target, digest


class Burger:
    """Convert a base-frame twist to the Burger MJCF's wheel velocity actuators.

    Uses a derived runtime MJCF wrapper that keeps the bundled upstream ROBOTIS
    model files unmodified while setting frictionless rear-support contacts so
    the chassis does not drag on the floor.
    """

    def __init__(self):
        self._targets = dict.fromkeys(_WHEELS, 0.0)

    def capabilities(self):
        return [RobotCapability("differential-drive")]

    def model(self):
        path, digest = _derived_model_path(_MODEL)
        model = RobotModel("mjcf", str(path), digest, "base", None, _WHEELS, (), 0.02)
        validate_model(model)
        return model

    def control(self, sensors, command):
        validate_command(command)
        vx, vy, omega = command.get("velocity_command", (0.0, 0.0, 0.0))
        if not isclose(vy, 0.0, rel_tol=0.0, abs_tol=1e-12):
            raise ValueError("Burger differential drive cannot execute lateral velocity")
        left = vx / _RADIUS_M - (_HALF_TRACK_M / _RADIUS_M) * omega
        right = vx / _RADIUS_M + (_HALF_TRACK_M / _RADIUS_M) * omega
        peak = max(abs(left), abs(right))
        if peak > _WHEEL_LIMIT_RAD_S:
            # Scale both wheels together to preserve the demanded curvature.
            scale = _WHEEL_LIMIT_RAD_S / peak
            left, right = left * scale, right * scale
        targets = dict(zip(_WHEELS, (left, right), strict=True))
        validate_targets(targets, _WHEELS)
        return targets

    def apply(self, inputs):
        self._targets = self.control({}, inputs)

    def observe(self):
        return RobotObservation(0.0, {"actuator_targets": dict(self._targets)})
