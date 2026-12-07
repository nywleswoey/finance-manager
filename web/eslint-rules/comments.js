// Two rules for what a comment may hold. A comment says why the code is as it is or a constraint
// it keeps; it is not a place to park code, and a pull-request number in it goes stale.
import { parse } from "espree";

// A '#' glued to two or more digits, "PR" then a number, or a /pull/ link. One digit is an index
// and a hex colour with a letter in it is not all digits. A colour made only of digits does
// match: name it in a comment by words.
const CITATION = /(?<![\w&])#\d{2,}\b|\bPRs?\s*#?\d+\b|\/pull\/\d+/;

// An expression statement of these kinds is a call or an effect, which prose never is. A bare
// word, a member chain or a `a - b` reads as a sentence fragment and parses as an expression too.
const CODE_EXPRESSIONS = new Set([
  "CallExpression", "AssignmentExpression", "UpdateExpression", "AwaitExpression",
  "NewExpression", "ArrowFunctionExpression", "FunctionExpression", "JSXElement", "JSXFragment",
]);

function parsesAsCode(text) {
  let program;
  try {
    program = parse(text, { ecmaVersion: "latest", sourceType: "module", ecmaFeatures: { jsx: true } });
  } catch {
    return false;
  }
  return program.body.some((node) => node.type !== "ExpressionStatement"
    ? node.type !== "LabeledStatement" && node.type !== "EmptyStatement"
    : CODE_EXPRESSIONS.has(node.expression.type));
}

// Runs of `//` comments on consecutive lines read as one block, so a commented-out `if (...) {`
// ... `}` is judged whole instead of one unparseable line at a time.
function lineRuns(comments) {
  const runs = [];
  for (const comment of comments) {
    const run = runs[runs.length - 1];
    if (comment.type === "Line" && run && run[run.length - 1].type === "Line"
        && run[run.length - 1].loc.end.line + 1 === comment.loc.start.line) run.push(comment);
    else runs.push([comment]);
  }
  return runs;
}

export default {
  rules: {
    "no-pr-citation": {
      meta: { type: "problem", schema: [], messages: {
        cited: "A comment states why the code is as it is; drop the pull-request number, and put history in a -HISTORY.md page.",
      } },
      create(context) {
        return { Program() {
          for (const comment of context.sourceCode.getAllComments()) {
            if (CITATION.test(comment.value)) context.report({ loc: comment.loc, messageId: "cited" });
          }
        } };
      },
    },
    "no-commented-out-code": {
      meta: { type: "problem", schema: [], messages: {
        code: "This comment parses as code. Delete it: version control keeps the old code.",
      } },
      create(context) {
        return { Program() {
          for (const run of lineRuns(context.sourceCode.getAllComments())) {
            if (run[0].type === "Block" && /^\*|^\s*eslint|^\s*global /.test(run[0].value)) continue;
            const whole = run.map((comment) => comment.value).join("\n");
            // A run that does not parse whole may still hold a code line among prose lines.
            const groups = run.length > 1 && !parsesAsCode(whole) ? run.map((comment) => [comment]) : [run];
            for (const group of groups) {
              if (!parsesAsCode(group.map((comment) => comment.value).join("\n"))) continue;
              context.report({ loc: { start: group[0].loc.start, end: group[group.length - 1].loc.end }, messageId: "code" });
            }
          }
        } };
      },
    },
  },
};
