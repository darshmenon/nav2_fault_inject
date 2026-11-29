#!/usr/bin/env python3
"""nav2_fault_inject - pause nodes of a running ROS 2 stack to test that it notices and recovers."""
import argparse
import json
import signal
import sys
import time

from . import __version__
from .check import DoctorWatcher, evaluate, format_verdicts, normalize
from .obstacles import KINDS, obstacles_yaml, parse_obstacles, random_obstacles, run_obstacles
from .faults import Injector, hang, list_procs, parse_scenario_full, random_scenario, run_scenario, scenario_yaml


def main(argv=None):
    ap = argparse.ArgumentParser(prog='nav2_fault_inject', description=__doc__)
    ap.add_argument('--version', action='version', version=f'nav2_fault_inject {__version__}')
    ap.add_argument('--domain', help='ROS_DOMAIN_ID to act in (default: this shell\'s)')
    ap.add_argument('--dry-run', action='store_true', help='show what would be paused, touch nothing')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='node processes that can be targeted')
    h = sub.add_parser('hang', help='pause one node for N seconds, then resume it')
    h.add_argument('node')
    h.add_argument('--for', dest='secs', type=float, required=True)
    r = sub.add_parser('run', help='run a timed scenario file')
    r.add_argument('scenario')
    r.add_argument('--timeline', help='write the timeline as JSON')
    r.add_argument('--check', action='store_true', help='run nav2_doctor alongside and assert each fault\'s `expect:`; exit 1 on any FAIL')
    r.add_argument('--doctor-cmd', help='command emitting nav2_doctor --json lines (default: python -m nav2_doctor.doctor)')
    r.add_argument('--ns', default='', help='namespace passed to the doctor')
    g = sub.add_parser('random', help='print a seeded random scenario file (injects nothing)')
    g.add_argument('nodes', nargs='+', help='nodes that may be paused')
    g.add_argument('--seed', type=int, required=True, help='same seed and options give the same scenario')
    g.add_argument('--count', type=int, default=3)
    g.add_argument('--over', type=float, default=120.0, help='all faults end within this many seconds (default 120)')
    g.add_argument('--min-for', type=float, default=2.0)
    g.add_argument('--max-for', type=float, default=8.0)
    g.add_argument('--gap', type=float, default=5.0, help='minimum healthy time before each fault')
    o = sub.add_parser('obstacle-random', help='print a seeded obstacle scenario for a Gazebo world (injects nothing)')
    o.add_argument('--seed', type=int, required=True)
    o.add_argument('--count', type=int, default=2)
    o.add_argument('--over', type=float, default=90.0)
    o.add_argument('--box', type=float, nargs=4, required=True, metavar=('XMIN', 'XMAX', 'YMIN', 'YMAX'),
                   help='world-frame area the obstacles may appear in')
    o.add_argument('--kinds', nargs='+', choices=KINDS, default=list(KINDS))
    o.add_argument('--min-for', type=float, default=5.0)
    o.add_argument('--max-for', type=float, default=15.0)
    o.add_argument('--gap', type=float, default=5.0)
    q = sub.add_parser('obstacle-run', help='create and remove obstacles in a Gazebo world on a timeline (needs the gz tool)')
    q.add_argument('scenario')
    q.add_argument('--world', required=True, help='Gazebo world name (the <world name=...> in the sdf)')
    q.add_argument('--timeline', help='write the timeline as JSON')
    q.add_argument('--check', action='store_true', help='run nav2_doctor alongside and assert each obstacle\'s `expect:`')
    q.add_argument('--doctor-cmd')
    q.add_argument('--ns', default='')
    a = ap.parse_args(argv)

    if a.cmd == 'obstacle-random':
        try:
            obs = random_obstacles(a.seed, a.count, a.over, tuple(a.box), tuple(a.kinds), a.min_for, a.max_for, a.gap)
        except ValueError as e:
            print(f'error: {e}', file=sys.stderr)
            return 2
        print(obstacles_yaml(obs, f'obstacle-random --seed {a.seed} --count {a.count} --over {a.over:g} --box '
                                  f'{" ".join(f"{v:g}" for v in a.box)} --kinds {" ".join(a.kinds)}'), end='')
        return 0

    if a.cmd == 'obstacle-run':
        try:
            obs = parse_obstacles(open(a.scenario).read())
            for ob in obs:
                normalize(ob['expect'])
            w, marks = None, []
            if a.check:
                w = DoctorWatcher(a.doctor_cmd, a.ns)
                w.start()
                if not w.wait_for_first(20):
                    w.stop()
                    print(f'error: doctor produced no report: {w.stderr.strip() or "no output"}', file=sys.stderr)
                    return 2
            try:
                tl = run_obstacles(obs, a.world, a.dry_run, marks=marks)
                if w:
                    time.sleep(max(normalize(ob['expect'])['clear_within'] for ob in obs) + 1)
            finally:
                if w:
                    w.stop()
            if a.timeline:
                json.dump(tl, open(a.timeline, 'w'), indent=2)
            if w:
                verdicts = [evaluate(ob, m.get('pause_ts'), m.get('resume_ts'), w.reports) for ob, m in zip(obs, marks)]
                print(format_verdicts(verdicts, obs))
                return 0 if all(v['passed'] for v in verdicts) else 1
        except (ValueError, RuntimeError, OSError) as e:
            print(f'error: {e}', file=sys.stderr)
            return 2
        return 0

    if a.cmd == 'random':
        try:
            faults = random_scenario(a.nodes, a.count, a.over, a.seed, a.min_for, a.max_for, a.gap)
        except ValueError as e:
            print(f'error: {e}', file=sys.stderr)
            return 2
        print(scenario_yaml(faults, f'random --seed {a.seed} --count {a.count} --over {a.over:g} --min-for {a.min_for:g} '
                                    f'--max-for {a.max_for:g} --gap {a.gap:g} {" ".join(a.nodes)}'), end='')
        return 0

    if a.cmd == 'list':
        procs = list_procs(a.domain)
        for p in procs:
            print(f'{p.pid:8d}  {p.node}' + (f'  (exe {p.exe})' if p.exe and p.exe != p.node else ''))
        print(f'{len(procs)} node process(es) in ROS_DOMAIN_ID={p.domain if procs else a.domain or "(unset)"}')
        return 0

    inj = Injector(dry_run=a.dry_run)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        if a.cmd == 'hang':
            hang(a.node, a.secs, a.domain, inj)
        else:
            faults = parse_scenario_full(open(a.scenario).read())
            for f in faults:
                normalize(f['expect'])                       # fail on bad expect before injecting
            tuples = [(f['at'], f['node'], f['for']) for f in faults]
            if not a.check:
                tl = run_scenario(tuples, a.domain, inj)
            else:
                import os
                if a.domain is not None:
                    os.environ['ROS_DOMAIN_ID'] = str(a.domain)
                w, marks = DoctorWatcher(a.doctor_cmd, a.ns), []
                w.start()
                try:
                    if not w.wait_for_first(20):
                        w.stop()
                        print(f'error: doctor produced no report ({" ".join(w.cmd[:3])}...): {w.stderr.strip() or "no output"}\n'
                              'install nav2_doctor (pip install nav2_doctor / colcon), set NAV2_DOCTOR_CMD, or pass --doctor-cmd', file=sys.stderr)
                        return 2
                    tl = run_scenario(tuples, a.domain, inj, marks=marks)
                    time.sleep(max([normalize(f['expect'])['clear_within'] for f in faults] + [0]) + 1)
                finally:
                    w.stop()
                verdicts = [evaluate(f, m.get('pause_ts'), m.get('resume_ts'), w.reports) for f, m in zip(faults, marks)]
                print(format_verdicts(verdicts, faults))
                rc = 0 if all(v['passed'] for v in verdicts) else 1
            if a.timeline:
                json.dump(tl, open(a.timeline, 'w'), indent=2)
            if a.check:
                return rc
    except LookupError as e:
        print(f'error: {e}', file=sys.stderr)
        return 2
    except ValueError as e:
        print(f'error: {e}', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('interrupted - resuming everything', file=sys.stderr)
        return 130
    finally:
        inj.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
