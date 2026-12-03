import json

import pytest

from agent_play import procs, run_agent


@pytest.fixture
def dry(capsys, monkeypatch):
    def nothing_starts(*args, **kwargs):
        raise AssertionError("a dry run started something")

    monkeypatch.setattr(run_agent.subprocess, "run", nothing_starts)
    monkeypatch.setattr(procs.RunLock, "acquire", nothing_starts)
    monkeypatch.setattr(procs, "reap", nothing_starts)

    def run(*argv):
        assert run_agent.main(["--dry-run", *argv]) == 0
        return json.loads(capsys.readouterr().out)

    return run


def test_a_dry_run_prints_the_command_and_the_config_and_starts_nothing(dry):
    out = dry()
    command = out["command"]
    assert command[0] == "claude" and "--mcp-config" in command and "--strict-mcp-config" in command
    assert command[command.index("--mcp-config") + 1] == out["mcp_config_path"]
    assert "MODE fair, rescue act" in out["headline"]


def test_claude_gets_no_built_in_tools_and_only_the_servers_tools(dry):
    command = dry()["command"]
    assert command[command.index("--tools") + 1] == ""
    assert command[command.index("--allowedTools") + 1] == "mcp__packpack-play__*"
    assert "--restricted" in command and command[command.index("--permission-mode") + 1] == "dontAsk"


def test_the_config_names_the_server_script_and_the_gate_only_there(dry):
    server = dry()["mcp_config"]["mcpServers"]["packpack-play"]
    assert server["env"]["PACKPACK_AGENT_PLAY"] == "1" and server["args"][0].endswith("tools/agent_play/server.py")
    assert server["command"].endswith("run/agent_play/venv/bin/python")
    assert "DISPLAY" not in server["env"] and "WAYLAND_DISPLAY" not in server["env"]


def test_the_role_prompt_is_in_the_command_and_roles_are_a_closed_set(dry):
    command = dry("--role", "bughunt")["command"]
    assert "playtesting a Minecraft modpack to find bugs" in command[command.index("--system-prompt") + 1]
    with pytest.raises(SystemExit):
        run_agent.main(["--dry-run", "--role", "nonsense"])


def test_mode_and_rescue_reach_the_kickoff_prompt(dry):
    command = dry("--mode", "god", "--rescue", "observe_only")["command"]
    assert "mode=god" in command[2] and "rescue=observe_only" in command[2]


def test_the_parents_display_is_not_passed_to_claude(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    env = run_agent.child_environment()
    assert "DISPLAY" not in env and "WAYLAND_DISPLAY" not in env and "HOME" in env


@pytest.fixture
def java(tmp_path):
    path = tmp_path / "jdk" / "java"
    path.parent.mkdir()
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return str(path)


def test_a_real_start_without_the_venv_stops_with_a_pointer_to_setup(monkeypatch, tmp_path, java):
    def nothing_starts(*args, **kwargs):
        raise AssertionError("claude was started")

    monkeypatch.setattr(run_agent, "venv_python", lambda root=None: tmp_path / "no-venv" / "python")
    monkeypatch.setattr(run_agent.subprocess, "run", nothing_starts)
    with pytest.raises(SystemExit, match="setup.py"):
        run_agent.main(["--java", java])


def test_a_real_start_takes_the_lock_writes_the_config_and_releases_the_lock(monkeypatch, tmp_path, java):
    started = []
    monkeypatch.setattr(procs, "RUN_DIR", tmp_path)
    monkeypatch.setattr(run_agent, "venv_python", lambda root=None: tmp_path / "venv" / "python")
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "python").write_text("")
    monkeypatch.setattr(procs, "reap", lambda root=None: [])

    def fake_run(command, **kwargs):
        started.append((command, kwargs["cwd"]))
        holder = json.loads((tmp_path / procs.LOCK_NAME).read_text())
        assert holder["pid"] > 0
        with pytest.raises(procs.LockHeld):
            procs.RunLock(tmp_path).acquire()
        return type("Done", (), {"returncode": 0})()

    monkeypatch.setattr(run_agent.subprocess, "run", fake_run)
    assert run_agent.main(["--java", java]) == 0
    command, cwd = started[0]
    config = json.loads((cwd / "mcp.json").read_text())
    token = config["mcpServers"]["packpack-play"]["env"][procs.LOCK_TOKEN_ENV]
    assert token and command[0] == "claude"
    procs.RunLock(tmp_path).acquire().release()


def test_a_real_start_refuses_a_java_that_is_not_there(monkeypatch, tmp_path):
    monkeypatch.setattr(procs.RunLock, "acquire", lambda self: pytest.fail("the lock was taken"))
    with pytest.raises(SystemExit, match="no executable file"):
        run_agent.main(["--java", str(tmp_path / "java")])


def test_a_java_argument_that_could_be_an_option_is_a_usage_error(capsys):
    with pytest.raises(SystemExit):
        run_agent.parser().parse_args(["--java", "-javaagent:evil.jar"])
    assert "--java" in capsys.readouterr().err


def test_a_model_argument_that_could_be_an_option_is_a_usage_error(capsys):
    with pytest.raises(SystemExit):
        run_agent.parser().parse_args(["--model", "--dangerously-skip-permissions"])
    assert "--model" in capsys.readouterr().err


def test_the_mcp_config_carries_the_role_to_the_server():
    from agent_play import run_agent, server
    env = run_agent.mcp_config("/java", "tok", role="helmsman")["mcpServers"][run_agent.SERVER_NAME]["env"]
    assert env[run_agent.ROLE_ENV] == "helmsman" and run_agent.ROLE_ENV == server.ROLE_ENV
