"""Each mapped package names every module on its own entry line, and every portfolio
module sits in exactly one import-linter list.

Source: AGENTS.md, "Each package's __init__.py docstring is its module map; keep it
current when adding a module." The contracts name today's modules by hand, so a module
left off both lists would pass every contract.
"""
import ast
import re
import tomllib
from pathlib import Path

# The packages whose maps agents are told to trust. A module is a sibling .py file
# or an immediate subpackage. __init__ is the map itself. A dunder file such as
# __main__ is a runner, not a map entry.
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
    names = {path.stem for path in root.glob("*.py")
             if path.name != "__init__.py" and not path.stem.startswith("__")}
    names |= {path.name for path in root.iterdir() if (path / "__init__.py").is_file()}
    return names


def test_every_module_is_named_in_its_package_map():
    missing = []
    for package in MAPPED:
        doc = ast.get_docstring(ast.parse(Path(package, "__init__.py").read_text())) or ""
        for name in sorted(modules(package)):
            # An entry line, the layout every map already uses. A mention in prose does not count.
            if re.search(rf"(?m)^\s*{re.escape(name)}/?\s", doc) is None:
                missing.append(f"{package}/{name}")
    assert missing == []


def test_every_portfolio_module_is_in_exactly_one_contract_list():
    data = tomllib.loads(Path("pyproject.toml").read_text())
    contracts = data["tool"]["importlinter"]["contracts"]
    kernel = next(c for c in contracts if c["name"] == "Kernel imports no product")
    kernel_names = {m.removeprefix("portfolio.") for m in kernel["source_modules"]}
    product_names = {m.removeprefix("portfolio.") for m in kernel["forbidden_modules"]}
    assert kernel_names.isdisjoint(product_names)
    assert kernel_names | product_names == modules("portfolio")
