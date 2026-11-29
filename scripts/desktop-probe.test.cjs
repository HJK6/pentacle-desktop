'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const { verifyAssets } = require('./desktop-probe.cjs');
const digest = value => crypto.createHash('sha256').update(value).digest('hex');

test('all static bytes and exactly substituted entry HTML match', async () => {
  const entry = '<head><!--PENTACLE_CONFIG--></head>';
  const config = { title: 'test<value' };
  const expected = entry.replace('<!--PENTACLE_CONFIG-->', `<script>window.__PENTACLE_CONFIG__=${JSON.stringify(config).replace(/</g, '\\u003c')};</script>`);
  const assets = { 'next/index.html': Buffer.from(entry), 'next/a.css': Buffer.from('a{}') };
  const served = { 'next/index.html': Buffer.from(expected), 'next/a.css': Buffer.from('a{}') };
  const manifest = Object.fromEntries(Object.entries(assets).map(([path, bytes]) => [path, digest(bytes)]));
  const fetch = async path => served[path];
  assert.equal(await verifyAssets(fetch, manifest, assets['next/index.html'], config), true);
  served['next/a.css'] = Buffer.from('changed');
  assert.equal(await verifyAssets(fetch, manifest, assets['next/index.html'], config), false);
  served['next/a.css'] = assets['next/a.css'];
  served['next/index.html'] = assets['next/index.html'];
  assert.equal(await verifyAssets(fetch, manifest, assets['next/index.html'], config), false);
});

test('missing configuration marker cannot pass as an injected entry', async () => {
  const entry = Buffer.from('<head></head>');
  const manifest = { 'next/index.html': digest(entry) };
  assert.equal(await verifyAssets(async () => entry, manifest, entry, {}), false);
});

test('manifest paths cannot escape the asset root', async () => {
  const entry = Buffer.from('<!--PENTACLE_CONFIG-->');
  const config = {};
  const served = Buffer.from(`<script>window.__PENTACLE_CONFIG__=${JSON.stringify(config)};</script>`);
  const manifest = { 'next/index.html': digest(entry), '../outside': digest('x') };
  let escaped = false;
  assert.equal(await verifyAssets(async path => { if (path.startsWith('..')) escaped = true; return path.startsWith('..') ? Buffer.from('x') : served; }, manifest, entry, config), false);
  assert.equal(escaped, false);
  const query = { 'next/index.html': digest(entry), 'next/a.js?alias': digest('x') };
  assert.equal(await verifyAssets(async name => name === 'next/index.html' ? served : Buffer.from('x'), query, entry, config), false);
});

test('before and after identities must be live and unchanged', () => {
  const { compareBaseline } = require('./desktop-probe.cjs');
  const before = { web: 'a'.repeat(64), daemon: 'b'.repeat(64), live: true };
  assert.equal(compareBaseline(before, { ...before }), true);
  assert.equal(compareBaseline(before, { ...before, daemon: 'c'.repeat(64) }), false);
  assert.equal(compareBaseline(before, { ...before, live: false }), false);
});

test('release process must be the configured job and listener', () => {
  const { verifyBinding } = require('./desktop-probe.cjs');
  const descriptor = 'path = /example/job.plist\n/example/release/server/index.js\npid = 123\n';
  assert.equal(verifyBinding(descriptor, '/example/job.plist', '/example/release/server/index.js', ['123']), true);
  assert.equal(verifyBinding(descriptor, '/example/job.plist', '/example/release/server/index.js', ['456']), false);
  assert.equal(verifyBinding(descriptor, '/example/other.plist', '/example/release/server/index.js', ['123']), false);
  assert.equal(verifyBinding(descriptor + 'pid = 456\n', '/example/job.plist', '/example/release/server/index.js', ['123']), false);
});

test('post-install verdict fails closed on each required live readback', () => {
  const { assessPost } = require('./desktop-probe.cjs');
  const baseline = { live: true, web: 'a'.repeat(64), daemon: 'b'.repeat(64) };
  const sample = { baseline, current: { ...baseline }, release: 'c'.repeat(40),
    health: { release_sha: 'c'.repeat(40), min_protocol_version: 2, max_protocol_version: 2 },
    range: { min: 2, max: 2 }, runtimeMatches: true, snapshotConnected: true, binding: true,
    authorized: true, unauthorizedRejected: true, wrongOriginRejected: true, assets: true, data: [true] };
  assert.equal(assessPost(sample).ok, true);
  for (const key of ['runtimeMatches', 'snapshotConnected', 'binding', 'authorized', 'unauthorizedRejected', 'wrongOriginRejected', 'assets']) {
    assert.equal(assessPost({ ...sample, [key]: false }).ok, false, key);
  }
  assert.equal(assessPost({ ...sample, data: [] }).ok, false);
  assert.equal(assessPost({ ...sample, data: [true, false] }).ok, false);
  assert.equal(assessPost({ ...sample, health: { ...sample.health, max_protocol_version: 3 } }).ok, false);
  assert.equal(assessPost({ ...sample, current: { ...baseline, live: false } }).ok, false);
});

test('private dashboard sample is an allowlisted file with matching bytes', () => {
  const fs = require('node:fs');
  const path = require('node:path');
  const { findDashboardSample } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(__dirname, 'sample-'));
  try {
    fs.mkdirSync(path.join(root, 'v1', 'web'), { recursive: true });
    fs.writeFileSync(path.join(root, 'v1', 'catalog.json'), JSON.stringify({ expected: digest('sample') }));
    fs.writeFileSync(path.join(root, 'v1', 'web', 'sample.js'), 'sample');
    const allowlist = catalog => new Map([['web/sample.js', catalog.expected]]);
    const sample = findDashboardSample(root, allowlist);
    assert.equal(sample.sha256, digest('sample'));
    assert.equal(sample.route, '/dashboards/private/v1/web/sample.js');
    fs.writeFileSync(path.join(root, 'v1', 'web', 'sample.js'), 'changed');
    assert.equal(findDashboardSample(root, allowlist), null);
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('an unrelated or incomplete catalog does not hide a valid version', () => {
  const fs = require('node:fs'); const path = require('node:path');
  const { findDashboardSample } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(__dirname, 'sample-'));
  try {
    fs.mkdirSync(path.join(root, 'a-incomplete'));
    fs.mkdirSync(path.join(root, 'v1', 'web'), { recursive: true });
    fs.writeFileSync(path.join(root, 'v1', 'catalog.json'), JSON.stringify({ expected: digest('sample') }));
    fs.writeFileSync(path.join(root, 'v1', 'web', 'sample.js'), 'sample');
    assert.equal(findDashboardSample(root, c => new Map([['web/sample.js', c.expected]])).sha256, digest('sample'));
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('design digest requires an actual nonempty read-only catalog', () => {
  const { findDesignDigest } = require('./desktop-probe.cjs');
  const make = projects => ({ status: 200, body: Buffer.from(JSON.stringify({ projects })) });
  const expected = digest(JSON.stringify({ projects: [{ id: 'fixture' }] }));
  assert.equal(findDesignDigest(make([{ id: 'fixture' }])), expected);
  assert.equal(findDesignDigest(make([])), null);
  assert.equal(findDesignDigest({ status: 404, body: Buffer.from('{}') }), null);
});

test('current services require one unambiguous live process each', () => {
  const { serviceProcesses } = require('./desktop-probe.cjs');
  const rows = '123 node /example/release/server --profile demo\n456 python /example/services/chat-stream-v2/main.py --db fixture\n';
  const result = serviceProcesses(rows);
  assert.equal(result.web.pid, '123'); assert.equal(result.daemon.pid, '456');
  assert.equal(serviceProcesses(rows + '789 node /example/other/server --profile demo\n'), null);
  assert.equal(serviceProcesses('123 node /example/release/server --profile demo\n'), null);
});

test('the current web process has one unambiguous listener port', () => {
  const { listenerPort } = require('./desktop-probe.cjs');
  assert.equal(listenerPort('p123\nn127.0.0.1:34567\n'), 34567);
  assert.equal(listenerPort('p123\nn127.0.0.1:34567\nn[::1]:34567\n'), 34567);
  assert.equal(listenerPort('p123\nn127.0.0.1:34567\nn127.0.0.1:34568\n'), null);
  assert.equal(listenerPort('p123\n'), null);
  assert.equal(listenerPort('p123\nn127.0.0.1:34567\nnunparseable\n'), null);
});

test('daemon endpoint must be one of its parsed listeners', () => {
  const { listenerHasPort } = require('./desktop-probe.cjs');
  assert.equal(listenerHasPort('p123\nn127.0.0.1:34567\nn[::1]:34568\n', 34568), true);
  assert.equal(listenerHasPort('p123\nn127.0.0.1:34567\n', 34568), false);
  assert.equal(listenerHasPort('p123\nn127.0.0.1:34568\nninvalid\n', 34568), false);
});

test('current web origin requires one matching HTTPS publication', () => {
  const { currentOrigin } = require('./desktop-probe.cjs');
  const status = { TCP: { 443: { HTTPS: true } }, Web: { 'example.com:443': { Handlers: { '/': { Proxy: 'http://127.0.0.1:34567' } } } } };
  assert.equal(currentOrigin(status, 34567), 'https://example.com');
  assert.equal(currentOrigin(status, 34568), null);
  const ambiguous = { TCP: { 443: { HTTPS: true }, 444: { HTTPS: true } }, Web: { ...status.Web, 'other.example:444': { Handlers: { '/': { Proxy: 'http://127.0.0.1:34567' } } } } };
  assert.equal(currentOrigin(ambiguous, 34567), null);
});

test('before readback binds live services and emits only digests and verdicts', async () => {
  const { captureCurrent } = require('./desktop-probe.cjs');
  const rows = '123 node /example/release/server --profile demo\n456 python /example/services/chat-stream-v2/main.py --db fixture\n';
  const status = { TCP: { 443: { HTTPS: true } }, Web: { 'example.com:443': { Handlers: { '/': { Proxy: 'http://127.0.0.1:34567' } } } } };
  const io = { processes: () => rows, listeners: pid => pid === '123' ? 'p123\nn127.0.0.1:34567\n' : 'p456\nn127.0.0.1:23456\n',
    publications: () => status, health: async () => ({ ok: true, release_sha: 'a'.repeat(40), build_id: 'b'.repeat(16), min_protocol_version: 2, max_protocol_version: 2 }),
    snapshot: async () => ({ connected: true, runtime_sha: 'c'.repeat(40) }) };
  const current = await captureCurrent(io, 'ws://127.0.0.1:23456');
  assert.equal(current.live, true); assert.match(current.web, /^[a-f0-9]{64}$/); assert.match(current.daemon, /^[a-f0-9]{64}$/);
  assert.equal(JSON.stringify(current).includes('example'), false);
  await assert.rejects(() => captureCurrent({ ...io, snapshot: async () => ({ connected: false }) }, 'ws://127.0.0.1:23456'));
  await assert.rejects(() => captureCurrent(io, 'ws://127.0.0.1:23457'));
});

test('desktop preimage refuses any unowned service or publication', async () => {
  const fs = require('node:fs'); const path = require('node:path');
  const { desktopPreimage } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(__dirname, 'preimage-'));
  try {
    const configPath = path.join(root, 'private.json');
    const config = { release_root: path.join(root, 'releases'), plist: path.join(root, 'desktop.plist'),
      label: 'example.desktop', bind: '127.0.0.1', port: 34567, https_port: 12345, origin: 'https://example.com:12345' };
    fs.writeFileSync(configPath, JSON.stringify(config), { mode: 0o600 });
    const io = { job: () => null, targetListeners: () => [], publications: () => ({ TCP: {}, Web: {} }) };
    assert.match(await desktopPreimage(io, config, configPath), /^[a-f0-9]{64}$/);
    await assert.rejects(() => desktopPreimage({ ...io, targetListeners: () => ['1'] }, config, configPath));
    await assert.rejects(() => desktopPreimage({ ...io, publications: () => ({ TCP: { 12345: { HTTPS: true } }, Web: {} }) }, config, configPath));
    fs.writeFileSync(config.plist, 'foreign');
    await assert.rejects(() => desktopPreimage(io, config, configPath));
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('configuration fingerprint matches the release command across Unicode and key order', () => {
  const { configFingerprint } = require('./desktop-probe.cjs');
  assert.equal(configFingerprint({ z: [1, true, null], a: 'héllo', child: { b: 2, a: 'x' } }), 'd87aaaeaf39013cccefd4094d3312697b7f426eb25cbe5c41db82afc2d4d3812');
});

test('owned desktop preimage binds state, plist, mapping and listener', async () => {
  const fs = require('node:fs'); const path = require('node:path');
  const { desktopPreimage, configFingerprint } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(__dirname, 'owned-'));
  try {
    const sha = 'a'.repeat(40), configPath = path.join(root, 'private.json');
    const config = { release_root: path.join(root, 'releases'), plist: path.join(root, 'desktop.plist'), profile: path.join(root, 'profile.js'),
      label: 'example.desktop', bind: '127.0.0.1', port: 34567, https_port: 12345, origin: 'https://example.com:12345' };
    fs.writeFileSync(configPath, JSON.stringify(config), { mode: 0o600 });
    fs.writeFileSync(config.profile, 'profile', { mode: 0o600 });
    const release = path.join(config.release_root, sha); fs.mkdirSync(path.join(release, 'app/server'), { recursive: true });
    fs.writeFileSync(config.plist, 'owned plist', { mode: 0o600 });
    const state = { phase: 'active', sha, config_sha256: configFingerprint(config), root_inode: String(fs.statSync(config.release_root, { bigint: true }).ino),
      release_inode: String(fs.statSync(release, { bigint: true }).ino), release_digest: 'b'.repeat(64), plist_sha256: digest('owned plist'), profile_sha256: digest('profile') };
    fs.writeFileSync(path.join(root, '.desktop-release-state.json'), JSON.stringify(state), { mode: 0o600 });
    const status = { TCP: { 12345: { HTTPS: true } }, Web: { 'example.com:12345': { Handlers: { '/': { Proxy: 'http://127.0.0.1:34567' } } } } };
    const job = `path = ${config.plist}\n${path.join(release, 'app/server/index.js')}\npid = 123\n`;
    const io = { job: () => job, targetListeners: () => ['123'], publications: () => status, treeDigest: () => 'b'.repeat(64) };
    assert.match(await desktopPreimage(io, config, configPath), /^[a-f0-9]{64}$/);
    await assert.rejects(() => desktopPreimage({ ...io, treeDigest: () => 'c'.repeat(64) }, config, configPath));
    fs.writeFileSync(config.profile, 'changed');
    await assert.rejects(() => desktopPreimage(io, config, configPath));
    fs.writeFileSync(config.profile, 'profile');
    fs.writeFileSync(config.plist, 'changed');
    await assert.rejects(() => desktopPreimage(io, config, configPath));
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('read-only release digest matches the release command', () => {
  const fs = require('node:fs'); const path = require('node:path'); const cp = require('node:child_process');
  const { releaseTreeDigest } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(__dirname, 'tree-'));
  try {
    fs.mkdirSync(path.join(root, 'sub')); fs.writeFileSync(path.join(root, 'file'), 'fixture');
    fs.writeFileSync(path.join(root, 'sub', 'other'), 'other'); fs.symlinkSync('../file', path.join(root, 'sub', 'link'));
    fs.writeFileSync(path.join(root, 'é'), 'unicode'); fs.writeFileSync(path.join(root, '😀'), 'astral');
    fs.linkSync(path.join(root, 'file'), path.join(root, 'hardlink'));
    fs.symlinkSync('sub', path.join(root, 'alias'), 'dir');
    fs.chmodSync(path.join(root, 'file'), 0o444); fs.chmodSync(path.join(root, 'sub'), 0o555);
    const script = 'import importlib.util,sys; sys.dont_write_bytecode=True; s=importlib.util.spec_from_file_location("release_test",sys.argv[1]); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); print(m.release_digest(sys.argv[2]))';
    const expected = cp.execFileSync('python3', ['-c', script, path.join(__dirname, 'desktop-release.py'), root], { encoding: 'utf8' }).trim();
    assert.equal(releaseTreeDigest(root), expected);
  } finally { fs.chmodSync(path.join(root, 'sub'), 0o700); fs.rmSync(root, { recursive: true, force: true }); }
});

test('release digest rejects an external hardlink', () => {
  const fs = require('node:fs'); const path = require('node:path');
  const { releaseTreeDigest } = require('./desktop-probe.cjs');
  const parent = fs.mkdtempSync(path.join(__dirname, 'tree-'));
  try {
    fs.mkdirSync(path.join(parent, 'root')); fs.writeFileSync(path.join(parent, 'outside'), 'fixture');
    fs.linkSync(path.join(parent, 'outside'), path.join(parent, 'root', 'link'));
    assert.throws(() => releaseTreeDigest(path.join(parent, 'root')));
  } finally { fs.rmSync(parent, { recursive: true, force: true }); }
});

test('release digest rejects an escaping symlink', () => {
  const fs = require('node:fs'); const path = require('node:path');
  const { releaseTreeDigest } = require('./desktop-probe.cjs');
  const parent = fs.mkdtempSync(path.join(__dirname, 'tree-'));
  try {
    fs.mkdirSync(path.join(parent, 'root')); fs.writeFileSync(path.join(parent, 'outside'), 'fixture');
    fs.symlinkSync('../outside', path.join(parent, 'root', 'link'));
    assert.throws(() => releaseTreeDigest(path.join(parent, 'root')));
  } finally { fs.rmSync(parent, { recursive: true, force: true }); }
});

test('built client range rejects missing, invalid or mismatched metadata', () => {
  const fs = require('node:fs'); const os = require('node:os'); const path = require('node:path');
  const { bridgeRange } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'desktop-range-'));
  try {
    const dist = path.join(root, 'renderer/dist/web'); fs.mkdirSync(dist, { recursive: true });
    const file = path.join(dist, 'build-commit.json'), bridge = { init() {} }, sha = 'a'.repeat(40);
    const metadata = { schema_version: 1, build_commit: sha, min_protocol_version: 2, max_protocol_version: 2 };
    const check = value => { fs.writeFileSync(file, JSON.stringify(value)); return bridgeRange(bridge, root, sha); };
    assert.deepEqual(check(metadata), { min: 2, max: 2 });
    assert.equal(check({ ...metadata, min_protocol_version: 3 }), null);
    assert.equal(check({ ...metadata, max_protocol_version: '2' }), null);
    assert.equal(check({ ...metadata, build_commit: 'b'.repeat(40) }), null);
    fs.unlinkSync(file); assert.equal(bridgeRange(bridge, root, sha), null);
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('private probe inputs require private data-only profile and permissions', () => {
  const fs = require('node:fs'); const path = require('node:path');
  const { loadPrivateInputs } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(__dirname, 'private-'));
  try {
    const profile = path.join(root, 'profile.js'), config = path.join(root, 'config.json');
    fs.writeFileSync(profile, 'module.exports = {"chatStream":{"url":"ws://127.0.0.1:1234"}};\n', { mode: 0o600 });
    fs.writeFileSync(config, JSON.stringify({ profile }), { mode: 0o600 });
    assert.equal(loadPrivateInputs(config).profile.chatStream.url, 'ws://127.0.0.1:1234');
    fs.writeFileSync(profile, 'module.exports = require("unexpected");\n');
    assert.throws(() => loadPrivateInputs(config));
    fs.chmodSync(config, 0o644);
    assert.throws(() => loadPrivateInputs(config));
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('probe failure reports only a named verdict without private input paths', () => {
  const cp = require('node:child_process'); const path = require('node:path');
  const missing = path.join(__dirname, 'missing-private-config');
  const child = cp.spawnSync(process.execPath, [path.join(__dirname, 'desktop-probe.cjs'), 'before', missing], { encoding: 'utf8' });
  assert.notEqual(child.status, 0);
  assert.deepEqual(JSON.parse(child.stdout), { ok: false, verdicts: { inputs: false } });
  assert.equal(child.stdout.includes(missing), false); assert.equal(child.stderr.includes(missing), false);
});

test('post readback checks every surface without exposing paths or data', async () => {
  const fs = require('node:fs'); const path = require('node:path');
  const { runProbe, captureCurrent, configFingerprint, expectedPublicConfig } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(__dirname, 'post-'));
  try {
    const sha = 'a'.repeat(40), runtime = 'c'.repeat(40), configPath = path.join(root, 'private.json'), profilePath = path.join(root, 'profile.js');
    const config = { profile: profilePath, release_root: path.join(root, 'releases'), plist: path.join(root, 'desktop.plist'),
      label: 'example.desktop', bind: '127.0.0.1', port: 45678, https_port: 12345, origin: 'https://other.example:12345', identity: 'tailscale' };
    const catalogRoot = path.join(root, 'catalog'), designRoot = path.join(root, 'design');
    const profile = { chatStream: { url: 'ws://127.0.0.1:23456' }, dashboards: { catalogRoot, designLibraryRoot: designRoot } };
    fs.writeFileSync(configPath, JSON.stringify(config), { mode: 0o600 });
    fs.writeFileSync(profilePath, 'module.exports = ' + JSON.stringify(profile) + ';\n', { mode: 0o600 });
    fs.mkdirSync(path.join(catalogRoot, 'v1', 'web'), { recursive: true }); fs.mkdirSync(designRoot);
    fs.writeFileSync(path.join(catalogRoot, 'v1', 'catalog.json'), JSON.stringify({ expected: digest('sample') }));
    fs.writeFileSync(path.join(catalogRoot, 'v1', 'web', 'sample.js'), 'sample');
    const release = path.join(config.release_root, sha), app = path.join(release, 'app');
    for (const dir of ['main', 'server', 'config', 'renderer/dist/web/next']) fs.mkdirSync(path.join(app, dir), { recursive: true });
    fs.writeFileSync(path.join(app, 'main/chat_stream_client.js'), 'module.exports={init(){}};');
    fs.writeFileSync(path.join(app, 'renderer/dist/web/build-commit.json'), JSON.stringify({ schema_version: 1, build_commit: sha, min_protocol_version: 2, max_protocol_version: 2 }));
    fs.writeFileSync(path.join(app, 'server/private_dashboards.js'), 'module.exports={catalogAllowlist:c=>new Map([["web/sample.js",c.expected]])};');
    fs.writeFileSync(path.join(app, 'server/designs.js'), 'module.exports={createDesignRoutes:()=>({handle:(q,r)=>r.writeHead(200).end(Buffer.from(JSON.stringify({projects:[{id:"fixture"}]})))})};');
    fs.writeFileSync(path.join(app, 'config/pentacle-daemon-pin.json'), JSON.stringify({ repository: 'HJK6/pentacle', commit: runtime }));
    const entry = '<head><!--PENTACLE_CONFIG--></head>', publicConfig = expectedPublicConfig({config: profile, warnings: []}, {build_id: 'b'.repeat(16)}, require('node:os').hostname(), process.platform);
    const served = entry.replace('<!--PENTACLE_CONFIG-->', `<script>window.__PENTACLE_CONFIG__=${JSON.stringify(publicConfig)};</script>`);
    fs.writeFileSync(path.join(app, 'renderer/dist/web/next/index.html'), entry);
    const designEmbed = '<main>design fixture</main>', forgeEmbed = '<main>forge fixture</main>';
    fs.writeFileSync(path.join(release, 'asset-manifest.json'), JSON.stringify({
      'next/index.html': digest(entry), 'next/design-embed.html': digest(designEmbed), 'next/forge-embed.html': digest(forgeEmbed),
    }));
    fs.writeFileSync(config.plist, 'owned plist', { mode: 0o600 });
    const state = { phase: 'active', sha, config_sha256: configFingerprint(config), root_inode: String(fs.statSync(config.release_root, { bigint: true }).ino),
      release_inode: String(fs.statSync(release, { bigint: true }).ino), release_digest: 'b'.repeat(64), plist_sha256: digest('owned plist'), profile_sha256: digest(fs.readFileSync(profilePath)) };
    fs.writeFileSync(path.join(root, '.desktop-release-state.json'), JSON.stringify(state), { mode: 0o600 });
    const status = { TCP: { 443: { HTTPS: true }, 12345: { HTTPS: true } }, Web: {
      'example.com:443': { Handlers: { '/': { Proxy: 'http://127.0.0.1:34567' } } },
      'other.example:12345': { Handlers: { '/': { Proxy: 'http://127.0.0.1:45678' } } } } };
    const rows = '123 node /example/release/server --profile demo\n456 python /example/services/chat-stream-v2/main.py --db fixture\n';
    const job = `path = ${config.plist}\n${path.join(app, 'server/index.js')}\npid = 789\n`;
    const health = { ok: true, release_sha: sha, build_id: 'b'.repeat(16), min_protocol_version: 2, max_protocol_version: 2 };
    const io = { processes: () => rows, listeners: pid => pid === '123' ? 'p123\nn127.0.0.1:34567\n' : 'p456\nn127.0.0.1:23456\n',
      publications: () => status, health: async () => health, snapshot: async (_, wrong) => wrong ? true : { connected: true, runtime_sha: runtime, sessions: [] },
      job: () => job, targetListeners: () => ['789'], treeDigest: () => 'b'.repeat(64), unauthorized: async () => true, localConfig: () => ({config: profile, warnings: []}),
      get: async (_, route) => ({ status: ['/next/design-embed.html', '/next/forge-embed.html'].includes(route) ? 404 : 200,
        body: Buffer.from(route === '/api/config' ? JSON.stringify(publicConfig) : route === '/next/' ? served :
          route === '/next/embed/design' ? designEmbed : route === '/next/embed/forge' ? forgeEmbed :
          route === '/api/designs' ? JSON.stringify({ projects: [{ id: 'fixture' }] }) : 'sample') }) };
    const baseline = { ok: true, ...(await captureCurrent(io, profile.chatStream.url)), design_sha256: digest(JSON.stringify({ projects: [{ id: 'fixture' }] })), config_fingerprint: configFingerprint(config), desktop_preimage: digest(JSON.stringify([configFingerprint(config), 'absent'])) };
    const baselinePath = path.join(root, 'baseline.json'); fs.writeFileSync(baselinePath, JSON.stringify(baseline), { mode: 0o600 });
    const invalidBaseline = { ...baseline }; delete invalidBaseline.ok; fs.writeFileSync(baselinePath, JSON.stringify(invalidBaseline));
    await assert.rejects(() => runProbe(['after', configPath, baselinePath, sha], io), error => error.verdict === 'baseline');
    fs.writeFileSync(baselinePath, JSON.stringify(baseline));
    await assert.rejects(() => runProbe(['after', configPath, baselinePath, 'f'.repeat(40)], io), error => error.verdict === 'releaseIdentity');
    fs.writeFileSync(baselinePath, JSON.stringify({ ...baseline, desktop_preimage: 'f'.repeat(64) }));
    await assert.rejects(() => runProbe(['after', configPath, baselinePath, sha], io), error => error.verdict === 'baseline');
    fs.writeFileSync(baselinePath, JSON.stringify(baseline));
    const result = await runProbe(['after', configPath, baselinePath, sha], io);
    assert.equal(result.ok, true, 'asset probe must use the intended embed routes'); assert.equal(JSON.stringify(result).includes(root), false); assert.equal(JSON.stringify(result).includes('example'), false);
    fs.writeFileSync(baselinePath, JSON.stringify({ ...baseline, design_sha256: 'f'.repeat(64) }));
    const wrongDesign = await runProbe(['after', configPath, baselinePath, sha], io);
    assert.equal(wrongDesign.ok, false); assert.equal(wrongDesign.verdicts.privateData, false);
    fs.writeFileSync(baselinePath, JSON.stringify(baseline));
    const badHealth = await runProbe(['after', configPath, baselinePath, sha], { ...io, health: async origin => origin === config.origin ? { ...health, ok: false } : health });
    assert.equal(badHealth.ok, false); assert.equal(badHealth.verdicts.authorized, false);
    const denied = await runProbe(['after', configPath, baselinePath, sha], { ...io, unauthorized: async () => false });
    assert.equal(denied.ok, false); assert.equal(denied.verdicts.unauthorizedRejected, false);
    const wrongOrigin = await runProbe(['after', configPath, baselinePath, sha], { ...io, snapshot: async (origin, wrong) => wrong ? false : io.snapshot(origin, wrong) });
    assert.equal(wrongOrigin.ok, false); assert.equal(wrongOrigin.verdicts.wrongOriginRejected, false);
    const mismatchedRuntime = await runProbe(['after', configPath, baselinePath, sha], { ...io, snapshot: async (origin, wrong) => wrong ? true : origin === config.origin ? { connected: true, runtime_sha: 'e'.repeat(40), sessions: [] } : io.snapshot(origin) });
    assert.equal(mismatchedRuntime.verdicts.daemonIdentity, false, 'unrelated desktop snapshot must fail daemonIdentity'); assert.equal(mismatchedRuntime.ok, false);
    const wrongAsset = await runProbe(['after', configPath, baselinePath, sha], { ...io, get: async (origin, route) => route === '/next/' ? { status: 200, body: Buffer.from('wrong') } : io.get(origin, route) });
    assert.equal(wrongAsset.ok, false); assert.equal(wrongAsset.verdicts.assets, false);
    const wrongData = await runProbe(['after', configPath, baselinePath, sha], { ...io, get: async (origin, route) => route.startsWith('/dashboards/private/') ? { status: 200, body: Buffer.from('wrong') } : io.get(origin, route) });
    assert.equal(wrongData.ok, false); assert.equal(wrongData.verdicts.privateData, false);
    const changedCurrent = await runProbe(['after', configPath, baselinePath, sha], { ...io, health: async origin => origin === config.origin ? health : { ...health, build_id: 'd'.repeat(16) } });
    assert.equal(changedCurrent.ok, false); assert.equal(changedCurrent.verdicts.priorServicesUnchanged, false);
    await assert.rejects(() => runProbe(['after', configPath, baselinePath, sha], { ...io, targetListeners: () => ['999'] }), error => error.verdict === 'desktopPreimage');

    const servingIO = { ...io, snapshot: async (_origin, wrong) => wrong ? true :
      { connected: true, runtime_sha: 'd'.repeat(40), sessions: [] } };
    const servingBefore = { ...baseline, ...await captureCurrent(servingIO, profile.chatStream.url) };
    fs.writeFileSync(baselinePath, JSON.stringify(servingBefore));
    const servingAfter = await runProbe(['after', configPath, baselinePath, sha], servingIO);
    assert.notEqual(servingAfter.runtime_sha, runtime, 'fixture must exercise a runtime beyond the CI pin');
    assert.equal(servingAfter.daemon, servingBefore.daemon);
    assert.equal(servingAfter.verdicts.priorServicesUnchanged, true);
    assert.equal(servingAfter.verdicts.daemonIdentity, true,
      'connected desktop snapshot matching the unchanged serving daemon must pass daemonIdentity');
    const desktopSnapshot = value => ({ ...servingIO, snapshot: async (origin, wrong) => wrong ? true : origin === config.origin ? value : servingIO.snapshot(origin) });
    for (const [label, value] of [['unrelated', { connected: true, runtime_sha: 'e'.repeat(40), sessions: [] }],
      ['disconnected', { connected: false, runtime_sha: 'd'.repeat(40), sessions: [] }],
      ['malformed', { connected: true, runtime_sha: 'd'.repeat(40), sessions: {} }]]) {
      const rejected = await runProbe(['after', configPath, baselinePath, sha], desktopSnapshot(value));
      assert.equal(rejected.verdicts.daemonIdentity, false, label + ' desktop snapshot must fail daemonIdentity');
      assert.equal(rejected.ok, false);
    }
    const drifted = await runProbe(['after', configPath, baselinePath, sha], { ...servingIO,
      snapshot: async (_origin, wrong) => wrong ? true : { connected: true, runtime_sha: 'e'.repeat(40), sessions: [] } });
    assert.equal(drifted.verdicts.daemonIdentity, false, 'drifted serving runtime must fail daemonIdentity');

  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('dashboard discovery does not follow a catalog outside its root', () => {
  const fs = require('node:fs'); const path = require('node:path'); const { findDashboardSample } = require('./desktop-probe.cjs');
  const parent = fs.mkdtempSync(path.join(__dirname, 'outside-'));
  try {
    const root = path.join(parent, 'root'); fs.mkdirSync(path.join(root, 'v1', 'web'), { recursive: true });
    fs.writeFileSync(path.join(parent, 'outside.json'), JSON.stringify({ expected: digest('sample') }));
    fs.symlinkSync(path.join(parent, 'outside.json'), path.join(root, 'v1', 'catalog.json'));
    fs.writeFileSync(path.join(root, 'v1', 'web', 'sample.js'), 'sample');
    assert.equal(findDashboardSample(root, c => new Map([['web/sample.js', c.expected]])), null);
  } finally { fs.rmSync(parent, { recursive: true, force: true }); }
});

test('unauthorized identity check differs from its positive control only by login', () => {
  const { identityHeaders } = require('./desktop-probe.cjs');
  const pair = identityHeaders('owner@example.com', { Self: { TailscaleIPs: ['192.0.2.1'] } });
  assert.equal(pair.allowed['tailscale-user-login'], 'owner@example.com');
  assert.notEqual(pair.denied['tailscale-user-login'], pair.allowed['tailscale-user-login']);
  assert.equal(pair.allowed['x-forwarded-for'], pair.denied['x-forwarded-for']);
  assert.equal(pair.allowed['x-forwarded-proto'], 'https');
  assert.notEqual(identityHeaders('probe@example.com', { Self: { TailscaleIPs: ['192.0.2.1'] } }).denied['tailscale-user-login'], 'probe@example.com');
  assert.throws(() => identityHeaders('owner@example.com', { Self: { TailscaleIPs: [] } }));
});

test('identity controls reject absent identity and missing proxy provenance', async () => {
  const { checkUnauthorized } = require('./desktop-probe.cjs');
  const headers = { allowed: { 'tailscale-user-login': 'allowed', 'x-forwarded-proto': 'https' }, denied: { 'tailscale-user-login': 'denied', 'x-forwarded-proto': 'https' } };
  const requests = [];
  const status = async value => { requests.push(value); return value === headers.allowed ? 200 : 401; };
  assert.equal(await checkUnauthorized(status, headers), true);
  assert.deepEqual(requests, [headers.allowed, headers.denied, {}, { 'tailscale-user-login': 'allowed' }]);
  assert.equal(await checkUnauthorized(async value => Object.keys(value).length === 0 ? 200 : status(value), headers), false);
  assert.equal(await checkUnauthorized(async value => value['tailscale-user-login'] === 'allowed' && !value['x-forwarded-proto'] ? 200 : status(value), headers), false);
});

test('expected public config is derived locally and strips private inputs', () => {
  const { expectedPublicConfig } = require('./desktop-probe.cjs');
  const loaded = { config: { chatStream: { hosts: ['local'], token: 'private', tokenPath: '/private/token' }, mic: { startCommand: 'private', enabled: true }, dashboards: { catalogRoot: '/private/catalog', designLibraryRoot: '/private/design', id: 'fixture' } }, warnings: [] };
  const result = expectedPublicConfig(loaded, { build_id: 'a'.repeat(16) }, 'example-host', 'test-platform');
  assert.deepEqual(result.chatStream, { hosts: ['local'] });
  assert.deepEqual(result.mic, { enabled: true });
  assert.deepEqual(result.dashboards, { id: 'fixture' });
  assert.equal(result.buildId, 'a'.repeat(16));
  assert.equal(JSON.stringify(result).includes('/private/'), false);
});

test('continuity readback compares both existing service identities to the private before receipt', async () => {
  const fs = require('node:fs'); const os = require('node:os'); const path = require('node:path');
  const { runProbe, captureCurrent } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'desktop-continuity-'));
  try {
    const profilePath = path.join(root, 'profile.js'), configPath = path.join(root, 'config.json'), beforePath = path.join(root, 'before.json');
    fs.writeFileSync(profilePath, 'module.exports = {"chatStream":{"url":"ws://127.0.0.1:23456"}};\n', { mode: 0o600 });
    fs.writeFileSync(configPath, JSON.stringify({ identity: 'tailscale', profile: profilePath }), { mode: 0o600 });
    const rows = '123 node /example/release/server --profile demo\n456 python /example/services/chat-stream-v2/main.py --db fixture\n';
    const status = { TCP: { 443: { HTTPS: true } }, Web: { 'example.com:443': { Handlers: { '/': { Proxy: 'http://127.0.0.1:34567' } } } } };
    const io = { processes: () => rows, listeners: pid => pid === '123' ? 'p123\nn127.0.0.1:34567\n' : 'p456\nn127.0.0.1:23456\n',
      publications: () => status, health: async () => ({ ok: true, release_sha: 'a'.repeat(40), build_id: 'b'.repeat(16), min_protocol_version: 2, max_protocol_version: 2 }),
      snapshot: async () => ({ connected: true, runtime_sha: 'c'.repeat(40) }) };
    const before = { ok: true, ...(await captureCurrent(io, 'ws://127.0.0.1:23456')) };
    fs.writeFileSync(beforePath, JSON.stringify(before), { mode: 0o600 });
    assert.deepEqual(await runProbe(['continuity', configPath, beforePath], io), { ok: true, verdicts: { continuity: true } });
    const changed = { ...io, snapshot: async () => ({ connected: true, runtime_sha: 'd'.repeat(40) }) };
    assert.deepEqual(await runProbe(['continuity', configPath, beforePath], changed), { ok: false, verdicts: { continuity: false } });
    const missingDaemon = { ...io, processes: () => '123 node /example/release/server --profile demo\n' };
    assert.deepEqual(await runProbe(['continuity', configPath, beforePath], missingDaemon), { ok: false, verdicts: { continuity: false } });
    fs.unlinkSync(profilePath);
    await assert.rejects(() => runProbe(['continuity', configPath, beforePath], io));
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});


test('continuity command preserves nested stderr for the private transaction journal', () => {
  const fs = require('node:fs'); const os = require('node:os'); const path = require('node:path');
  const { createIO } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'desktop-stderr-')), oldPath = process.env.PATH;
  try {
    const command = path.join(root, 'ps');
    fs.writeFileSync(command, '#!/bin/sh\necho fixture-nested-stderr >&2\nexit 71\n', { mode: 0o700 });
    process.env.PATH = root;
    assert.throws(() => createIO({}).processes(), error => String(error.stderr || '').includes('fixture-nested-stderr'), 'nested-failure-stderr');
  } finally { process.env.PATH = oldPath; fs.rmSync(root, { recursive: true, force: true }); }
});

test('continuity forwards stderr from a successful nested command to its own stderr', () => {
  const child = require('node:child_process'); const fs = require('node:fs'); const os = require('node:os'); const path = require('node:path');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'desktop-stderr-ok-'));
  try {
    fs.writeFileSync(path.join(root, 'ps'), '#!/bin/sh\necho fixture-success-stderr >&2\necho fixture-success-stdout\nexit 0\n', { mode: 0o700 });
    const script = `const { createIO } = require(${JSON.stringify(path.join(__dirname, 'desktop-probe.cjs'))}); process.stdout.write(createIO({}, true).processes());`;
    const result = child.spawnSync(process.execPath, ['-e', script], { env: { ...process.env, PATH: root }, encoding: 'utf8' });
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stdout, /fixture-success-stdout/, 'nested-success-stdout');
    assert.match(result.stderr, /fixture-success-stderr/, 'nested-success-stderr');
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});

test('continuity separates observed loss of the existing services from observations that could not be obtained', async () => {
  const fs = require('node:fs'); const os = require('node:os'); const path = require('node:path');
  const { runProbe, captureCurrent } = require('./desktop-probe.cjs');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'desktop-loss-'));
  try {
    const profilePath = path.join(root, 'profile.js'), configPath = path.join(root, 'config.json'), beforePath = path.join(root, 'before.json');
    fs.writeFileSync(profilePath, 'module.exports = {"chatStream":{"url":"ws://127.0.0.1:23456"}};\n', { mode: 0o600 });
    fs.writeFileSync(configPath, JSON.stringify({ identity: 'tailscale', profile: profilePath }), { mode: 0o600 });
    const rows = '123 node /example/release/server --profile demo\n456 python /example/services/chat-stream-v2/main.py --db fixture\n';
    const status = { TCP: { 443: { HTTPS: true } }, Web: { 'example.com:443': { Handlers: { '/': { Proxy: 'http://127.0.0.1:34567' } } } } };
    const io = { processes: () => rows, listeners: pid => pid === '123' ? 'p123\nn127.0.0.1:34567\n' : 'p456\nn127.0.0.1:23456\n',
      publications: () => status, health: async () => ({ ok: true, release_sha: 'a'.repeat(40), build_id: 'b'.repeat(16), min_protocol_version: 2, max_protocol_version: 2 }),
      snapshot: async () => ({ connected: true, runtime_sha: 'c'.repeat(40) }) };
    fs.writeFileSync(beforePath, JSON.stringify({ ok: true, ...(await captureCurrent(io, 'ws://127.0.0.1:23456')) }), { mode: 0o600 });
    const run = changed => runProbe(['continuity', configPath, beforePath], { ...io, ...changed }).catch(error => ({ threw: error.verdict || String(error.message) }));
    assert.deepEqual(await run({}), { ok: true, verdicts: { continuity: true } }, 'loss-control-pass');
    assert.deepEqual(await run({ snapshot: async () => ({ connected: false, runtime_sha: 'c'.repeat(40) }) }),
      { ok: false, verdicts: { continuity: false, daemonConnected: false } }, 'loss-disconnected');
    assert.deepEqual(await run({ publications: () => ({ TCP: {}, Web: {} }) }),
      { ok: false, verdicts: { continuity: false, publication: false } }, 'loss-empty-tables');
    for (const [name, changed] of [['snapshot-throws', { snapshot: async () => { throw new Error('socket failed'); } }],
      ['snapshot-without-state', { snapshot: async () => ({}) }], ['publications-throws', { publications: () => { throw new Error('unavailable'); } }],
      ['publications-malformed', { publications: () => ({}) }]]) {
      assert.deepEqual(await run(changed), { threw: 'priorServices' }, 'unobtainable-' + name);
    }
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});
