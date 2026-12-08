"""No Python comment or docstring, and no rules page, cites a pull request or issue number.

Source: AGENTS.md, "Comments": a comment says why the code is as it is, and a number that points
at a pull request goes stale and sends a reader off the page. A history sentence belongs on the
matching -HISTORY.md page. Ruff's ERA001 and FIX cover commented-out code and TODO markers; this
covers the citations ruff has no rule for. The web side is the no-pr-citation rule in
web/eslint-rules/comments.js. AGENTS.md, "Rule pages", holds the three rules pages to the same
line: each says what is true now, and its -HISTORY.md page carries the numbers.
"""
import ast
import io
import re
import subprocess
import tokenize
from pathlib import Path

# A '#' glued to two or more digits, "PR" then a number, or a /pull/ link. A single digit is
# an index ("decision #6"), and a string literal is runtime text, so neither is a citation.
CITATION = re.compile(r"(?<![\w&])#\d{2,}\b|\bPRs?\s*#?\d+\b|/pull/\d+")

RULES_PAGES = ("docs/runbooks/BACKEND.md", "RESPONSIVE.md", "web/TESTING.md")


def _tracked_python():
    listed = subprocess.run(["git", "ls-files", "*.py"], capture_output=True, text=True,
                            check=True).stdout
    return [Path(path) for path in listed.split()]


def citations(source):
    """(line, text) for each comment line and each docstring line that cites a number."""
    found = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.COMMENT and CITATION.search(tok.string):
            found.append((tok.start[0], tok.string))
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) \
                and node.body and isinstance(node.body[0], ast.Expr):
            doc = node.body[0].value
            if isinstance(doc, ast.Constant) and isinstance(doc.value, str):
                for offset, text in enumerate(doc.value.splitlines()):
                    if CITATION.search(text):
                        found.append((doc.lineno + offset, text.strip()))
    return sorted(found)


def test_no_comment_or_docstring_cites_a_pull_request():
    cited = [f"{path}:{line}: {text}" for path in _tracked_python()
             for line, text in citations(path.read_text())]
    assert cited == []


def test_no_rules_page_cites_a_pull_request():
    cited = [f"{page}:{number}: {text.strip()}" for page in RULES_PAGES
             for number, text in enumerate(Path(page).read_text().splitlines(), start=1)
             if CITATION.search(text)]
    assert cited == []


def test_the_pattern_reads_citations_and_leaves_indexes_and_strings():
    source = (
        '"""Module doc, see PR 12."""\n'
        "x = 1  # fixed in #143\n"
        "y = 2  # decision #6 of the map\n"
        's = "#143 settled"\n'
        "def f():\n"
        '    """Bug from /pull/99."""\n'
    )
    assert [line for line, _ in citations(source)] == [1, 2, 6]
