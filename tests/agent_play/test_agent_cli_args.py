import argparse
import os
import sys

import pytest

from agent_play.cli_args import java_executable, java_path, model_name, one_of, pid_number, within
from agent_play.platform_guard import require_linux


POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="the java paths and the executable bit are POSIX notions")


@pytest.fixture
def fake_java(tmp_path):
    path = tmp_path / "java"
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return path


@POSIX_ONLY
def test_a_java_path_is_accepted_when_it_is_an_absolute_executable_named_java(fake_java):
    assert java_executable(str(fake_java)) == str(fake_java)


@POSIX_ONLY
@pytest.mark.parametrize("hostile", ["java", "--version", "-javaagent:x.jar", "/bin/sh", "/no/such/java", "", "/tmp/java; id"])
def test_a_java_path_that_could_be_an_option_or_another_program_is_refused(hostile):
    with pytest.raises(ValueError):
        java_executable(hostile)


@POSIX_ONLY
def test_the_shape_check_does_not_need_the_file_so_a_dry_run_works_anywhere():
    assert java_path("/opt/missing/bin/java") == "/opt/missing/bin/java"
    for hostile in ("java", "-javaagent:x", "/bin/sh"):
        with pytest.raises(ValueError):
            java_path(hostile)


@POSIX_ONLY
def test_a_non_executable_java_file_is_refused(tmp_path):
    path = tmp_path / "java"
    path.write_text("")
    path.chmod(0o644)
    with pytest.raises(ValueError, match="executable"):
        java_executable(str(path))


@POSIX_ONLY
def test_the_java_check_is_a_usage_error_for_argparse(capsys):
    parser = argparse.ArgumentParser()
    parser.add_argument("--java", type=java_path)
    with pytest.raises(SystemExit):
        parser.parse_args(["--java", "--evil"])
    assert "--java" in capsys.readouterr().err


def test_a_path_must_stay_under_its_root(tmp_path):
    inside = tmp_path / "a" / "b"
    assert within(inside, tmp_path) == inside.resolve()
    assert within(tmp_path, tmp_path) == tmp_path.resolve()
    for outside in (tmp_path / "..", tmp_path / "a" / ".." / ".." / "x", tmp_path.parent):
        with pytest.raises(ValueError, match="outside"):
            within(outside, tmp_path)


def test_a_symlink_cannot_lead_out_of_the_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    link = root / "out"
    try:
        link.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("no symlink permission")
    with pytest.raises(ValueError, match="outside"):
        within(link / "file", root)


def test_a_pid_is_only_ever_a_positive_decimal_integer():
    assert pid_number(4242) == 4242
    assert pid_number("4242") == 4242
    for hostile in ("../etc", "1/2", "0", "-5", " 7", "7\n", "", 3.5, True, None, "9" * 12):
        with pytest.raises(ValueError):
            pid_number(hostile)


def test_the_harness_refuses_to_start_off_linux():
    require_linux("linux")
    for other in ("win32", "darwin"):
        with pytest.raises(SystemExit, match="needs Linux"):
            require_linux(other)
    assert sys.platform  # the real platform is only read when none is given


def test_a_model_name_is_a_plain_token():
    assert model_name("sonnet") == "sonnet"
    assert model_name("claude-sonnet-4-6") == "claude-sonnet-4-6"
    for hostile in ("--dangerously-skip-permissions", "-m", "a b", "x;id", "", "$(id)", "a" * 100):
        with pytest.raises(ValueError):
            model_name(hostile)


def test_one_of_returns_our_constant_or_refuses():
    assert one_of("god", ("fair", "god")) == "god"
    with pytest.raises(ValueError, match="not one of"):
        one_of("--yolo", ("fair", "god"))
