"""No startup module imports redis at module level.

Under the autoreloader, a module-level "import redis" races with django_redis importing
redis.connection in another thread, and redis 8.2.1 fails with "cannot import name
'HiredisRespSerializer' from partially initialized module 'redis.connection'".
Import redis inside the function that needs it instead.
"""

import ast
from pathlib import Path

import core.views

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".venv", ".git", "node_modules", "migrations", "tests", "design", "_site"}


def _module_level_redis_imports(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    lines = []
    for node in tree.body:  # top level only: imports inside functions are fine
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module or ""]
        else:
            continue
        if any(name == "redis" or name.startswith("redis.") for name in names):
            lines.append(node.lineno)
    return lines


def test_core_views_has_no_module_level_redis_import():
    assert _module_level_redis_imports(Path(core.views.__file__)) == []


def test_no_project_module_imports_redis_at_module_level():
    found = {}
    for path in ROOT.rglob("*.py"):
        if SKIP_DIRS.intersection(path.relative_to(ROOT).parts):
            continue
        lines = _module_level_redis_imports(path)
        if lines:
            found[str(path.relative_to(ROOT))] = lines
    assert found == {}
