# Verification report template

Build robots? Run a simulation test for your robot, then see what happened in a report from your own GitHub repo.

## Get your first report

1. Click **Use this template** to create a repo.
2. Go to **Actions → Verify and report → Run workflow**.
3. Download the `livingproof-report-<run>-<attempt>` artifact, unzip it, and serve the folder with a local web server. The original results are in the `livingproof-results-<run-id>-r1` artifact.

To publish online, set **Settings → Pages → Source** to **GitHub Actions**, then push to your default branch. To publish from a manual run, select **Publish the report to GitHub Pages**. The deployment job links to the report. History uses the latest 20 retained saves from your default branch, including runs saved without publishing. PR results are downloadable from their Actions run and do not enter History. PRs do not deploy to Pages.

## The short version

The [workflow](.github/workflows/verify-and-report.yml) has four steps: check out the repo, verify, save the results, and report. It is the same file in every repo. Everything specific to your robot is in one config, [`.github/livingproof/verify.json`](.github/livingproof/verify.json):

```json
{
  "format": "livingproof-verifier-config/2.0.0",
  "trial": {
    "robot": "unitree-g1@5.0.18",
    "sim": "mujoco@9.3.14",
    "configuration": "playground",
    "scenario": "walk-hallway@0.2.0",
    "world": { "id": "hallway-open", "version": "0.2.0" }
  },
  "evaluators": [
    { "package": "livingproof-evaluator-run", "version": "3.1.27" },
    { "package": "livingproof-evaluator-scenario", "version": "2.5.3" }
  ]
}
```

The config only names things by `id@version`: the robot, the simulator, the scenario, the world and the evaluators. The packages come from the pinned Living Proof image (`RUNTIME` in the workflow), so there are no copies of profiles, worlds or descriptors in your repo. The robot, simulator and evaluator versions must be the exact package versions installed in the image, and the scenario revision and world version must be ones the image's installed catalogs ship. If any of them is not, the verifier stops before it runs anything and writes no run. When you move `RUNTIME` to a new image, update the versions in the config to match it.

There is no `trial.name`, so the verifier names the trial from its scenario, configuration profile, robot id and simulator id, with no versions: `walk-hallway-playground-unitree-g1-mujoco`. That name is the report history key, so it stays the same when you move to new package versions. Set `trial.name` only if you want a different name; changing it starts a new history.

The example runs the [walk-hallway](https://github.com/Living-Proof-Labs/robot-capability-specs/tree/v5.0.0/specs/scenarios/walk-hallway) scenario, revision 0.2.0, with a Unitree G1 in MuJoCo in the open hallway world. The scenario sets the command and the time limit, and the report shows each step's verdict with a video of the trial.

To try a mock robot and simulator instead, replace the config with:

```json
{
  "format": "livingproof-verifier-config/2.0.0",
  "trial": { "name": "mock", "robot": "mock@4.0.17", "sim": "mock@5.1.19" },
  "evaluators": [
    { "package": "livingproof-evaluator", "version": "4.4.8", "id": "mock-evaluator-pass" }
  ]
}
```

## Bring your own robot

1. Implement the [robot interface](https://github.com/Living-Proof-Labs/livingproof-robot/blob/v1.4.2/README.md). See [how G1 implements it](https://github.com/Living-Proof-Labs/livingproof-unitree-g1/blob/v2.10.0/src/lpl_g1/robot.py).
2. Choose a [simulator provider](https://github.com/Living-Proof-Labs/livingproof-sim/blob/v1.5.0/README.md) and include both packages in your pinned runtime image.
3. Name them in `.github/livingproof/verify.json` as `id@version`.

## Releases

The [release workflow](.github/workflows/release.yml) uses Living Proof’s Release Action and Conventional Commits to publish GitHub releases from protected `main`. Protect `main` in your new repo to enable releases. Set the `RELEASES_ENABLED` repository variable to `false` to skip publishing. No custom secret is needed.

Dependency pins are updated manually after release qualification. Renovate is disabled in this template.
