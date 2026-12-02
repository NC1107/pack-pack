import argparse
import sys

import pytest

import boot_server


def test_java_must_be_an_executable():
    assert boot_server.java_executable(sys.executable) == sys.executable
    with pytest.raises(argparse.ArgumentTypeError):
        boot_server.java_executable("/nowhere/java; rm -rf /")


def test_the_heap_is_a_size():
    assert boot_server.heap_size("4G") == "4G"
    assert boot_server.heap_size("3072M") == "3072M"
    for bad in ("4", "4g -XX:+Evil", "0G", "40000G"):
        with pytest.raises(argparse.ArgumentTypeError):
            boot_server.heap_size(bad)


def test_the_report_is_a_json_file_and_the_server_dir_a_directory(tmp_path):
    assert boot_server.report_file(str(tmp_path / "r.json")).name == "r.json"
    with pytest.raises(argparse.ArgumentTypeError):
        boot_server.report_file(str(tmp_path / "r.txt"))
    (tmp_path / "file").write_text("x")
    with pytest.raises(argparse.ArgumentTypeError):
        boot_server.server_dir(str(tmp_path / "file"))
    assert boot_server.server_dir(str(tmp_path / "new")) == (tmp_path / "new").resolve()
