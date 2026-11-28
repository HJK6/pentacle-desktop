'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { validateDesktopConfig } = require('../server/index');

test('desktop configuration refuses missing inputs before listening', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'desktop-config-'));
  try {
    const profile = path.join(root, 'profile.js'), credential = path.join(root, 'credential'), configPath = path.join(root, 'config.json');
    fs.writeFileSync(credential, 'fixture-credential', { mode: 0o600 });
    const input = { bind: '127.0.0.1', port: 34567, identity: 'tailscale', allowed_login: 'user@example.com', origin: 'https://example.com', profile, credential };
    fs.writeFileSync(profile, `module.exports = ${JSON.stringify({ dashboards: { catalogRoot: root, designLibraryRoot: root }, chatStream: { url: 'ws://127.0.0.1:12345', tokenPath: credential } })};\n`, { mode: 0o600 });
    fs.writeFileSync(configPath, JSON.stringify(input), { mode: 0o600 });
    assert.equal(validateDesktopConfig(configPath).profile, profile);
    const invoke = () => require('node:child_process').spawnSync(process.execPath, [path.join(__dirname, '../server/index.js'), '--validate-desktop-config'],
      { env: { ...process.env, PENTACLE_DESKTOP_CONFIG: configPath }, encoding: 'utf8' });
    assert.equal(invoke().status, 0);

    for (const patch of [{ port: 0 }, { bind: '0.0.0.0' }, { allowed_login: '' }, { origin: '' }, { credential: path.join(root, 'missing') }]) {
      fs.writeFileSync(configPath, JSON.stringify({ ...input, ...patch }));
      assert.throws(() => validateDesktopConfig(configPath));
    }
    const { port, ...missingPort } = input;
    fs.writeFileSync(configPath, JSON.stringify(missingPort));
    assert.throws(() => validateDesktopConfig(configPath));
    fs.writeFileSync(configPath, JSON.stringify(input));
    fs.unlinkSync(profile);
    assert.throws(() => validateDesktopConfig(configPath));
    assert.notEqual(invoke().status, 0);
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('desktop routing redirects root and rejects legacy routes', () => {
  const { desktopRoute } = require('../server/index');
  assert.deepEqual(desktopRoute('/'), { status: 302, location: '/next/' });
  assert.deepEqual(desktopRoute('/legacy/'), { status: 404 });
  assert.deepEqual(desktopRoute('/legacy/old.js'), { status: 404 });
  assert.equal(desktopRoute('/next/'), null);
});
