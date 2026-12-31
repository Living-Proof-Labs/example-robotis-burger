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
    if cache_dir.is_symlink():
        raise RuntimeError(f"Refusing symlinked model cache directory: {cache_dir}")
    cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = cache_dir.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise RuntimeError(f"Model cache path is not a regular directory: {cache_dir}")
    if uid is not None and info.st_uid != uid:
        raise RuntimeError(f"Model cache directory is not owned by current user: {cache_dir}")
    if hasattr(os, "chmod") and uid is not None:
        os.chmod(cache_dir, 0o700)
    return cache_dir


def _derived_model_bytes(upstream_model: Path = _MODEL) -> bytes:
    """Build the runtime MJCF bytes from the unmodified upstream Burger XML.

    The upstream ROBOTIS robotis_tb3 0.2.0 model has no explicit base
    ``<inertial>`` (MuJoCo infers ~4.38 kg from mesh volume, rear of the drive
    axle) and its ``burger_base`` mesh extends to z = -0.00012 m, below both
    the wheels (z = 0) and the rear caster box (z = 0.00049 m). With default
    friction (1.0), the rear chassis drags at ~16 N and cuts steady forward
    speed from 0.18 m/s to ~0.126 m/s. Setting ``priority="1" condim="1"`` on
    the base mesh and rear caster box preserves solid floor/wall contact while
    removing tangential drag to approximate a free-rolling rear ball caster.
    """
    tree = ET.parse(upstream_model)
    root = tree.getroot()
    compiler = root.find("compiler")
    if compiler is None:
        raise ValueError(f"Missing <compiler> element in {upstream_model}")
    compiler.set("meshdir", (upstream_model.parent / "assets").resolve().as_posix())

    patched = 0
    for geom in root.findall("./worldbody/body[@name='base']/geom"):
        if geom.get("mesh") == "burger_base" or geom.get("type") == "box":
            geom.set("priority", "1")
            geom.set("condim", "1")
            patched += 1
    if patched != 2:
        raise ValueError(
            f"Expected 2 rear-support geoms (burger_base mesh and caster box) in "
            f"{upstream_model}, found {patched}"
        )

    header = (
        b"<!-- Derived from unmodified upstream turtlebot3_burger.xml: "
        b"priority=1 condim=1 on burger_base mesh and rear caster box -->\n"
    )
    return header + ET.tostring(root, encoding="utf-8") + b"\n"


def _derived_model_path(upstream_model: Path = _MODEL) -> Path:
    """Write (if needed) and return the deterministic derived MJCF path."""
    xml_bytes = _derived_model_bytes(upstream_model)
    digest = sha256(xml_bytes).hexdigest()
    cache_dir = _runtime_cache_dir()
    target = cache_dir / f"turtlebot3_burger-{digest[:16]}.xml"
    uid = os.geteuid() if hasattr(os, "geteuid") else None
    if target.exists() or target.is_symlink():
        info = target.lstat()
        if (
            stat.S_ISREG(info.st_mode)
            and (uid is None or info.st_uid == uid)
            and target.read_bytes() == xml_bytes
        ):
            return target
    fd, tmp_name = tempfile.mkstemp(prefix=".burger-", suffix=".xml", dir=cache_dir)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(xml_bytes)
        os.replace(tmp_name, target)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return target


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
        path = _derived_model_path(_MODEL)
        model = RobotModel("mjcf", str(path), sha256(path.read_bytes()).hexdigest(),
                           "base", None, _WHEELS, (), 0.02)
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
