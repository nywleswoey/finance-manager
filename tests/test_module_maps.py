"""Each mapped package names every module in its __init__ docstring.

Source: AGENTS.md, "Each package's __init__.py docstring is its module map; keep it
current when adding a module."
"""
import ast
import re
from pathlib import Path

# The packages whose maps agents are told to trust. A module is a sibling .py file
# or an immediate subpackage. __init__ is the map itself, not an entry in it.
MAPPED = (
    "portfolio",
    "portfolio/performance",
    "portfolio/dividends",
    "ingestion",
    "build",
    "server",
    "server/routes",
)


def modules(package):
    root = Path(package)
    names = {path.stem for path in root.glob("*.py") if path.name != "__init__.py"}
    names |= {path.name for path in root.iterdir() if (path / "__init__.py").is_file()}
    return names


def test_every_module_is_named_in_its_package_map():
    missing = []
    for package in MAPPED:
        doc = ast.get_docstring(ast.parse(Path(package, "__init__.py").read_text())) or ""
        for name in sorted(modules(package)):
            # A shorter name is a word of its own. `load` must not pass because `load_helpers`
            # contains those letters.
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", doc) is None:
                missing.append(f"{package}/{name}")
    assert missing == []
