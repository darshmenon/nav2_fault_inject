# nav2_fault_inject

[![CI](https://github.com/darshmenon/nav2_fault_inject/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/darshmenon/nav2_fault_inject/actions/workflows/ci.yml)
[![ROS 2](https://img.shields.io/badge/ROS%202-Humble%20%7C%20Jazzy%20%7C%20Lyrical-blue)](https://docs.ros.org/)
[![License](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)

**Use it when** you want to know what your robot does if one of its programs hangs: does anything notice, and does it recover? For sims and safely stopped test setups only.

**What it does:** pauses a chosen ROS 2 node (one running program) for a few seconds, then resumes it. Pausing freezes the whole process the node runs in. No code changes, rebuild or root access needed. Linux only.

**What you get back:** a time-stamped record of what was paused and resumed:

```
13:58:10 [  0.02s] PAUSE   parameter_bridge (pid 511740)
13:58:18 [  8.02s] RESUME  parameter_bridge (pid 511740)
```

**First command,** with your ROS 2 stack running and the same `ROS_DOMAIN_ID` in this shell (after [Install](#install)). It only lists the nodes you could pause:

```bash
nav2_fault_inject list
```

![nav2_fault_inject freezing the sim bridge for 8 seconds while nav2_doctor reports the stale TF, odom, scan and costmap, then recovers](docs/demo.gif)

*Real run on a Gazebo maze sim: the bridge is frozen for 8 s, `nav2_doctor` names the cause about 3 s later, and both recover when it resumes. Raw logs: `docs/demo_raw.txt`, `docs/demo_events.txt`; renderer: `docs/make_demo_gif.py`.*

Built alongside [rosnav](https://github.com/darshmenon/rosnav), a ROS 2 Nav2 stack with SLAM, frontier exploration and multi-robot fleets, and tested on its live Gazebo maze sim.

## Install

```bash
pip install nav2_fault_inject      # Linux; latest main instead: pip install git+https://github.com/darshmenon/nav2_fault_inject
```

On systems that block system-wide `pip install` (for example Ubuntu 24.04), install into a virtual environment. A pip install puts the `nav2_fault_inject` command on your PATH; run it directly. The `ros2 run` form below needs the colcon build.

## Quick start

```bash
ros2 run nav2_fault_inject nav2_fault_inject list                          # nodes you can target
ros2 run nav2_fault_inject nav2_fault_inject hang parameter_bridge --for 10   # sim bridge: sensor and TF dropout for 10 s
ros2 run nav2_fault_inject nav2_fault_inject hang controller_server --for 5    # a hung controller
ros2 run nav2_fault_inject nav2_fault_inject run scenario.yaml --timeline out.json
ros2 run nav2_fault_inject nav2_fault_inject --dry-run hang bt_navigator --for 3   # show it, touch nothing
```

```yaml
# scenario.yaml - each node is frozen at `at` seconds for `for` seconds
faults:
  - {at: 20, node: parameter_bridge,  for: 8}
  - {at: 45, node: controller_server, for: 5}
```

Obstacle commands are not in the PyPI release (0.3.0); to use them, install from GitHub:

```bash
pip install --force-reinstall git+https://github.com/darshmenon/nav2_fault_inject
```

Obstacles (Gazebo only, needs the `gz` tool; unit-tested, not yet run live): `obstacle-random --seed 3 --box -2 2 -1 1` prints a repeatable scenario of boxes that block the way and cylinders that walk a line; `obstacle-run FILE --world NAME [--check]` creates and removes them on a timeline and, with `--check`, scores nav2_doctor's reaction.

Or generate a random scenario that you can repeat: the same seed and options give the same file. It injects nothing by itself.

```bash
nav2_fault_inject random controller_server planner_server --seed 7 --count 4 --over 90 > scenario.yaml
```

Faults come one at a time, with a healthy gap before each (`--gap`, default 5 s). Read the file, then pass it to `run`.

Add `expect:` and `run --check` to turn a scenario into a pass/fail test (needs [nav2_doctor](https://github.com/darshmenon/nav2_doctor)):

```yaml
faults:
  - at: 20
    node: parameter_bridge
    for: 8
    expect: {detect: [SCAN_STALE], within: 8, clear_within: 20, forbid: [GOAL_FLAPPING]}
```

```
PASS  parameter_bridge @20s for 8s
       ok   detect SCAN_STALE: seen 2.1s after the pause
       ok   clear: healthy 3.0s after the resume
```

Output (each line carries wall-clock time, so it lines up with other tools' logs):

```
13:58:10 [  0.02s] PAUSE   parameter_bridge (pid 511740)
13:58:18 [  8.02s] RESUME  parameter_bridge (pid 511740)
```

## How it works

Pausing the process that hosts a node (`SIGSTOP`, then `SIGCONT`) freezes everything it publishes. Freezing the sim bridge is a sensor and TF dropout; freezing `controller_server` is a hang.

- **Safe by construction.** Only processes in your own `ROS_DOMAIN_ID` that were started with `--ros-args` are touched, and the node name or executable name must match exactly. Every paused process is resumed on exit, on error, on Ctrl+C and on `SIGTERM`.
- **Fails before it breaks anything.** A scenario that names a missing node aborts before pausing anything.
- **Reproducible.** Scenarios are timed files, and `--timeline` writes what was paused and resumed, and when.
- **Tested for real.** The test suite freezes and thaws an actual throw-away process, checks that Ctrl+C never leaves it frozen, and needs no ROS.

## Why

Most robot stacks are only ever tested on the happy path. This makes "what if the lidar bridge dies for 8 seconds?" a one-line experiment. Pair it with [nav2_doctor](https://github.com/darshmenon/nav2_doctor) to see whether anything notices, and with [nav_explore_eval](https://github.com/darshmenon/nav_explore_eval) to measure what the fault cost an exploration run.

## Limits

- A node composed inside another process pauses together with that whole process.
- Pausing models a hang or a silent sensor, not corrupted data, a slow topic or a dropped network link.
- Linux only (`/proc` and POSIX signals).

## Roadmap

- topic faults through a relay: drop, delay, rate limit; `cmd_vel` blackhole; clock jump
- kill-and-respawn checks; CPU load

Build: `colcon build --packages-select nav2_fault_inject`. Tests: `python3 -m pytest test` (no ROS needed).
