"""The recorder of the invisible display: one at a time, because every extra concurrent grab makes x11grab drop more frames."""

from types import SimpleNamespace

import pytest

from e2e import display


class FakeProcess:
    def __init__(self, *_args, **_kwargs):
        self.running = True

    def poll(self):
        return None if self.running else 0

    def send_signal(self, _signal):
        self.running = False

    def wait(self, timeout=None):
        return 0


@pytest.fixture
def shown(tmp_path, monkeypatch):
    monkeypatch.setattr(display.subprocess, "Popen", FakeProcess)
    return SimpleNamespace(env=dict, width=1280, height=720, display=":9", recorder=None)


def test_a_second_recorder_on_a_display_that_is_being_recorded_is_refused(shown, tmp_path):
    first = display.Recorder(shown, tmp_path / "one.mp4").start()
    with pytest.raises(display.RecorderBusy, match="one recorder at a time"):
        display.Recorder(shown, tmp_path / "two.mp4").start()
    assert first.recording


def test_a_display_can_be_recorded_again_once_the_recorder_stopped(shown, tmp_path):
    display.Recorder(shown, tmp_path / "one.mp4").start().stop()
    second = display.Recorder(shown, tmp_path / "two.mp4").start()
    assert second.recording and shown.recorder is second


def test_a_recorder_can_be_started_again_after_it_stopped_itself(shown, tmp_path):
    recorder = display.Recorder(shown, tmp_path / "one.mp4").start()
    recorder.stop()
    assert not recorder.recording
    assert recorder.start().recording
