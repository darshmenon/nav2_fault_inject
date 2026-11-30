"""Obstacle injection for a Gazebo sim: a box that suddenly blocks a corridor, or a cylinder that walks a line.

Scenario file (`obstacle-run`):  obstacles: [{at, for, kind: block|move, x, y, [yaw, speed, size, width], name?, expect?}]
(`size` is the depth of a block or the diameter of a mover; `width` is a block's extent across, so one box can span a corridor.)
Nothing here needs ROS: the world is changed with the `gz` command line tool (create / remove / one velocity command).
`expect:` takes the same keys as `run --check`; for obstacles `detect_any` (one of these codes is enough) is also allowed.
"""
import json
import math
import random
import subprocess
import time

KINDS = ('block', 'move')


def parse_obstacles(text):
    """YAML -> sorted list of dicts {at, for, kind, x, y, yaw, speed, size, name, expect}."""
    import yaml
    data = yaml.safe_load(text)
    items = data.get('obstacles') if isinstance(data, dict) else data
    if items is not None and not isinstance(items, list):
        raise ValueError('scenario must be a list of obstacles, or a mapping with an `obstacles:` list')
    out = []
    for i, it in enumerate(items or []):
        try:
            o = {'at': float(it['at']), 'for': float(it['for']), 'kind': str(it['kind']),
                 'x': float(it['x']), 'y': float(it['y']), 'yaw': float(it.get('yaw', 0.0)),
                 'speed': float(it.get('speed', 0.4)), 'size': float(it.get('size', 0.8)),
                 'width': float(it.get('width', it.get('size', 0.8))),
                 'name': str(it.get('name', f'fault_obstacle_{i + 1}')), 'expect': it.get('expect')}
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f'obstacle #{i + 1} needs numeric at, for, x, y and a kind: {it!r}') from e
        bad = [k for k in ('at', 'for', 'x', 'y', 'yaw', 'speed', 'size', 'width') if not math.isfinite(o[k])]
        if bad:
            raise ValueError(f'obstacle #{i + 1}: {", ".join(bad)} must be finite numbers: {it!r}')
        if o['kind'] not in KINDS:
            raise ValueError(f'obstacle #{i + 1}: kind must be one of {KINDS}: {o["kind"]!r}')
        if o['at'] < 0 or o['for'] <= 0 or o['size'] <= 0 or o['width'] <= 0 or o['speed'] < 0:
            raise ValueError(f'obstacle #{i + 1}: need at >= 0, for > 0, size > 0, speed >= 0: {it!r}')
        if o['expect'] is not None and not isinstance(o['expect'], dict):
            raise ValueError(f'obstacle #{i + 1}: `expect` must be a mapping')
        out.append(o)
    if len({o['name'] for o in out}) != len(out):
        raise ValueError('obstacle names must be unique')
    return sorted(out, key=lambda o: (o['at'], o['name']))


def random_obstacles(seed, count, over, box, kinds=KINDS, min_for=5.0, max_for=15.0, gap=5.0, speed=(0.3, 0.6)):
    """Seeded obstacles as dicts, one at a time, all over within `over` s. box = (xmin, xmax, ymin, ymax) in the world.

    Only random.random() is used, so a seed gives the same scenario on every Python version.
    """
    xmin, xmax, ymin, ymax = box
    if count < 1 or not 0 < min_for <= max_for or gap < 0 or xmin >= xmax or ymin >= ymax or not kinds:
        raise ValueError('need count >= 1, 0 < min_for <= max_for, gap >= 0, a non-empty box and at least one kind')
    rng = random.Random(seed)
    picks = [(kinds[int(rng.random() * len(kinds))], round(min_for + rng.random() * (max_for - min_for), 1),
              round(xmin + rng.random() * (xmax - xmin), 2), round(ymin + rng.random() * (ymax - ymin), 2),
              round((rng.random() * 2 - 1) * math.pi, 2), round(speed[0] + rng.random() * (speed[1] - speed[0]), 2))
             for _ in range(count)]
    slack = over - gap * count - sum(p[1] for p in picks)
    if slack < 0:
        raise ValueError(f'{count} obstacles need {over - slack:.1f} s with this seed: raise over, or lower count, gap or max_for')
    out, busy = [], 0.0
    for i, (extra, (kind, dur, x, y, yaw, v)) in enumerate(zip(sorted(rng.random() * slack for _ in range(count)), picks)):
        at = math.floor((gap * (i + 1) + busy + extra) * 10 + 1e-6) / 10
        out.append({'at': at, 'for': dur, 'kind': kind, 'x': x, 'y': y, 'yaw': yaw, 'speed': v if kind == 'move' else 0.0,
                    'size': 0.8, 'width': 0.8, 'name': f'fault_obstacle_{i + 1}', 'expect': None})
        busy += dur
    return out


def obstacles_yaml(obstacles, header=''):
    """The scenario file for `obstacle-run`."""
    keys = ('at', 'for', 'kind', 'x', 'y', 'yaw', 'speed', 'size', 'width', 'name')
    lines = [f'# {header}'] if header else []
    lines.append('obstacles:')
    lines += ['  - {' + ', '.join(f'{k}: {json.dumps(o[k])}' for k in keys) + '}' for o in obstacles]
    return '\n'.join(lines) + '\n'


def model_sdf(o):
    """SDF of the obstacle. A `move` one has the velocity-control plugin and no gravity, so it keeps its commanded speed."""
    if o['kind'] == 'block':
        geom = f'<box><size>{o["size"]} {o["width"]} 0.6</size></box>'
        extra = ''
    else:
        geom = f'<cylinder><radius>{o["size"] / 2}</radius><length>0.6</length></cylinder>'
        extra = ('<plugin filename="gz-sim-velocity-control-system" name="gz::sim::systems::VelocityControl">'
                 '<link_name>link</link_name></plugin>')
    grav = 'true' if o['kind'] == 'block' else 'false'
    return (f'<sdf version="1.8"><model name="{o["name"]}"><static>{"true" if o["kind"] == "block" else "false"}</static>'
            f'<link name="link"><gravity>{grav}</gravity>'
            '<inertial><mass>50</mass><inertia><ixx>3</ixx><iyy>3</iyy><izz>1.6</izz></inertia></inertial>'
            f'<collision name="c"><geometry>{geom}</geometry></collision>'
            f'<visual name="v"><geometry>{geom}</geometry><material><ambient>0.9 0.4 0.1 1</ambient>'
            f'<diffuse>0.9 0.4 0.1 1</diffuse></material></visual></link>{extra}</model></sdf>')


def gz_commands(o, world):
    """The three gz command lines (create, velocity, remove) for one obstacle. Velocity is None for `block`."""
    sdf = model_sdf(o).replace('"', '\\"')
    create = ['gz', 'service', '-s', f'/world/{world}/create', '--reqtype', 'gz.msgs.EntityFactory',
              '--reptype', 'gz.msgs.Boolean', '--timeout', '5000', '--req',
              f'sdf: "{sdf}", name: "{o["name"]}", pose: {{position: {{x: {o["x"]}, y: {o["y"]}, z: 0.31}}, '
              f'orientation: {{z: {math.sin(o["yaw"] / 2):.6f}, w: {math.cos(o["yaw"] / 2):.6f}}}}}']
    velocity = None if o['kind'] == 'block' else [
        'gz', 'topic', '-t', f'/model/{o["name"]}/cmd_vel', '-m', 'gz.msgs.Twist', '-p', f'linear: {{x: {o["speed"]}}}']
    remove = ['gz', 'service', '-s', f'/world/{world}/remove', '--reqtype', 'gz.msgs.Entity',
              '--reptype', 'gz.msgs.Boolean', '--timeout', '5000', '--req', f'name: "{o["name"]}" type: MODEL']
    return create, velocity, remove


def run_obstacles(obstacles, world, dry_run=False, run=subprocess.run, now=time.monotonic, sleep=time.sleep, marks=None):
    """Create each obstacle at `at`, give a moving one its speed, remove it after `for`. Always removes what it created.

    marks[k] gets {'pause_ts', 'resume_ts'} (epoch seconds of the create and the remove) so `check.evaluate` can score it.
    Returns the timeline [{t, event, name}].
    """
    events = []
    for k, o in enumerate(obstacles):
        events += [(o['at'], 1, k), (o['at'] + o['for'], 0, k)]
    events.sort(key=lambda e: (e[0], e[1]))
    if marks is not None:
        marks.extend({} for _ in obstacles)
    timeline, live = [], set()

    def call(cmd):
        if dry_run:
            return
        r = run(cmd, capture_output=True, text=True, timeout=15)
        if r.returncode != 0 or 'data: false' in (r.stdout or ''):
            raise RuntimeError(f'`{" ".join(cmd[:4])}` failed: {(r.stderr or r.stdout or "").strip()[:200]}')

    t0 = now()
    try:
        for t, is_create, k in events:
            delay = t - (now() - t0)
            if delay > 0:
                sleep(delay)
            o = obstacles[k]
            create, velocity, remove = gz_commands(o, world)
            if is_create:
                call(create)
                live.add(k)
                if velocity:
                    call(velocity)
            else:
                call(remove)
                live.discard(k)
            timeline.append({'t': round(now() - t0, 2), 'event': 'create' if is_create else 'remove', 'name': o['name']})
            if marks is not None:
                marks[k]['pause_ts' if is_create else 'resume_ts'] = time.time()
    finally:
        for k in sorted(live):
            try:
                call(gz_commands(obstacles[k], world)[2])
            except Exception:  # noqa: BLE001 - best effort; the sim may already be gone
                pass
    return timeline
