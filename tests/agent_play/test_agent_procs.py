import contextlib
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from agent_play import procs
from e2e import server as server_mod

TOOLS = Path(__file__).resolve().parents[2] / "tools"
NESTED = {"DISPLAY": ":7", "WAYLAND_DISPLAY": "packpack-e2e-0", "XDG_RUNTIME_DIR": "/run/user/1000/ppe2e-abc"}
REAL = {"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-1", "XDG_RUNTIME_DIR": "/run/user/1000"}


def test_a_second_run_is_refused_with_the_pid_of_the_holder(tmp_path):
    first = procs.RunLock(tmp_path).acquire()
    try:
        with pytest.raises(procs.LockHeld) as raised:
            procs.RunLock(tmp_path).acquire()
        assert raised.value.holder == os.getpid()
    finally:
        first.release()
    procs.RunLock(tmp_path).acquire().release()


def test_a_launched_server_verifies_the_launchers_lock_by_its_token(tmp_path):
    lock = procs.RunLock(tmp_path).acquire(token="abc123")
    try:
        procs.RunLock(tmp_path).verify_held_elsewhere("abc123")
        with pytest.raises(procs.ProcsError):
            procs.RunLock(tmp_path).verify_held_elsewhere("wrong")
        with pytest.raises(procs.ProcsError):
            procs.RunLock(tmp_path).verify_held_elsewhere("")
    finally:
        lock.release()
    with pytest.raises(procs.ProcsError):
        procs.RunLock(tmp_path).verify_held_elsewhere("abc123")


def test_without_a_token_the_server_takes_the_lock_itself(tmp_path):
    lock = procs.hold_or_verify(tmp_path, environ={})
    try:
        with pytest.raises(procs.LockHeld):
            procs.RunLock(tmp_path).acquire()
    finally:
        lock.release()


def start_sleeper() -> subprocess.Popen:
    return subprocess.Popen(["sleep", "300"], start_new_session=True)


def test_the_reaper_kills_a_recorded_process_and_nothing_else(tmp_path):
    recorded, bystander = start_sleeper(), start_sleeper()
    registry = procs.PidRegistry(tmp_path / procs.PIDS_NAME)
    try:
        registry.add(recorded.pid, "sleep", group=True)
        killed = procs.reap(tmp_path)
        recorded.wait(timeout=10)
        assert killed == [recorded.pid]
        assert bystander.poll() is None
        assert not (tmp_path / procs.PIDS_NAME).exists()
    finally:
        for process in (recorded, bystander):
            process.kill()
            process.wait()


def test_a_reused_pid_with_another_start_time_is_left_alone(tmp_path):
    stranger = start_sleeper()
    try:
        registry = procs.PidRegistry(tmp_path / procs.PIDS_NAME)
        registry.add(stranger.pid, "sleep", group=True)
        registry.entries[0]["started"] = "0"
        registry._write()
        assert procs.reap(tmp_path) == []
        assert stranger.poll() is None
    finally:
        stranger.kill()
        stranger.wait()


def test_the_reaper_never_looks_a_process_up_by_name():
    source = Path(procs.__file__).read_text()
    assert "pkill" not in source.replace('"pkill"', "") and "killall" not in source.replace('"killall"', "")
    assert "pgrep" not in source


def test_the_nested_display_environment_passes_the_assertion():
    procs.assert_child_display(dict(NESTED), real=REAL)


@pytest.mark.parametrize("env", [
    None, {}, {**NESTED, "DISPLAY": ":0"}, {**NESTED, "DISPLAY": ""}, {**NESTED, "DISPLAY": ":5"},
    {**NESTED, "WAYLAND_DISPLAY": "wayland-1"}, {**NESTED, "XDG_RUNTIME_DIR": "/run/user/1000"},
])
def test_any_other_display_is_refused(env):
    real = {**REAL, "DISPLAY": ":5"}
    with pytest.raises(procs.DisplayLeak):
        procs.assert_child_display(env, real=real)


def test_xdotool_and_ffmpeg_are_checked_before_they_run_and_other_tools_are_not():
    remove = procs.install_guards()
    try:
        for tool in ("xdotool", "ffmpeg"):
            with pytest.raises(procs.DisplayLeak):
                subprocess.run([tool, "--version"], env={"DISPLAY": ":0"}, check=False)
            with pytest.raises(procs.DisplayLeak):
                subprocess.run([tool, "--version"], check=False)
        with pytest.raises(procs.DisplayLeak):
            subprocess.run(["ydotool", "key", "1"], check=False)
        assert subprocess.run(["true"], check=False).returncode == 0
    finally:
        remove()
    assert subprocess.run(["true"], check=False).returncode == 0


def test_restarts_are_capped_at_two():
    budget = procs.RestartBudget()
    budget.spend("client crash")
    budget.spend("client crash")
    with pytest.raises(procs.UnstableHost):
        budget.spend("server crash")


def test_the_actor_runs_everything_on_one_thread_and_hands_errors_back():
    actor = procs.Actor()
    try:
        names = {actor.call(lambda: __import__("threading").current_thread().name) for _ in range(3)}
        assert names == {"agent-play-actor"}
        assert actor.call(lambda: actor.call(lambda: 7)) == 7
        with pytest.raises(ZeroDivisionError):
            actor.call(lambda: 1 / 0)
    finally:
        actor.stop()


MEMINFO = "MemTotal: 32000000 kB\nMemAvailable: 16777216 kB\n"
PSI = "some avg10=12.50 avg60=3.00 avg300=1.00 total=1\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0\n"


def test_memory_numbers_come_from_proc():
    assert procs.meminfo_gb(MEMINFO) == 16.0
    assert procs.memory_pressure(PSI) == 12.5
    assert procs.memory_pressure("") == 0.0


def test_the_run_ends_on_pressure_or_when_less_than_three_gb_is_left():
    assert procs.memory_verdict(10.0, 12.5) == "memory_pressure"
    assert procs.memory_verdict(2.0, 0.0) == "memory_pressure"
    assert procs.memory_verdict(10.0, 1.0) is None


def test_preflight_refuses_a_busy_or_small_machine():
    procs.preflight(available_gb=20.0, others=[])
    with pytest.raises(procs.PreflightRefused):
        procs.preflight(available_gb=8.0, others=[])
    with pytest.raises(procs.PreflightRefused):
        procs.preflight(available_gb=20.0, others=["kwin_wayland --virtual"])


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="PR_SET_PDEATHSIG is Linux only")
def test_killing_the_parent_takes_its_children_with_it(tmp_path):
    script = tmp_path / "parent.py"
    script.write_text(textwrap.dedent(f"""
        import subprocess, sys, time
        sys.path.insert(0, {str(TOOLS)!r})
        from agent_play import procs
        with procs.children_die_with_us():
            child = subprocess.Popen(["sleep", "300"], start_new_session=True)
        print(child.pid, flush=True)
        time.sleep(300)
    """))
    parent = subprocess.Popen([sys.executable, "-I", str(script)], stdout=subprocess.PIPE, text=True)
    child_pid = int(parent.stdout.readline())
    token = server_mod.process_start_token(child_pid)
    assert server_mod.still_that_process(child_pid, token)
    parent.kill()
    parent.wait()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and server_mod.still_that_process(child_pid, token):
        time.sleep(0.1)
    assert not server_mod.still_that_process(child_pid, token)


def test_a_group_is_killed_to_the_last_member_when_its_leader_dies_on_the_first_signal(tmp_path):
    script = textwrap.dedent("""
        import signal, subprocess, sys, time
        child = subprocess.Popen([sys.executable, "-c",
            "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('up', flush=True); time.sleep(60)"],
            stdout=subprocess.PIPE, text=True)
        child.stdout.readline()
        print(child.pid, flush=True)
        time.sleep(60)
    """)
    leader = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True, start_new_session=True)
    straggler = int(leader.stdout.readline())
    registry = procs.PidRegistry(tmp_path / procs.PIDS_NAME)
    registry.add(leader.pid, "launcher", group=True)
    try:
        procs.kill_entries(registry.entries, grace_s=1.0)
        deadline = time.monotonic() + 5
        while Path(f"/proc/{straggler}").exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not procs.group_alive(leader.pid)
    finally:
        leader.kill()
        leader.wait()


def test_a_member_recorded_while_its_leader_lived_is_reaped_after_the_leader_is_gone(tmp_path):
    script = textwrap.dedent("""
        import subprocess, sys, time
        child = subprocess.Popen([sys.executable, "-c", "import time; print('up', flush=True); time.sleep(60)"],
                                 stdout=subprocess.PIPE, text=True)
        child.stdout.readline()
        print(child.pid, flush=True)
        time.sleep(60)
    """)
    leader = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True, start_new_session=True)
    member = int(leader.stdout.readline())
    registry = procs.PidRegistry(tmp_path / procs.PIDS_NAME)
    registry.add(leader.pid, "launcher", group=True)
    registry.track_group_members()
    leader.kill()
    leader.wait()
    try:
        assert Path(f"/proc/{member}").exists()
        assert member in procs.kill_entries(registry.entries, grace_s=1.0)
        deadline = time.monotonic() + 5
        while Path(f"/proc/{member}").exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not Path(f"/proc/{member}").exists()
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.kill(member, 9)


def test_a_group_id_is_not_signalled_once_its_leader_is_gone_and_the_id_may_be_recycled(monkeypatch):
    leader = {"pid": 4242, "started": "t-leader", "role": "launcher", "group": True}
    alive = {(4242, "t-leader"), (4300, "t-compositor")}
    group_signals, pid_signals = [], []

    def killpg(pgid, sig):
        group_signals.append((pgid, sig))
        alive.discard((4242, "t-leader"))
        alive.add((4242, "t-stranger"))

    def kill(pid, sig):
        pid_signals.append((pid, sig))
        if sig == procs.signal.SIGKILL:
            alive.discard((4300, "t-compositor"))

    tokens = {4242: "t-leader", 4300: "t-compositor"}
    monkeypatch.setattr(procs.os, "killpg", killpg)
    monkeypatch.setattr(procs.os, "kill", kill)
    monkeypatch.setattr(procs.os, "waitpid", lambda *a: (0, 0))
    monkeypatch.setattr(procs.display_mod, "group_pids", lambda pgid: [4242, 4300])
    monkeypatch.setattr(procs.server_mod, "process_start_token", lambda pid: tokens.get(pid))
    monkeypatch.setattr(procs.server_mod, "still_that_process", lambda pid, started: (pid, started) in alive)
    monkeypatch.setattr(procs, "_live", lambda pid, started: (pid, started) in alive)

    procs.kill_entries([leader], grace_s=0.2)

    assert group_signals == [(4242, procs.signal.SIGTERM)]
    assert (4300, procs.signal.SIGKILL) in pid_signals
    assert all(pid != 4242 for pid, _ in pid_signals)


def test_a_process_forked_into_the_group_during_the_grace_period_is_killed_too(monkeypatch):
    leader = {"pid": 4242, "started": "t-leader", "role": "launcher", "group": True}
    alive = {(4242, "t-leader")}
    tokens = {4242: "t-leader"}
    members = {"now": [4242]}
    signalled = []

    def kill(pid, sig):
        signalled.append((pid, sig))
        if sig == procs.signal.SIGTERM and pid == 4242:
            # The leader ignores the grace period's signal long enough for a straggler to be forked.
            alive.add((4400, "t-late"))
            tokens[4400] = "t-late"
            members["now"] = [4242, 4400]
        if sig == procs.signal.SIGKILL:
            alive.discard((pid, tokens[pid]))

    monkeypatch.setattr(procs.os, "killpg", lambda pgid, sig: kill(pgid, sig))
    monkeypatch.setattr(procs.os, "kill", kill)
    monkeypatch.setattr(procs.os, "waitpid", lambda *a: (0, 0))
    monkeypatch.setattr(procs.display_mod, "group_pids", lambda pgid: members["now"])
    monkeypatch.setattr(procs.server_mod, "process_start_token", lambda pid: tokens.get(pid))
    monkeypatch.setattr(procs.server_mod, "still_that_process", lambda pid, started: (pid, started) in alive)
    monkeypatch.setattr(procs, "_live", lambda pid, started: (pid, started) in alive)

    killed = procs.kill_entries([leader], grace_s=0.2)

    assert (4400, procs.signal.SIGKILL) in signalled
    assert 4400 in killed
    assert not alive


def test_a_group_whose_leader_is_not_the_recorded_process_is_left_alone(monkeypatch):
    stale = {"pid": 4242, "started": "t-old", "role": "launcher", "group": True}
    monkeypatch.setattr(procs.server_mod, "still_that_process", lambda pid, started: False)
    monkeypatch.setattr(procs.os, "killpg", lambda *a: pytest.fail("signalled a group of someone else"))
    monkeypatch.setattr(procs.os, "kill", lambda *a: pytest.fail("signalled a process of someone else"))
    assert procs.kill_entries([stale], grace_s=0.1) == []


def leave_a_run_with_tokens(artifacts: Path) -> list[Path]:
    (artifacts / "client" / "logs").mkdir(parents=True)
    (artifacts / "client" / "config").mkdir()
    (artifacts / "client-stdout.log").write_text("bridge up, token tok-write")
    (artifacts / "client" / "logs" / "latest.log").write_text("read token tok-read")
    (artifacts / "client" / "config" / "mcpfabric.config.json").write_text('{"token": "tok-write", "readToken": "tok-read"}')
    return [artifacts / "client-stdout.log", artifacts / "client" / "logs" / "latest.log", artifacts / "client" / "config" / "mcpfabric.config.json"]


def test_the_reaper_takes_the_tokens_out_of_the_logs_of_a_run_that_died_without_a_teardown(tmp_path):
    kept = leave_a_run_with_tokens(tmp_path / "run-artifacts")
    registry = procs.PidRegistry(tmp_path / procs.PIDS_NAME)
    registry.keep_artifacts(tmp_path / "run-artifacts")
    procs.reap(tmp_path)
    assert all("tok-" not in path.read_text() for path in kept)
    assert not (tmp_path / procs.PIDS_NAME).exists()


def test_a_process_state_is_read_only_from_a_plain_integer_pid():
    assert procs.proc_state(os.getpid()) in {"R", "S"}
    for hostile in ("../../etc/passwd", "1/../../self", "-1", "0", "", None, True, 12.5, "9" * 30):
        assert procs.proc_state(hostile) is None


def test_the_actor_reports_a_call_that_ended_without_a_result(monkeypatch):
    actor = procs.Actor("test-actor")
    try:
        monkeypatch.setattr(procs.threading.Event, "wait", lambda self, timeout=None: True)
        with pytest.raises(RuntimeError, match="without a result"):
            actor.call(lambda: 1, timeout=0.1)
    finally:
        actor.stop()
