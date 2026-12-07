"""Each mapped package names every module on its own entry line, and every portfolio
module sits in exactly one import-linter list.

Source: AGENTS.md, "Module maps": each mapped package's __init__.py docstring lists every
module, and a new portfolio module also goes in an import-linter list. The contracts name
today's modules by hand, so a module left off both lists would pass every contract.
"""
import ast
import re
import subprocess
import tomllib
from pathlib import Path


def _tracked_packages():
    """Every folder git tracks an __init__.py in: the packages whose maps agents are told to
    trust, so a new package with a map is checked without being named here."""
    listed = subprocess.run(["git", "ls-files", "*__init__.py"], capture_output=True, text=True,
                            check=True).stdout
    return tuple(sorted(Path(path).parent.as_posix() for path in listed.split()))


# A module is a sibling .py file or an immediate subpackage. __init__ is the map itself. A
# dunder file such as __main__ is a runner, not a map entry.
MAPPED = _tracked_packages()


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
    contracts = {c["name"]: c for c in data["tool"]["importlinter"]["contracts"]}
    kernel = contracts["Kernel imports no product"]
    kernel_names = {m.removeprefix("portfolio.") for m in kernel["source_modules"]}
    product_names = {m.removeprefix("portfolio.") for m in kernel["forbidden_modules"]}
    assert kernel_names.isdisjoint(product_names)
    assert kernel_names | product_names == modules("portfolio")
    # The other contracts copy these lists by hand. A module named only here would still
    # pass: build could import it, and a Spending module could import portfolio.twr.
    build = contracts["Build reads only the kernel"]
    assert set(build["forbidden_modules"]) == set(kernel["forbidden_modules"])
    spending = contracts["Spending does not import Portfolio"]
    portfolio = contracts["Portfolio does not import Spending"]
    spending_sources = set(spending["source_modules"])
    portfolio_sources = set(portfolio["source_modules"])
    assert spending_sources.isdisjoint(portfolio_sources)
    assert set(spending["forbidden_modules"]) == portfolio_sources
    assert set(portfolio["forbidden_modules"]) == spending_sources
    # networth is a product too: its own two contracts name it, and no other list does.
    networth = contracts["Networth does not import Spending"]
    assert set(networth["source_modules"]) == {"portfolio.networth"}
    assert set(networth["forbidden_modules"]) == spending_sources
    no_networth = contracts["No product imports Networth"]
    networth_sources = set(networth["source_modules"])
    assert set(no_networth["forbidden_modules"]) == {"portfolio.networth"}
    assert set(no_networth["source_modules"]) == spending_sources | portfolio_sources
    # Every product is a source of exactly one of the three lists, so a product module left
    # off all of them fails here.
    assert networth_sources.isdisjoint(spending_sources | portfolio_sources)
    all_sources = spending_sources | portfolio_sources | networth_sources
    assert {m.removeprefix("portfolio.") for m in all_sources} == product_names
