"""Every GitHub workflow must parse: GitHub drops a broken one without a run, so nothing else would fail."""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOWS = sorted((Path(__file__).resolve().parents[1] / ".github" / "workflows").glob("*.yml"))


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_the_workflow_parses_and_every_step_is_a_command_or_an_action(path):
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(workflow.get("jobs"), dict) and workflow["jobs"], "no jobs"
    for name, job in workflow["jobs"].items():
        for step in job.get("steps", []):
            assert isinstance(step.get("run", ""), str) and ("run" in step or "uses" in step), (name, step)


def test_there_are_workflows_to_check():
    assert WORKFLOWS
