"""What a failed pregeneration says in a check: enough to find the chunk and the error without the server's log."""

from e2e import pregen


def test_no_failures_say_nothing():
    assert pregen.describe([]) == ""


def test_the_first_errors_are_named():
    errors = [f"Error generating chunk {n},0: boom {n}" for n in range(5)]
    said = pregen.describe(errors)
    assert said.startswith("5 failed: ")
    assert "chunk 0,0: boom 0" in said and "chunk 2,0: boom 2" in said and "chunk 3,0" not in said
