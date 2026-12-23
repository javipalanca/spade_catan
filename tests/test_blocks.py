"""The blocks of the workshop: what they write is still a program."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import spade_catan
from spade_catan.workshop import check

HERE = Path(spade_catan.__file__).parent


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")
def test_blocks(tmp_path):
    test = Path(__file__).with_name("blocks_test.mjs")
    module = tmp_path / "blocks.mjs"  # as the page loads it: as a module
    shutil.copy(HERE / "blocks.js", module)
    done = subprocess.run(
        ["node", str(test), str(module), str(HERE / "bdi_player.asl")],
        capture_output=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    programs = json.loads(done.stdout)
    assert len(programs) == 3
    assert [check("a.asl", text) for text in programs] == [[], [], []]
