<!-- SPDX-License-Identifier: Apache-2.0 -->

# TurtleBot3 Burger verification example

**Start here: [open the MuJoCo demo reports](https://docs.livingprooflabs.com/example-robotis-burger/index.html).** These are generated and published by the repository's own [Verify and report workflow](https://github.com/Living-Proof-Labs/example-robotis-burger/actions/workflows/verify-and-report.yml). For the manual, see the [source guide](docs/index.md) and [preview builds](https://github.com/Living-Proof-Labs/example-robotis-burger/actions/workflows/manual.yml).

A standalone [Living Proof verification-template](https://github.com/Living-Proof-Labs/verification-report-template) example for ROBOTIS TurtleBot3 Burger in MuJoCo. This is a simulation-only example, not a bundled Living Proof reference robot and not a qualification lane.

The robot package adds a thin differential-drive mapping from base twist to wheel velocity. It keeps the upstream [ROBOTIS model](https://github.com/ROBOTIS-GIT/robotis_mujoco_menagerie/tree/f5b599a7dc3a8c4fe228812251bff27ffc6c78a1/robotis_tb3) (release 0.2.0, Apache-2.0 per the model directory) unmodified on disk, and derives a runtime MJCF wrapper with frictionless rear-support contacts (see [Observed speed vs. commanded speed](#observed-speed-vs-commanded-speed)). The build fetches any missing mesh bytes from that pinned revision and verifies all model files against the committed manifest. The template workflow passes the independently checksummed robot wheel to the stock Verify action on the pinned Living Proof 17.9.33 image.

## Run the demo with one command

The published multi-arch (`linux/amd64` and `linux/arm64`) example image bundles the checksum-verified Burger wheel (`livingproof-robotis-burger==0.1.0`), its verifier configuration, and the pinned Living Proof `17.8.3-development` environment. Run the MuJoCo hallway demo offline with no install or build:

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

The command uses the version tag so Docker selects your host platform. It runs offline and read-only, writing `burger-results/index.json` and `burger-results/runs/<id>/run.json` along with MCAP motion evidence and screencast media. `LIVINGPROOF_IMAGE_VERSION` stays `17.8.3` so `run.json` records `provenance.image.version` as `17.8.3`, while `LIVINGPROOF_BURGER_IMAGE_VERSION` and `provenance.robot.version` record `0.1.0`. The wheel's Apache-2.0 license notice (`dist-info/licenses/LICENSE` and `/opt/livingproof-burger/LICENSE`) and the ROBOTIS model license and checksum manifest (`livingproof_robotis_burger/model/` and `/opt/livingproof-burger/ROBOTIS-model-*`) remain intact inside the image.

## MuJoCo hallway

`.github/livingproof/verify.json` starts at the center of the released `hallway-open@0.2.0` world and commands 0.18 m/s forward for up to 24 seconds. The run uses **Run Integrity** only: it records whether the trial executed and preserves MCAP motion evidence. The existing `walk-hallway` rubric assumes a legged robot and is intentionally not applied. At the world boundary, a run without a named scenario exit may record `left-world`; that does not mean a wall strike or a mission grade.

### Observed speed vs. commanded speed

The published `example-robotis-burger:0.1.0` image (reproduced locally in run `01a2ccdc-fb2d-7f3d-9690-6f1e423c3d41`) and the GitLab template runs built from commit `8e96194a1b5b2a0f2e153b2fde9d010ff7023e8d` (`01a2cad8-da38-7f21-aa97-5749fad4af35` and `01a2cae3-1463-7184-be53-1e39487d9f65`) travel about **0.126 m/s** (3.00 m in 23.84 s) when commanded at **0.18 m/s**. Run Integrity does not check speed, so those runs still pass.

The wheel radius (0.033 m) is not the cause. In the unmodified upstream ROBOTIS `robotis_tb3` 0.2.0 model (`f5b599a7dc3a8c4fe228812251bff27ffc6c78a1`), `base` has no explicit `<inertial>` element, so MuJoCo infers about 4.38 kg from the mesh geometry (4.44 kg total) with the center of mass behind the drive axle. Its `burger_base.stl` collision mesh reaches `z = -0.00012 m`, below both the wheels (`z = 0.000 m`) and the rear caster box (`z = 0.00049 m`), with default Coulomb friction (1.0). On flat ground the rear chassis carries about 16 N through stick-slip floor drag, slowing the wheels from 5.45 to about 5.15 rad/s and cutting effective ground travel per wheel radian from 0.033 m to 0.0245 m.

To fix this without altering any upstream file, `Burger.model()` writes a derived runtime MJCF wrapper to the temporary directory with `priority="1" condim="1"` on the `burger_base` mesh and rear caster box. Solid floor and wall collision stay enabled while tangential rear-support drag is removed to approximate a free-rolling rear ball caster (tangential friction on glancing `burger_base` wall contacts is also removed; head-on stops remain solid). With this wrapper, both a local `livingproof verifier run` (MuJoCo provider 9.3.14, run `01a2cce0-0b35-770e-957e-774fe1431bbb`) and continuous integration on MuJoCo provider 9.5.11 (run `01a2cce1-61c5-7aec-8614-fccca1d71b40`) track the commanded 0.18 m/s forward speed at about 0.179 m/s steady state (effective rolling radius 0.0330 m/rad), exiting the 3.0 m hallway in 16.82 s. The frozen `example-robotis-burger:0.1.0` image predates this wrapper and still runs at about 0.126 m/s until a newer image version is published.

Run **Actions → Verify and report** and open the report and Results artifacts. Reports do not deploy to Pages unless you explicitly opt in and configure Pages. Gazebo is a later follow-up.

## Run the adapter checks locally

Open this checkout in the development container, which pins the published
`example-robotis-burger:0.1.0` multi-arch index digest in
[the container configuration](.devcontainer/devcontainer.json). It runs
`task setup` when created. In an already prepared environment with Python
3.12, Task 3.54.0, and uv 0.13.15, run:

```sh
task setup
task check
task test
```

`task setup` checks the pinned ROBOTIS assets and syncs the committed lock.
`task verify` runs both checks and tests. To build the same wheel locally,
run `uv build --wheel` after setup.

Contributor checks and manual preview builds run inside the same published
`example-robotis-burger:0.1.0` multi-arch index digest pinned in
[the container configuration](.devcontainer/devcontainer.json). `Verify and report`
keeps installing the freshly built checkout wheel onto the pinned Living Proof
`17.9.33` runtime so pull requests exercise changed robot code rather than the
previously published image.

Contributor checks publish individual test cases to the GitHub check (or
run summary for read-only forks) and retain raw JUnit XML for 14 days.
Locally, `task test` writes `artifacts/burger-tests.xml`.

The template workflow is the full verification entry point. It uses Living
Proof 17.9.33, Verifier 20.22.2, and the MuJoCo simulator provider 9.5.11.
The local wheel checks do not replace the recorded simulator run.

## Contributing and licensing

Use the pinned [collaboration guidelines](AGENTS.md). This example's code and
documentation are [Apache-2.0](LICENSE). The unmodified ROBOTIS model assets
retain their [upstream license](src/livingproof_robotis_burger/model/LICENSE).
