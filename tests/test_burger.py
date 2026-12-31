# SPDX-License-Identifier: Apache-2.0
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
from livingproof_robot import load_robot

from livingproof_robotis_burger import (
    _MODEL,
    Burger,
    _derived_model_bytes,
    _derived_model_path,
    _runtime_cache_dir,
)

WHEELS = ("wheel_left_actuator", "wheel_right_actuator")


def test_installed_registration_and_model():
    assert version("livingproof-robotis-burger") == "0.1.0"
    robot = load_robot("robotis-burger")
    assert isinstance(robot, Burger)
    model = robot.model()
    assert model.actuators == WHEELS
    assert model.base_body == "base"
    derived = Path(model.path)
    assert derived != _MODEL
    assert derived.is_file()
    assert model.sha256 == sha256(derived.read_bytes()).hexdigest()
    assert robot.model() == model


def test_derived_model_keeps_upstream_intact_and_removes_rear_drag():
    model_dir = _MODEL.parent
    checksum_lines = [
        line.split()
        for line in (model_dir / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(checksum_lines) == 6
    for digest, rel_path in checksum_lines:
        asset = model_dir / rel_path
        assert asset.is_file(), f"Missing staged asset: {rel_path}"
        assert sha256(asset.read_bytes()).hexdigest() == digest, rel_path

    root = ET.fromstring(_derived_model_bytes(_MODEL))
    compiler = root.find("compiler")
    assert compiler is not None
    assert compiler.get("meshdir") == (model_dir / "assets").resolve().as_posix()

    base_geoms = root.findall("./worldbody/body[@name='base']/geom")
    assert len(base_geoms) == 3
    for geom in base_geoms:
        if geom.get("mesh") == "burger_base" or geom.get("type") == "box":
            assert geom.get("priority") == "1"
            assert geom.get("condim") == "1"
        else:
            assert geom.get("mesh") == "lds"
            assert geom.get("priority") is None
            assert geom.get("condim") is None

    for wheel_body in ("wheel_left_link", "wheel_right_link"):
        wheel_geoms = root.findall(f".//body[@name='{wheel_body}']/geom")
        assert len(wheel_geoms) == 1
        assert wheel_geoms[0].get("priority") is None
        assert wheel_geoms[0].get("condim") is None


def test_derived_model_rejects_malformed_xml_and_unsafe_cache(tmp_path, monkeypatch):
    import os

    bad_no_compiler = tmp_path / "no_compiler.xml"
    bad_no_compiler.write_text("<mujoco><worldbody/></mujoco>", encoding="utf-8")
    with pytest.raises(ValueError, match="<compiler>"):
        _derived_model_bytes(bad_no_compiler)

    bad_geoms = tmp_path / "bad_geoms.xml"
    bad_geoms.write_text(
        '<mujoco><compiler meshdir="assets"/><worldbody><body name="base">'
        '<geom type="mesh" mesh="burger_base"/>'
        '<geom type="mesh" mesh="burger_base"/></body></worldbody></mujoco>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="1 burger_base mesh and 1 rear caster box"):
        _derived_model_bytes(bad_geoms)

    uid = os.geteuid() if hasattr(os, "geteuid") else None
    link_name = f"livingproof-robotis-burger-{uid}" if uid is not None else "livingproof-robotis-burger"

    # Symlinked cache directory must be refused.
    sym_root = tmp_path / "sym"
    sym_root.mkdir()
    real_dir = sym_root / "real"
    real_dir.mkdir()
    (sym_root / link_name).symlink_to(real_dir)
    monkeypatch.setattr("livingproof_robotis_burger.tempfile.tempdir", str(sym_root))
    with pytest.raises(RuntimeError, match="symlinked"):
        _runtime_cache_dir()

    # Non-directory regular file at cache path must raise a clear RuntimeError.
    file_root = tmp_path / "file"
    file_root.mkdir()
    (file_root / link_name).write_text("not a dir", encoding="utf-8")
    monkeypatch.setattr("livingproof_robotis_burger.tempfile.tempdir", str(file_root))
    with pytest.raises(RuntimeError, match="not a regular directory"):
        _runtime_cache_dir()

    # Corrupted and symlinked target files inside a valid cache dir are replaced atomically.
    ok_root = tmp_path / "ok"
    ok_root.mkdir()
    monkeypatch.setattr("livingproof_robotis_burger.tempfile.tempdir", str(ok_root))
    expected_bytes = _derived_model_bytes(_MODEL)
    expected_digest = sha256(expected_bytes).hexdigest()
    path, digest = _derived_model_path(_MODEL)
    assert digest == expected_digest
    assert path.read_bytes() == expected_bytes

    path.write_bytes(b"corrupted")
    repaired, repaired_digest = _derived_model_path(_MODEL)
    assert repaired == path and repaired_digest == expected_digest
    assert repaired.read_bytes() == expected_bytes

    decoy = ok_root / "decoy.xml"
    decoy.write_bytes(b"decoy")
    path.unlink()
    path.symlink_to(decoy)
    replaced, replaced_digest = _derived_model_path(_MODEL)
    assert replaced == path and replaced_digest == expected_digest
    assert not replaced.is_symlink()
    assert replaced.read_bytes() == expected_bytes
    assert decoy.read_bytes() == b"decoy"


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
