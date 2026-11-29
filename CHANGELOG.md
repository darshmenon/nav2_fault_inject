# Changelog

## Unreleased
- `obstacle-random` and `obstacle-run`: seeded obstacle injection into a Gazebo world with the `gz` tool (a box that suddenly blocks a corridor, or a cylinder that walks a line), scored by nav2_doctor through the same `expect:` rules; new `detect_any` key (one of several codes is enough). Unit-tested with a fake `gz`; not yet run against a live sim.

## 0.3.0
- `random NODE... --seed N`: prints a repeatable random scenario file (one fault at a time, minimum healthy gap). Unit-tested; not yet run against a live stack.

## 0.2.3
- First release on PyPI. No code changes.

## 0.2.2
- Builds and passes its tests on ROS 2 Lyrical in CI (not yet run against a live robot or sim on Lyrical).

## 0.2.1
- Lint: no more `a; b` statements (flake8 clean), flake8 config in `setup.cfg`, `QUALITY_DECLARATION.md` (REP-2004 level 5).

## 0.2.0
- `expect:` blocks per fault (`detect`, `within`, `clear`, `clear_within`, `forbid`) and `run --check`: runs nav2_doctor `--json` alongside, prints PASS/FAIL per fault, exits 1 on any FAIL.
- `--doctor-cmd`, `--ns`; timeline entries carry an epoch `ts`.

## 0.1.2
- Log lines and `--timeline` entries carry wall-clock time (`13:56:07 [  0.01s] PAUSE ...`) so they line up with other tools' logs.

## 0.1.1
- Nodes launched with their default name (no `__node:=`) are now found by executable name, e.g. `controller_server`, `robot_state_publisher`, `parameter_bridge`. Only processes started with `--ros-args` are considered.
- `list` shows the executable name when it differs from the node name.

## 0.1.0
- `list`, `hang` and `run` (timed scenario files) by pausing node processes in your ROS domain.
- Always resumes on exit, error, Ctrl+C or SIGTERM; `--dry-run`; JSON timeline.
