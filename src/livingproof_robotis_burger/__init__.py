# SPDX-License-Identifier: Apache-2.0
"""Simulation-only differential-drive mapping for the vendor Burger MJCF."""

from hashlib import sha256
from math import isclose
from pathlib import Path

from livingproof_robot import (
    RobotCapability,
    RobotModel,
    RobotObservation,
    validate_command,
    validate_model,
    validate_targets,
)

_MODEL = Path(__file__).with_name("model") / "turtlebot3_burger.xml"
_WHEELS = ("wheel_left_actuator", "wheel_right_actuator")
_RADIUS_M = 0.033
_HALF_TRACK_M = 0.08
_WHEEL_LIMIT_RAD_S = 0.22 / _RADIUS_M


class Burger:
    """Convert a base-frame twist to the original MJCF's wheel velocity actuators."""

    def __init__(self):
        self._targets = dict.fromkeys(_WHEELS, 0.0)

    def capabilities(self):
        return [RobotCapability("differential-drive")]

    def model(self):
        model = RobotModel("mjcf", str(_MODEL), sha256(_MODEL.read_bytes()).hexdigest(),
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
