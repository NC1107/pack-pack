import inspect
import json

import pytest

from agent_play import server

SCHEMA = {
    "session_start": ["mode", "world", "seed", "role", "budget", "rescue"],
    "session_stop": ["verdict"],
    "observe": ["detail"],
    "screenshot": ["crop"],
    "act": ["keys", "duration_ticks", "look", "hotbar", "use", "attack"],
    "use_block": ["x", "y", "z"],
    "goto": ["x", "y", "z", "reach", "timeout_s"],
    "read_screen": [],
    "click": ["widget", "slot", "button", "x", "y"],
    "chat": ["text"],
    "report_finding": ["kind", "title", "expected", "observed", "severity", "screenshot"],
    "sub_status": [],
}


def test_there_are_exactly_the_twelve_pilot_tools():
    assert len(server.PILOT_TOOLS) == 12 and set(server.PILOT_TOOLS) == set(SCHEMA)


def test_each_tool_has_the_arguments_of_the_design_and_a_description():
    runtime = server.Runtime()
    for name, params in SCHEMA.items():
        method = getattr(runtime, name)
        assert list(inspect.signature(method).parameters) == params, name
        assert (method.__doc__ or "").strip(), name


def test_no_tool_beyond_the_twelve_is_public_on_the_runtime():
    public = {n for n, m in inspect.getmembers(server.Runtime, inspect.isfunction) if not n.startswith("_")}
    assert public == set(SCHEMA)


def test_the_gate_needs_the_env_var():
    assert server.gate_open({"PACKPACK_AGENT_PLAY": "1"}) and not server.gate_open({}) and not server.gate_open({"PACKPACK_AGENT_PLAY": "0"})


def test_session_start_checks_the_gate_again_and_boots_nothing_when_closed():
    made = []
    runtime = server.Runtime(session_factory=lambda **kw: made.append(kw), environ={})
    reply = json.loads(runtime.session_start())
    assert reply["ok"] is False and reply["code"] == "gate_closed" and made == []


class StubSession:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.stopped = None

    def start(self):
        return {"run": "r1", "mode": self.kwargs["mode"], "rescue": self.kwargs["rescue_mode"], "headline": "MODE fair"}

    def observe(self, detail="brief"):
        return {"ok": True, "obs": {"pos": [0, 0, 0]}, "tick": 5, "step": 0, "delta": {}, "warnings": []}

    def screenshot(self, crop=None):
        return {"ok": True, "png": b"\x89PNG", "saved": "frames/x.png", "tick": 5, "step": 0, "warnings": []}

    def chat(self, text):
        raise server.fair.FairError("command_refused", "no slash")

    def stop(self, verdict=None):
        self.stopped = verdict
        return {"ok": True, "verdict": verdict}


@pytest.fixture
def runtime():
    return server.Runtime(session_factory=lambda **kw: StubSession(**kw), environ={"PACKPACK_AGENT_PLAY": "1"})


def test_tools_before_a_session_say_so(runtime):
    reply = json.loads(runtime.observe())
    assert reply == {"ok": False, "code": "no_session", "message": "no session is running", "hint": "call session_start first"}


def test_start_observe_and_stop_return_compact_json(runtime):
    started = runtime.session_start(mode="fair", rescue="observe_only")
    assert " " not in started.replace(" now", "")[:20] and json.loads(started)["ok"] is True
    assert json.loads(started)["rescue"] == "observe_only" and json.loads(started)["first"]["obs"] == {"pos": [0, 0, 0]}
    assert json.loads(runtime.session_start())["code"] == "already_started"
    assert ", " not in runtime.observe() and json.loads(runtime.observe())["tick"] == 5
    assert json.loads(runtime.session_stop("done"))["verdict"] == "done"
    assert json.loads(runtime.observe())["code"] == "no_session"


def test_a_checkpoint_world_is_not_available_yet(runtime):
    assert json.loads(runtime.session_start(world="checkpoint:x"))["code"] == "unsupported_world"


def test_a_fair_error_becomes_a_structured_error_not_a_traceback(runtime):
    runtime.session_start()
    reply = json.loads(runtime.chat("/give @s diamond"))
    assert reply["ok"] is False and reply["code"] == "command_refused" and "Traceback" not in json.dumps(reply)


def test_a_screenshot_is_returned_as_image_content_not_base64_text():
    pytest.importorskip("mcp.server.mcpserver")
    runtime = server.Runtime(session_factory=lambda **kw: StubSession(**kw), environ={"PACKPACK_AGENT_PLAY": "1"})
    runtime.session_start()
    content = runtime.screenshot()
    assert isinstance(content, list) and content[0].__class__.__name__ == "Image"
    assert "base64" not in content[1] and json.loads(content[1])["saved"] == "frames/x.png"


def test_a_start_that_fails_is_reported_and_leaves_no_session():
    class Failing(StubSession):
        def start(self):
            raise RuntimeError("no memory")

    runtime = server.Runtime(session_factory=lambda **kw: Failing(**kw), environ={"PACKPACK_AGENT_PLAY": "1"})
    assert json.loads(runtime.session_start())["code"] == "start_failed" and runtime.session is None


def test_the_mcp_server_registers_exactly_the_twelve_tools_with_schemas():
    pytest.importorskip("mcp.server.mcpserver")
    import asyncio

    mcp_server = server.build_server(server.Runtime())
    listed = asyncio.run(mcp_server.list_tools())
    tools = {tool.name: tool for tool in (listed.tools if hasattr(listed, "tools") else listed)}
    assert set(tools) == set(server.PILOT_TOOLS)
    for name, params in SCHEMA.items():
        assert set(tools[name].input_schema["properties"] if hasattr(tools[name], "input_schema") else tools[name].inputSchema["properties"]) == set(params), name


def test_the_server_script_exits_at_once_without_the_gate_variable():
    import subprocess
    import sys
    from pathlib import Path
    script = Path(server.__file__)
    result = subprocess.run([sys.executable, "-I", str(script)], capture_output=True, text=True, check=False, timeout=60, env={})
    assert result.returncode == 2 and "PACKPACK_AGENT_PLAY=1" in result.stderr


def test_the_launched_role_holds_whatever_role_session_start_is_given():
    runtime = server.Runtime(session_factory=lambda **kw: StubSession(**kw),
                             environ={"PACKPACK_AGENT_PLAY": "1", server.ROLE_ENV: "helmsman"})
    runtime.session_start(role="pilot")
    assert runtime.session.kwargs["role"] == "helmsman"
