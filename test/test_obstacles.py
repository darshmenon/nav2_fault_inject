import os, sys, types
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from nav2_fault_inject import cli, obstacles as ob
from nav2_fault_inject.check import evaluate, normalize

BOX = (-2.0, 2.0, -1.0, 1.0)


def test_same_seed_same_scenario_and_it_fits():
    a = ob.random_obstacles(7, 3, 90, BOX)
    assert a == ob.random_obstacles(7, 3, 90, BOX) and a != ob.random_obstacles(8, 3, 90, BOX)
    assert all(o['at'] >= 5 for o in a) and max(o['at'] + o['for'] for o in a) <= 90
    assert all(a[i]['at'] + a[i]['for'] <= a[i + 1]['at'] for i in range(2))
    assert all(BOX[0] <= o['x'] <= BOX[1] and BOX[2] <= o['y'] <= BOX[3] for o in a)


def test_scenario_round_trip():
    a = ob.random_obstacles(3, 2, 90, BOX)
    b = ob.parse_obstacles(ob.obstacles_yaml(a))
    assert [(o['at'], o['for'], o['kind'], o['x'], o['y'], o['name']) for o in b] == \
           [(o['at'], o['for'], o['kind'], o['x'], o['y'], o['name']) for o in a]


@pytest.mark.parametrize('bad', ['[{at: 1, for: 2, kind: wall, x: 0, y: 0}]', '[{at: -1, for: 2, kind: block, x: 0, y: 0}]',
                                 '[{at: 1, for: 2, kind: block, x: 0}]', '[{at: 1, for: 2, kind: block, x: 0, y: 0, name: a}, {at: 5, for: 2, kind: block, x: 1, y: 0, name: a}]'])
def test_bad_scenarios_are_refused(bad):
    with pytest.raises(ValueError):
        ob.parse_obstacles(bad)


def test_too_many_for_the_time_is_refused():
    with pytest.raises(ValueError):
        ob.random_obstacles(1, 10, 30, BOX)


def test_commands_and_sdf():
    o = ob.parse_obstacles('[{at: 1, for: 2, kind: move, x: 1, y: 2, yaw: 3.14, speed: 0.5}]')[0]
    create, vel, rm = ob.gz_commands(o, 'w')
    assert create[3] == '/world/w/create' and 'VelocityControl' in ob.model_sdf(o)
    assert vel[3] == '/model/fault_obstacle_1/cmd_vel' and 'x: 0.5' in vel[-1] and rm[3] == '/world/w/remove'
    b = dict(o, kind='block')
    assert ob.gz_commands(b, 'w')[1] is None and 'VelocityControl' not in ob.model_sdf(b)


def test_run_orders_calls_marks_and_cleans_up():
    obs = ob.parse_obstacles('[{at: 1, for: 2, kind: move, x: 0, y: 0}, {at: 2, for: 5, kind: block, x: 1, y: 0}]')
    calls, clock = [], [0.0]
    def run(cmd, **kw):
        calls.append(cmd[3]); return types.SimpleNamespace(returncode=0, stdout='data: true', stderr='')
    marks = []
    tl = ob.run_obstacles(obs, 'w', run=run, now=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s), marks=marks)
    assert [e['event'] for e in tl] == ['create', 'create', 'remove', 'remove'] and calls[0].endswith('create')
    assert all('pause_ts' in m and 'resume_ts' in m for m in marks)


def test_failed_create_aborts_and_removes_what_exists():
    obs = ob.parse_obstacles('[{at: 0, for: 1, kind: block, x: 0, y: 0}, {at: 0.5, for: 1, kind: block, x: 1, y: 0}]')
    calls = []
    def run(cmd, **kw):
        calls.append(cmd[3]); bad = len(calls) == 2
        return types.SimpleNamespace(returncode=1 if bad else 0, stdout='', stderr='nope' if bad else '')
    with pytest.raises(RuntimeError):
        ob.run_obstacles(obs, 'w', run=run, now=lambda: 0.0, sleep=lambda s: None)
    assert calls[-1].endswith('remove')


def test_dry_run_runs_nothing():
    ob.run_obstacles(ob.parse_obstacles('[{at: 0, for: 1, kind: block, x: 0, y: 0}]'), 'w', dry_run=True,
                     run=lambda *a, **k: pytest.fail('ran'), now=lambda: 0.0, sleep=lambda s: None)


def test_detect_any_needs_one_code():
    rep = lambda t, codes: {'time': t, 'ok': not codes, 'codes': codes}
    f = {'name': 'o', 'expect': {'detect_any': ['A', 'B'], 'within': 5, 'clear_within': 5}}
    assert evaluate(f, 10, 20, [rep(12, ['B']), rep(21, [])])['passed']
    assert not evaluate(f, 10, 20, [rep(12, ['C']), rep(21, [])])['passed']
    assert normalize({'detect_any': 'A'})['detect_any'] == ['A']


def test_cli_random_prints_a_scenario(capsys):
    assert cli.main(['obstacle-random', '--seed', '1', '--box', '-2', '2', '-1', '1']) == 0
    assert ob.parse_obstacles(capsys.readouterr().out)
    assert cli.main(['obstacle-random', '--seed', '1', '--count', '30', '--box', '-2', '2', '-1', '1']) == 2


def test_a_block_can_span_a_corridor():
    o = ob.parse_obstacles('[{at: 1, for: 2, kind: block, x: 0, y: 0, size: 0.4, width: 9.6}]')[0]
    assert '<size>0.4 9.6 0.6</size>' in ob.model_sdf(o)


def test_obstacles_reject_non_finite_numbers_and_non_lists():
    parse_obstacles = ob.parse_obstacles
    import pytest
    for text in ('- {at: .nan, kind: block, x: 0, y: 0, for: 1}\n', '- {at: 0, kind: block, x: .inf, y: 0, for: 1}\n',
                 '- {at: 0, kind: block, x: 0, y: 0, for: .inf}\n', 'obstacles: 5\n'):
        with pytest.raises(ValueError):
            parse_obstacles(text)
