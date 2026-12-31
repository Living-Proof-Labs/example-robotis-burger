<!-- SPDX-License-Identifier: Apache-2.0 -->

# MuJoCo hallway demo

[Open the recorded Burger demo](https://burger-mujoco-report.living-proof-0894.chatgpt.site/#run=01a29250-2f3d-7430-ba46-2ef4bcfe79f5).
This public snapshot shows one simulation run; it is not the released
repository manual.

To record a fresh offline run with no install or build, use the published
multi-arch (`linux/amd64` and `linux/arm64`) `example-robotis-burger:0.1.0`
image tag:

```sh
mkdir -p burger-results
docker run --rm --network none --read-only \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -e TMPDIR=/tmp --tmpfs /tmp \
  -v "$PWD/burger-results:/results" \
  ghcr.io/living-proof-labs/example-robotis-burger:0.1.0 \
  livingproof verifier run \
    --config /opt/livingproof-burger/verify.json \
    --output /results
```

The published `example-robotis-burger:0.1.0` image is an earlier snapshot using Living Proof 17.8.3 and MuJoCo provider 9.3.14.

The [checked-in verifier configuration](../.github/livingproof/verify.json)
uses Burger 0.1.0 with MuJoCo provider 9.5.11 and the released
`hallway-open@0.2.0` world. The robot starts at the center. It receives a
forward speed command of 0.18 m/s for up to 24 seconds. The
[provider](../src/livingproof_robotis_burger/__init__.py) maps the base
velocity to the ROBOTIS model's two wheel velocity actuators and rejects
lateral motion commands.

The frozen `example-robotis-burger:0.1.0` image and earlier snapshots (including
`01a29250-2f3d-7430-ba46-2ef4bcfe79f5`) drive at about 0.126 m/s (3.00 m in
23.84 s) rather than 0.18 m/s. In the unmodified upstream `robotis_tb3` 0.2.0
model (`f5b599a7`), `burger_base.stl` reaches `z = -0.00012 m` (below the
wheels at `z = 0.000 m` and the rear caster box at `z = 0.00049 m`), `base`
lacks an explicit `<inertial>` element (MuJoCo infers about 4.38 kg from mesh
volume, rear of the drive axle), and default Coulomb friction (1.0) applies to
the rear chassis. That rear-chassis drag (~16 N average) slows the wheels and
cuts effective forward travel per wheel radian from 0.033 m to 0.0245 m.

The provider now keeps all six upstream model files unmodified on disk and
derives a runtime MJCF wrapper in the temporary directory setting
`priority="1" condim="1"` on the `burger_base` mesh and rear caster box. Solid
floor and wall collisions remain enabled without tangential rear-support drag,
so an end-to-end `livingproof verifier run` (MuJoCo provider 9.3.14) tracks the
commanded 0.18 m/s speed at about 0.179 m/s steady state (0.0330 m/rad), exiting
the 3.0 m hallway in 16.82 s. The previously published
`example-robotis-burger:0.1.0` image predates this wrapper and still exhibits
~0.126 m/s until a newer image release is published.

Run **Actions → Verify and report** for a new report. The workflow attaches
the results and a browser-readable report for that exact run. Open the
screencast and the recorded motion evidence to inspect what happened.

Run Integrity describes whether the simulation ran and the evidence was
recorded. It does not check speed. The legged `walk-hallway` evaluator is not
applied, so this is not a passing scenario grade. A run can record `left-world`
when it crosses the world boundary; without a declared scenario exit, that is
not `mission-done`. Neither a simulation outcome nor the video verifies
hardware.
