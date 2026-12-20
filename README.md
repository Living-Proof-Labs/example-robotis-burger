# TurtleBot3 Burger verification example

A standalone [Living Proof verification-template](https://github.com/Living-Proof-Labs/verification-report-template) example for ROBOTIS TurtleBot3 Burger in MuJoCo. This is a simulation-only example, not a bundled Living Proof reference robot and not a qualification lane.

The robot package adds a thin differential-drive mapping from base twist to wheel velocity. It uses the unmodified [ROBOTIS model](https://github.com/ROBOTIS-GIT/robotis_mujoco_menagerie/tree/f5b599a7dc3a8c4fe228812251bff27ffc6c78a1/robotis_tb3) (release 0.2.0, Apache-2.0 per the model directory). The build fetches any missing mesh bytes from that pinned revision and verifies all model files against the committed manifest. The workflow passes the independently checksummed robot wheel to the stock Verify action on the pinned Living Proof 17.8.3 image.

## MuJoCo hallway

`.github/livingproof/verify.json` starts at the center of the released `hallway-open@0.2.0` world and commands 0.18 m/s forward for up to 24 seconds. The run uses **Run Integrity** only: it records whether the trial executed and preserves MCAP motion evidence. The existing `walk-hallway` rubric assumes a legged robot and is intentionally not applied. At the world boundary, a run without a named scenario exit may record `left-world`; that does not mean a wall strike or a mission grade.

Run **Actions → Verify and report** and open the report and Results artifacts. Reports do not deploy to Pages unless you explicitly opt in and configure Pages. Gazebo is a later follow-up.
