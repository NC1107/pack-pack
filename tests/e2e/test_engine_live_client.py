"""The live client answers snippets over its socket: what they print, their errors, and what the games logged meanwhile."""

import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from e2e import live_client as lc

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the client tier runs on Linux only")


@pytest.fixture
def session(tmp_path):
    logs = tmp_path / "server" / "logs"
    logs.mkdir(parents=True)
    (logs / "latest.log").write_text("boot\n")
    client = ["start\n"]
    game = SimpleNamespace(alive=True, log_text=lambda: "".join(client), tap=None, click=None)
    tier = SimpleNamespace(game=game, server=SimpleNamespace(dir=tmp_path / "server"), rcon=lambda command: f"did {command}",
                           look_at=None, chat_lines=list, alive=lambda: tier.health > 0, press_respawn_until_alive=None, health=20)
    made = lc.LiveSession(tier)
    made.client, made.server_file = client, logs / "latest.log"
    return made


def test_a_snippet_prints_and_keeps_its_names(session):
    assert session.run("a = rcon('list'); print(a)")["printed"] == "did list\n"
    assert session.run("print(a)")["printed"] == "did list\n"


def test_an_error_comes_back_and_does_not_end_the_session(session):
    assert "ZeroDivisionError" in session.run("1/0")["error"]
    assert session.run("print(1)")["error"] is None


def test_a_reply_tells_what_the_games_logged_since_the_last_one(session):
    session.client.append("[09:00:00] [Render thread/INFO] [x/]: [System] [CHAT] Helmsman drowned\n")
    with session.server_file.open("a") as log:
        log.write("[09:00:00] [Server thread/WARN] [dev.nc1107.packpack.Keel/]: no keel\n")
    reply = session.run("pass")
    assert reply["chat"] == ["Helmsman drowned"] and reply["our_warnings"] == ["no keel"]
    assert session.run("pass")["chat"] == []


def test_a_dead_player_is_said_to_be(session):
    session.tier.health = 0
    assert "respawn()" in session.run("pass")["player_is"]


def answer_once_listening(address, message):
    for _ in range(200):
        try:
            return lc.send(address, message)
        except (FileNotFoundError, ConnectionRefusedError):
            time.sleep(0.02)
    raise AssertionError("the session never listened")


def test_the_socket_carries_snippets_until_quit(session):
    with tempfile.TemporaryDirectory() as folder:
        address, counts = Path(folder) / "s", []
        server = threading.Thread(target=lambda: counts.append(lc.serve(session, address, 10.0)))
        server.start()
        assert answer_once_listening(address, {"code": "print(2 + 2)"})["printed"] == "4\n"
        lc.send(address, {"quit": True})
        server.join(10)
        assert counts == [1]
