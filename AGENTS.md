<!-- SPDX-License-Identifier: Apache-2.0 -->

# TurtleBot3 Burger example

## Shared working guidelines

Read and apply the Living Proof Labs baseline at this exact revision:
https://github.com/Living-Proof-Labs/collaboration-guidelines/blob/v10.0.46/AGENTS.md

Use authorized tools to fetch and read that file before relying on it.
Read relevant linked procedures from the same revision.
If it cannot be read, report the exact pin and failure; do not use main or latest.
A local copy is usable only if verified against the pinned revision.
Continue independent work under available instructions, and pause decisions
that need the missing content until it or the necessary access is available.

## Local additions

- Run `task setup`, `task check`, and `task test` in the pinned development
  container or an equivalently prepared Python environment. Use the
  [README](README.md) to run the template's Verify and report workflow and
  inspect its exact report artifact.
- Keep the adapter and its model in this customer-style example. Do not
  bundle them in the shared Living Proof image.
- This is simulation only. MuJoCo is the first example; Gazebo is separate.
  Report observed motion and Run Integrity without claiming a legged scenario
  grade, mission completion, or hardware validation.
- Keep the upstream ROBOTIS model, license, and checksum manifest intact.

## Local overrides

- None. Unmet baseline items are follow-up work, not exceptions granted here.
