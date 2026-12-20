<!-- SPDX-License-Identifier: Apache-2.0 -->

# TurtleBot3 Burger verification example

**Start here: [open the recorded MuJoCo demo](https://burger-mujoco-report.living-proof-0894.chatgpt.site/#run=01a29250-2f3d-7430-ba46-2ef4bcfe79f5).** This is a snapshot of one run, not the repository manual. For the manual, see the [source guide](docs/index.md) and [preview builds](https://github.com/Living-Proof-Labs/example-robotis-burger/actions/workflows/manual.yml).

A standalone [Living Proof verification-template](https://github.com/Living-Proof-Labs/verification-report-template) example for ROBOTIS TurtleBot3 Burger in MuJoCo. This is a simulation-only example, not a bundled Living Proof reference robot and not a qualification lane.

The robot package adds a thin differential-drive mapping from base twist to wheel velocity. It uses the unmodified [ROBOTIS model](https://github.com/ROBOTIS-GIT/robotis_mujoco_menagerie/tree/f5b599a7dc3a8c4fe228812251bff27ffc6c78a1/robotis_tb3) (release 0.2.0, Apache-2.0 per the model directory). The build fetches any missing mesh bytes from that pinned revision and verifies all model files against the committed manifest. The template workflow passes the independently checksummed robot wheel to the stock Verify action on the pinned Living Proof 17.8.3 image.

## Run the demo with one command

The published multi-arch (`linux/amd64` and `linux/arm64`) example image bundles the checksum-verified Burger wheel (`livingproof-robotis-burger==0.1.0`), its verifier configuration, and the pinned Living Proof `17.8.3-development` environment. Run the MuJoCo hallway demo offline with no install or build:

```sh
mkdir -p burger-results
docker run --rm --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -e TMPDIR=/tmp --tmpfs /tmp \
  -v "$PWD/burger-results:/results" \
  ghcr.io/living-proof-labs/example-robotis-burger:0.1.0 \
  livingproof verifier run \
    --config /opt/livingproof-burger/verify.json \
    --output /results
```

The command uses the version tag so Docker selects your host platform. It writes `burger-results/index.json` and `burger-results/runs/<id>/run.json` along with MCAP motion evidence and screencast media (you can add `--network none --read-only` to enforce offline, read-only execution). `LIVINGPROOF_IMAGE_VERSION` stays `17.8.3` so `run.json` records `provenance.image.version` as `17.8.3`, while `LIVINGPROOF_BURGER_IMAGE_VERSION` and `provenance.robot.version` record `0.1.0`. The wheel's Apache-2.0 license notice (`dist-info/licenses/LICENSE` and `/opt/livingproof-burger/LICENSE`) and the ROBOTIS model license and checksum manifest (`livingproof_robotis_burger/model/` and `/opt/livingproof-burger/ROBOTIS-model-*`) remain intact inside the image.

## MuJoCo hallway

`.github/livingproof/verify.json` starts at the center of the released `hallway-open@0.2.0` world and commands 0.18 m/s forward for up to 24 seconds. The run uses **Run Integrity** only: it records whether the trial executed and preserves MCAP motion evidence. The existing `walk-hallway` rubric assumes a legged robot and is intentionally not applied. At the world boundary, a run without a named scenario exit may record `left-world`; that does not mean a wall strike or a mission grade.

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
`17.8.3` runtime so pull requests exercise changed robot code rather than the
previously published image.

Contributor checks publish individual test cases to the GitHub check (or
run summary for read-only forks) and retain raw JUnit XML for 14 days.
Locally, `task test` writes `artifacts/burger-tests.xml`.

The template workflow is the full verification entry point. It uses Living
Proof 17.8.3, Verifier 20.14.2, and the MuJoCo simulator provider 9.3.14.
The local wheel checks do not replace the recorded simulator run.

## Contributing and licensing

Use the pinned [collaboration guidelines](AGENTS.md). This example's code and
documentation are [Apache-2.0](LICENSE). The unmodified ROBOTIS model assets
retain their [upstream license](src/livingproof_robotis_burger/model/LICENSE).
