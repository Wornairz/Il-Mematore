"""The search, the drawing and the server stay separate: the first two never import anything outside themselves."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1] / "mematore"


@pytest.mark.parametrize("part, others", [("rag", {"render", "server"}), ("render", {"rag", "server"})])
def test_parts_do_not_import_each_other(part, others):
    for f in (ROOT / part).glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text())):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = " ".join([getattr(node, "module", None) or "", *(a.name for a in node.names)])
                assert not others & set(names.replace(".", " ").split()), f"{f.name}: {names}"
                assert "mcp" not in names.split(".")[0].split()
