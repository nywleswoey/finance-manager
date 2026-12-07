// Source: AGENTS.md, "Comments". Each case is a comment the rules must flag or
// must leave alone; a real comment that merely looks like code or a number is the risk.
import assert from "node:assert/strict";
import { test } from "node:test";
import { Linter } from "eslint";
import comments from "./comments.js";

function lint(code) {
  const linter = new Linter();
  const messages = linter.verify(code, [{
    plugins: { comments },
    languageOptions: { ecmaVersion: "latest", sourceType: "module", parserOptions: { ecmaFeatures: { jsx: true } } },
    rules: { "comments/no-pr-citation": "error", "comments/no-commented-out-code": "error" },
  }]);
  return messages.map((m) => `${m.ruleId}:${m.line}`);
}

test("flags a pull-request number, a PR word and a pull link in a comment", () => {
  assert.deepEqual(lint("// fixed in #143\nconst a = 1;"), ["comments/no-pr-citation:1"]);
  assert.deepEqual(lint("/* see PR 12 */"), ["comments/no-pr-citation:1"]);
  assert.deepEqual(lint("// github.com/o/r/pull/9"), ["comments/no-pr-citation:1"]);
});

test("leaves an index, a hex colour and a string alone", () => {
  assert.deepEqual(lint("// decision #6 of the map\n// colour #fff and #1a2b3c\nconst s = '#143';"), []);
});

test("flags a commented-out statement, single line or a run of lines", () => {
  assert.deepEqual(lint("// const total = rows.length;"), ["comments/no-commented-out-code:1"]);
  assert.deepEqual(lint("// if (x) {\n//   run(x);\n// }"), ["comments/no-commented-out-code:1"]);
  assert.deepEqual(lint("// setOpen(false);"), ["comments/no-commented-out-code:1"]);
});

test("flags a code line inside a run of prose lines", () => {
  assert.deepEqual(lint("// Rows sit below the header.\n// const total = rows.length;\n// Holdings: width - gap"),
    ["comments/no-commented-out-code:2"]);
});

test("leaves prose that happens to parse alone", () => {
  assert.deepEqual(lint("// Holdings\n// note: width - gap\n// a.b.c\n// Rows sit below the header."), []);
});
