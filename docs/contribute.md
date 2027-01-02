<!-- SPDX-License-Identifier: Apache-2.0 -->

# Contribute and build the manual

Read the [pinned collaboration guidelines](../AGENTS.md) and use the
development container documented in the [project overview](../README.md),
which shares the pinned `example-robotis-burger:0.1.0` multi-arch index
digest with contributor checks and manual preview builds.

```sh
task setup
task verify
```

A pull request builds this manual as a downloadable preview. It never
deploys to Pages or replaces a released manual. To build it locally, use
Python 3.12, uv 0.13.15, and Task 3.54.0. Stage the published Publisher
v2.8.0 stylesheet, then verify the generated pages:

```sh
task manual:setup
mkdir -p artifacts/manual
curl --fail --silent --show-error --location \
  https://raw.githubusercontent.com/Living-Proof-Labs/living-proof-labs.github.io/50c38a6ed991a96ba1c218b19500ea55f9b50e31/brand/docs/brand.css \
  -o artifacts/manual/brand.css
printf '%s  %s\n' 'd62706445615a9de9dfa743872010b6d1d55e7d05b64764dd7f02a068dff4c54' artifacts/manual/brand.css | sha256sum -c -
task manual:build
task manual:verify
python3 -m http.server 8000 --directory artifacts/manual/html
```

Open `http://localhost:8000/`. The rendered version page and `build.json`
record the source revision. Use [repository issues](https://github.com/Living-Proof-Labs/example-robotis-burger/issues)
for ordinary bugs and questions.

## Required verification

The Contributor checks workflow reports `Repository verification gate` on pull
requests, on merge-queue commits, and on pushes to `main`. The gate is required
to merge into `main`. It passes only when both `Setup, check, and test` and
`Verify single docker run demo` succeed; a failed, cancelled, missing, or
skipped job fails the gate.
