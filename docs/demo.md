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
velocity to the original ROBOTIS model's two wheel velocity actuators.
It rejects lateral motion commands.

Run **Actions → Verify and report** for a new report. The workflow attaches
the results and a browser-readable report for that exact run. Open the
screencast and the recorded motion evidence to inspect what happened.

Run Integrity describes whether the simulation ran and the evidence was
recorded. The legged `walk-hallway` evaluator is not applied, so this is
not a passing scenario grade. A run can record `left-world` when it
crosses the world boundary; without a declared scenario exit, that is not
`mission-done`. Neither a simulation outcome nor the video verifies hardware.
