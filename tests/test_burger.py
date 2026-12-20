# SPDX-License-Identifier: Apache-2.0
from importlib.metadata import version

import pytest
from livingproof_robot import load_robot

from livingproof_robotis_burger import Burger

WHEELS = ("wheel_left_actuator", "wheel_right_actuator")


def test_installed_registration_and_model():
    assert version("livingproof-robotis-burger") == "0.1.0"
    robot = load_robot("robotis-burger")
    assert isinstance(robot, Burger)
    assert robot.model().actuators == WHEELS
    assert robot.model().base_body == "base"


def test_forward_reverse_turn_and_saturation():
    robot = Burger()

    def targets(vx, wz):
        return list(robot.control({}, {"velocity_command": [vx, 0, wz]}).values())

    assert targets(0.18, 0.0) == pytest.approx([0.18 / 0.033] * 2)
    assert targets(-0.18, 0.0) == pytest.approx([-0.18 / 0.033] * 2)
    assert targets(0.0, 1.0) == pytest.approx([-0.08 / 0.033, 0.08 / 0.033])
    assert max(targets(0.8, 1.0)) == pytest.approx(0.22 / 0.033)
    assert robot.control({}, {}) == dict.fromkeys(WHEELS, 0.0)
    with pytest.raises(ValueError, match="lateral"):
        robot.control({}, {"velocity_command": [0, 0.1, 0]})


def test_observation_captures_targets_without_a_simulator():
    robot = Burger()
    robot.apply({"velocity_command": [0.18, 0, 0]})
    assert robot.observe().values["actuator_targets"] == robot.control(
        {}, {"velocity_command": [0.18, 0, 0]}
    )
