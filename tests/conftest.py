from pathlib import Path

import pytest

MINIMAL = """\
version: 1
project:
  name: example
  description: 合成项目
rules:
  - id: earlier
    title: Earlier rule
    priority: 10
    body: Keep the instructions clear.
  - id: later
    title: Later rule
    priority: 20
    body: Keep the example local.
"""


@pytest.fixture
def source_file(tmp_path: Path) -> Path:
    source = tmp_path / "agents.yaml"
    source.write_text(MINIMAL, encoding="utf-8")
    return source
