'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { headlessChromeArgs } = require('./e2e/lib/chrome_launch.cjs');

// Keep strings (including template literals), remove only executable-source comments.
function stripComments(source) {
  return source.replace(/("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|(\/\*[\s\S]*?\*\/|\/\/[^\n]*)/g,
    (all, literal) => literal || '');
}
function audit(name, source, expected) {
  const code = stripComments(source);
  assert.doesNotMatch(code, /['"]--(?:headless(?:=new)?|use-mock-keychain)['"]/, `${name}: raw policy flags bypass helper`);
  assert.match(code, /require\(['"].*\/chrome_launch\.cjs['"]\)/, `${name}: helper import missing`);
  assert.equal((code.match(/(?:\.\.\.|args:\s*)headlessChromeArgs\(/g) || []).length, expected, `${name}: executable helper use missing`);
}

test('common Chrome args carry headless and keychain policy; Playwright owns its headless switch', () => {
  const supplied = ['--window-size=1600,900', 'about:blank'];
  const args = headlessChromeArgs(supplied);
  for (const flag of ['--headless=new','--use-mock-keychain','--no-first-run','--no-default-browser-check']) assert.ok(args.includes(flag));
  assert.deepEqual(args.slice(-2), supplied);
  assert.ok(!headlessChromeArgs([], { playwright: true }).some(a => a.startsWith('--headless')));
  assert.ok(headlessChromeArgs([], { playwright: true }).includes('--use-mock-keychain'));
});
test('desktop gate delegates headless mode to Playwright', () => {
  const code = stripComments(fs.readFileSync(path.join(__dirname, 'e2e/desktop-gate.cjs'), 'utf8'));
  assert.match(code, /chromium\.launch\(\{\s*headless:\s*true/);
  assert.doesNotMatch(code, /['"]--headless(?:=new)?['"]/);
});
test('audit mutations reject comment-only flags, missing helper use and old headless syntax', () => {
  const good = "const { headlessChromeArgs } = require('./lib/chrome_launch.cjs'); spawn(chrome, [...headlessChromeArgs()]);";
  audit('fixture',good,1);
  const missing = good.replace('...headlessChromeArgs()', '/* ...headlessChromeArgs(); --use-mock-keychain */');
  assert.notEqual(missing, good, 'mutation applied');
  assert.throws(() => audit('fixture',missing,1), /executable helper use missing/);
  assert.throws(() => audit('fixture',good.replace('...headlessChromeArgs()', "'--headless'"),1), /raw policy flags/);
  assert.throws(() => audit('fixture',good.replace('require(', '/* require(').replace("cjs');", "cjs'); */"),1), /helper import missing/);
});
