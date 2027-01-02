<!-- SPDX-License-Identifier: Apache-2.0 -->

# MuJoCo hallway demo

[Open the published Burger demo reports](https://docs.livingprooflabs.com/example-robotis-burger/index.html).
The repository's Verify and report workflow generates this simulation report
and can publish it to GitHub Pages; it is not the released repository manual.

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

The frozen `example-robotis-burger:0.1.0` image (reproduced in run
`01a2ccdc-fb2d-7f3d-9690-6f1e423c3d41`) and the GitLab template runs from
commit `8e96194a1b5b2a0f2e153b2fde9d010ff7023e8d`
(`01a2cad8-da38-7f21-aa97-5749fad4af35` and
`01a2cae3-1463-7184-be53-1e39487d9f65`) drive at about 0.126 m/s (3.00 m in
23.84 s) rather than 0.18 m/s. In the unmodified upstream `robotis_tb3` 0.2.0
model (`f5b599a7dc3a8c4fe228812251bff27ffc6c78a1`), `burger_base.stl` reaches
`z = -0.00012 m` (below the wheels at `z = 0.000 m` and the rear caster box at
`z = 0.00049 m`), `base` lacks an explicit `<inertial>` element (MuJoCo infers
about 4.38 kg from the mesh geometry, rear of the drive axle), and default
Coulomb friction (1.0) applies to the rear chassis. That rear-chassis drag
(~16 N average) slows the wheels and cuts effective forward travel per wheel
radian from 0.033 m to 0.0245 m.

The provider now keeps all six upstream model files unmodified on disk and
derives a runtime MJCF wrapper in the temporary directory setting
`priority="1" condim="1"` on the `burger_base` mesh and rear caster box. Solid
floor and wall collisions remain enabled without tangential rear-support drag
(tangential friction on glancing `burger_base` wall contacts is also removed;
head-on stops remain solid), so both a local `livingproof verifier run`
(MuJoCo provider 9.3.14, run `01a2cce0-0b35-770e-957e-774fe1431bbb`) and
continuous integration on MuJoCo provider 9.5.11 (run
`01a2cce1-61c5-7aec-8614-fccca1d71b40`) track the commanded 0.18 m/s speed at
about 0.179 m/s steady state (effective rolling radius 0.0330 m/rad), exiting
the 3.0 m hallway in 16.82 s. The previously published
`example-robotis-burger:0.1.0` image predates this wrapper and still exhibits
~0.126 m/s until a newer image release is published.

Run **Actions → Verify and report** for a new report. The workflow attaches
the results and a browser-readable report for that exact run. Select **Publish the report to GitHub Pages** when running it on the default branch to publish the reports. Open the
screencast and the recorded motion evidence to inspect what happened.

Run Integrity describes whether the simulation ran and the evidence was
recorded. It does not check speed. The legged `walk-hallway` evaluator is not
applied, so this is not a passing scenario grade. A run can record `left-world`
when it crosses the world boundary; without a declared scenario exit, that is
not `mission-done`. Neither a simulation outcome nor the video verifies
hardware.
