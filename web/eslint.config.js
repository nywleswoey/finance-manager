// Correctness-only lint for the React app and its Playwright suite: undefined names, unused
// bindings, and the rules of hooks. No formatter and no style rules on purpose: the inventory
// spec reads source text (the `<table` count, the literal `640` sites), so a reformat is a
// test change, not a free one. Run: `npm run lint` (`make lint-web` from the root).
import js from "@eslint/js";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";

export default [
  { ignores: ["dist/", "node_modules/", "playwright-report/", "test-results/"] },
  js.configs.recommended,
  {
    files: ["**/*.{js,jsx}"],
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      parserOptions: { ecmaFeatures: { jsx: true } },
      globals: { ...globals.browser, ...globals.node },
    },
  },
  {
    files: ["src/**/*.{js,jsx}"],
    ignores: ["src/lib/hooks.js"],
    rules: {
      // Effects live in lib/hooks.js behind a named hook (useGet, useFetchInto, useOnMount,
      // useExpiry, useMediaQuery); a view that needs a new kind adds one there.
      "no-restricted-imports": ["error", { paths: [
        { name: "react", importNames: ["useEffect", "useLayoutEffect"],
          message: "Call effects from src/lib/hooks.js: add or reuse a hook there." },
      ] }],
      "no-restricted-syntax": ["error", {
        selector: "MemberExpression[object.name='React'][property.name=/^(useEffect|useLayoutEffect)$/]",
        message: "Call effects from src/lib/hooks.js: add or reuse a hook there.",
      }],
    },
  },
  {
    files: ["src/**/*.{js,jsx}"],
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      // Views reset on a prop change through `useGet` (lib/hooks.js) or a `key`, never by calling
      // setState at the top of an effect.
      "react-hooks/set-state-in-effect": "error",
    },
  },
];
