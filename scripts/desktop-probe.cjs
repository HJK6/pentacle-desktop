#!/usr/bin/env node
'use strict';
// Read-only before and after checks; deployment proof is recorded by the caller.
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const digest = value => crypto.createHash('sha256').update(value).digest('hex');

async function verifyAssets(fetchBytes, manifest, entryBytes, config) {
  const entry = 'next/index.html';
  if (!Object.keys(manifest).length || digest(entryBytes) !== manifest[entry]) return false;
  if (entryBytes.toString().split('<!--PENTACLE_CONFIG-->').length !== 2) return false;
  const substituted = Buffer.from(entryBytes.toString().replace(
    '<!--PENTACLE_CONFIG-->',
    `<script>window.__PENTACLE_CONFIG__=${JSON.stringify(config).replace(/</g, '\\u003c')};</script>`,
  ));
  for (const [name, expected] of Object.entries(manifest)) {
    if (!name || name.startsWith('/') || name.split('/').some(part => !/^[A-Za-z0-9._-]+$/.test(part) || part === '.' || part === '..')) return false;
    const bytes = await fetchBytes(name);
    if (!Buffer.isBuffer(bytes)) return false;
    if (digest(bytes) !== (name === entry ? digest(substituted) : expected)) return false;
  }
  return true;
}
function compareBaseline(before, after) {
  return before?.live === true && after?.live === true &&
    ['web', 'daemon'].every(key => /^[a-f0-9]{64}$/.test(before[key] || '') && before[key] === after[key]);
}
function verifyBinding(descriptor, plist, executable, listeners) {
  const lines = descriptor.split('\n').map(line => line.trim());
  const pids = lines.filter(line => /^pid = [1-9][0-9]*$/.test(line)).map(line => line.slice(6));
  return lines.includes('path = ' + plist) && lines.includes(executable) && pids.length === 1 &&
    listeners.length > 0 && listeners.every(pid => pid === pids[0]);
}
function expectedPublicConfig(loaded, health, hostname, platform) {
  const config = loaded.config;
  const { token, tokenPath, ...chatStream } = config.chatStream || {};
  const { startCommand, ...mic } = config.mic || {};
  const { catalogRoot, designLibraryRoot, ...dashboards } = config.dashboards || {};
  return { ...config, mic, chatStream, ...(config.dashboards ? { dashboards } : {}),
    hostIds: config.chatStream?.hosts || ['local'], platform, hostname, isClient: Boolean(config.remote),
    configError: null, configWarnings: loaded.warnings || [], buildId: health.build_id, hostedDashboardAuthMode: 'identity' };
}
function assessPost(input) {
  const range = input.range || {};
  const health = input.health || {};
  const verdicts = {
    priorServicesUnchanged: compareBaseline(input.baseline, input.current),
    releaseIdentity: /^[a-f0-9]{40}$/.test(input.release || '') && health.release_sha === input.release,
    clientRange: Number.isInteger(range.min) && Number.isInteger(range.max) && range.min > 0 && range.min <= range.max &&
      health.min_protocol_version === range.min && health.max_protocol_version === range.max,
    daemonIdentity: input.runtimeMatches === true && input.snapshotConnected === true,
    processBinding: input.binding === true,
    authorized: input.authorized === true,
    unauthorizedRejected: input.unauthorizedRejected === true,
    wrongOriginRejected: input.wrongOriginRejected === true,
    assets: input.assets === true,
    privateData: Array.isArray(input.data) && input.data.length > 0 && input.data.every(value => value === true),
  };
  return { ok: Object.values(verdicts).every(Boolean), verdicts };
}
function findDashboardSample(root, allowlist) {
  try {
    const realRoot = fs.realpathSync(root);
    for (const version of fs.readdirSync(realRoot).sort()) {
      if (!/^[0-9A-Za-z.+-]{1,64}$/.test(version) || /^\.+$/.test(version)) continue;
      try {
        const directory = fs.realpathSync(path.join(realRoot, version));
        if (path.dirname(directory) !== realRoot) continue;
        const catalogPath = path.join(directory, 'catalog.json'), catalogInfo = fs.lstatSync(catalogPath);
        if (catalogInfo.isSymbolicLink() || !catalogInfo.isFile() || catalogInfo.size > 1024 * 1024) continue;
        const fd = fs.openSync(catalogPath, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW || 0));
        let raw;
        try {
          const opened = fs.fstatSync(fd);
          if (!opened.isFile() || opened.dev !== catalogInfo.dev || opened.ino !== catalogInfo.ino) continue;
          raw = fs.readFileSync(fd);
        } finally { fs.closeSync(fd); }
        const entries = allowlist(JSON.parse(raw.toString()), version);
        if (!(entries instanceof Map)) continue;
        for (const [file, expected] of entries) {
          if (!/^web\/[a-z0-9][a-z0-9._-]{0,80}\.(js|css)$/.test(file) || !/^[a-f0-9]{64}$/.test(expected)) continue;
          try {
            const real = fs.realpathSync(path.join(directory, file));
            if (!real.startsWith(directory + path.sep)) continue;
            const data = fs.readFileSync(real);
            if (digest(data) === expected) return { route: `/dashboards/private/${version}/${file}`, sha256: expected };
          } catch (_) { /* A missing candidate cannot prove content. */ }
        }
      } catch (_) { /* Ignore incomplete versions. */ }
    }
  } catch (_) { /* An unreadable root cannot prove content. */ }
  return null;
}
function findDesignDigest(response) {
  try {
    if (response?.status !== 200 || !Buffer.isBuffer(response.body)) return null;
    const data = JSON.parse(response.body.toString());
    return Array.isArray(data.projects) && data.projects.length ? digest(response.body) : null;
  } catch (_) { return null; }
}
function serviceProcesses(output) {
  const rows = output.split('\n').map(line => /^\s*([1-9][0-9]*)\s+(.+)$/.exec(line))
    .filter(Boolean).map(match => ({ pid: match[1], command: match[2] }));
  const web = rows.filter(row => /\/server(?:\/index\.js)?(?:\s|$)/.test(row.command) && row.command.includes('--profile'));
  const daemon = rows.filter(row => /chat-stream-v2\/main\.py(?:\s|$)/.test(row.command));
  return web.length === 1 && daemon.length === 1 ? { web: web[0], daemon: daemon[0] } : null;
}
function listenerPort(output) {
  const names = output.split('\n').filter(line => line.startsWith('n'));
  if (!names.length) return null;
  const values = names.map(line => /:([0-9]{1,5})$/.exec(line)?.[1]);
  if (values.some(value => !value)) return null;
  const ports = new Set(values.map(Number));
  return ports.size === 1 && [...ports][0] > 0 && [...ports][0] <= 65535 ? [...ports][0] : null;
}
function listenerHasPort(output, port) {
  const names = output.split('\n').filter(line => line.startsWith('n'));
  if (!names.length || !Number.isInteger(port) || port < 1 || port > 65535) return false;
  const values = names.map(line => /:([0-9]{1,5})$/.exec(line)?.[1]);
  return values.every(Boolean) && values.some(value => Number(value) === port);
}
function currentOrigin(status, port) {
  if (!Number.isInteger(port) || !status || typeof status.Web !== 'object' || typeof status.TCP !== 'object') return null;
  const candidates = Object.entries(status.Web).filter(([, web]) =>
    Object.values(web.Handlers || {}).some(handler => handler.Proxy === `http://127.0.0.1:${port}`));
  if (candidates.length !== 1) return null;
  try {
    const url = new URL(`https://${candidates[0][0]}`);
    const publicPort = url.port || '443';
    return status.TCP[publicPort]?.HTTPS === true && url.pathname === '/' && !url.username && !url.password && !url.search && !url.hash ? url.origin : null;
  } catch (_) { return null; }
}
class ObservedContinuityFailure extends Error {
  constructor(message, check) { super(message); this.check = check; }
}
function publicationsEmpty(status) {
  return Boolean(status?.TCP && typeof status.TCP === 'object' && status.Web && typeof status.Web === 'object' &&
    !Object.keys(status.TCP).length && !Object.keys(status.Web).length);
}
async function captureCurrent(io, daemonUrl, includeDesign = false) {
  const services = serviceProcesses(await io.processes());
  if (!services) throw new ObservedContinuityFailure('current service identity unavailable');
  const webPort = listenerPort(await io.listeners(services.web.pid));
  const parsed = new URL(daemonUrl);
  if (!['ws:', 'wss:'].includes(parsed.protocol)) throw new Error('daemon identity unavailable');
  const daemonPort = Number(parsed.port || (parsed.protocol === 'wss:' ? 443 : 80));
  if (!webPort || !listenerHasPort(await io.listeners(services.daemon.pid), daemonPort)) throw new Error('current service listener unavailable');
  const publications = await io.publications();
  if (publicationsEmpty(publications)) throw new ObservedContinuityFailure('current service publication absent', 'publication');
  const origin = currentOrigin(publications, webPort);
  if (!origin) throw new Error('current service publication unavailable');
  const health = await io.health(origin);
  const snapshot = await io.snapshot(origin);
  if (snapshot?.connected === false) throw new ObservedContinuityFailure('current daemon disconnected', 'daemonConnected');
  if (health?.ok !== true || !/^[a-f0-9]{40}$/.test(health.release_sha || '') ||
      !/^[a-f0-9]{16,64}$/.test(health.build_id || '') || !Number.isInteger(health.min_protocol_version) ||
      !Number.isInteger(health.max_protocol_version) || snapshot?.connected !== true ||
      !/^[a-f0-9]{40}$/.test(snapshot.runtime_sha || '')) throw new Error('current service liveness unavailable');
  const design_sha256 = includeDesign ? findDesignDigest(await io.get(origin, '/api/designs')) : null;
  if (includeDesign && !design_sha256) throw new Error('current design unavailable');
  return { live: true, ...(includeDesign ? { design_sha256 } : {}),
    web: digest(JSON.stringify([services.web.pid, services.web.command, health.release_sha, health.build_id, health.min_protocol_version, health.max_protocol_version])),
    daemon: digest(JSON.stringify([services.daemon.pid, services.daemon.command, snapshot.runtime_sha])),
    runtime_sha: snapshot.runtime_sha };
}
function identityHeaders(allowedLogin, status) {
  const net = require('node:net');
  if (typeof allowedLogin !== 'string' || !allowedLogin || !Array.isArray(status?.Self?.TailscaleIPs)) throw new Error('identity check unavailable');
  const address = status.Self.TailscaleIPs.find(value => net.isIPv4(value));
  if (!address) throw new Error('identity check unavailable');
  const deniedLogin = allowedLogin === 'probe@example.com' ? 'other@example.com' : 'probe@example.com';
  const common = { 'x-forwarded-proto': 'https', 'x-forwarded-for': address };
  return { allowed: { ...common, 'tailscale-user-login': allowedLogin }, denied: { ...common, 'tailscale-user-login': deniedLogin } };
}
async function checkUnauthorized(requestStatus, headers) {
  return await requestStatus(headers.allowed) === 200 && await requestStatus(headers.denied) === 401 &&
    await requestStatus({}) === 401 &&
    await requestStatus({ 'tailscale-user-login': headers.allowed['tailscale-user-login'] }) === 401;
}
function createIO(config, forwardStderr = false) {
  const child = require('node:child_process');
  const https = require('node:https');
  const http = require('node:http');
  function command(program, args) {
    return child.execFileSync(program, args, { encoding: 'utf8', timeout: 15000, stdio: ['ignore', 'pipe', forwardStderr ? 'inherit' : 'pipe'] });
  }
  function get(origin, route) {
    return new Promise((resolve, reject) => {
      const target = new URL(route, origin);
      if (target.origin !== new URL(origin).origin || target.protocol !== 'https:') return reject(new Error('request target refused'));
      const request = https.get(target, { timeout: 15000 }, response => {
        const chunks = []; let size = 0;
        response.on('data', chunk => { size += chunk.length; if (size > 64 * 1024 * 1024) response.destroy(); else chunks.push(chunk); });
        response.on('end', () => resolve({ status: response.statusCode, body: Buffer.concat(chunks) }));
        response.on('error', () => reject(new Error('request failed')));
      });
      request.on('timeout', () => request.destroy());
      request.on('error', () => reject(new Error('request failed')));
    });
  }
  function snapshot(origin, wrongOrigin = false) {
    const { WebSocket } = require('ws');
    return new Promise((resolve, reject) => {
      const target = new URL('/cc', origin); target.protocol = 'wss:';
      const socket = new WebSocket(target, { origin: wrongOrigin ? 'https://example.com' : new URL(origin).origin });
      let settled = false;
      const finish = (error, value) => {
        if (settled) return;
        settled = true; clearTimeout(timer);
        if (socket.readyState === WebSocket.OPEN) socket.close(); else socket.terminate();
        if (error) reject(error); else resolve(value);
      };
      const timer = setTimeout(() => finish(new Error('socket timeout')), 15000);
      socket.once('unexpected-response', (_, response) => {
        const status = response.statusCode; response.resume();
        if (wrongOrigin && status === 403) finish(null, true); else finish(new Error('socket refused'));
      });
      socket.once('open', () => {
        if (wrongOrigin) return finish(new Error('wrong origin accepted'));
        socket.send(JSON.stringify({ id: 1, method: 'chat-stream:get-state', args: [] }));
      });
      socket.on('message', raw => {
        try {
          const frame = JSON.parse(raw.toString());
          if (frame.id !== 1) return;
          if (!frame.ok) return finish(new Error('snapshot refused'));
          finish(null, frame.result);
        } catch (_) { finish(new Error('invalid snapshot')); }
      });
      socket.once('error', () => finish(new Error('socket failed')));
    });
  }
  return {
    processes: () => command('ps', ['-Ao', 'pid=,command=']),
    listeners: pid => command(config.lsof, ['-nP', '-a', '-p', pid, '-iTCP', '-sTCP:LISTEN', '-F', 'n']),
    publications: () => JSON.parse(command(config.tailscale, ['serve', 'status', '--json'])),
    health: async origin => { const response = await get(origin, '/api/health'); if (response.status !== 200) throw new Error('health unavailable'); return JSON.parse(response.body); },
    snapshot, get,
    unauthorized: async () => {
      if (!['127.0.0.1', '::1'].includes(config.bind) || !Number.isInteger(config.port) || config.port < 1 || config.port > 65535)
        throw new Error('unauthorized check unavailable');
      const headers = identityHeaders(config.allowed_login, JSON.parse(command(config.tailscale, ['status', '--json'])));
      const requestStatus = values => new Promise((resolve, reject) => {
        const request = http.get({ host: config.bind, port: config.port, path: '/api/health', timeout: 15000, headers: values }, response => {
          response.resume(); resolve(response.statusCode);
        });
        request.on('timeout', () => request.destroy());
        request.on('error', () => reject(new Error('unauthorized check unavailable')));
      });
      return checkUnauthorized(requestStatus, headers);
    },
    job: () => {
      const result = child.spawnSync(config.launchctl, ['print', `gui/${process.getuid()}/${config.label}`], { encoding: 'utf8', timeout: 15000 });
      if (result.status === 113) return null;
      if (result.error || result.status !== 0) throw new Error('job unavailable');
      return result.stdout;
    },
    treeDigest: release => releaseTreeDigest(release),
    targetListeners: () => {
      const result = child.spawnSync(config.lsof, ['-nP', `-iTCP:${config.port}`, '-sTCP:LISTEN', '-t'], { encoding: 'utf8', timeout: 15000 });
      if (result.status === 1 && !result.stdout.trim()) return [];
      if (result.error || result.status !== 0) throw new Error('listener unavailable');
      return result.stdout.trim().split(/\s+/);
    },
  };
}
function sortedValue(value) {
  if (Array.isArray(value)) return value.map(sortedValue);
  if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(key => [key, sortedValue(value[key])]));
  return value;
}
function configFingerprint(config) {
  const json = JSON.stringify(sortedValue(config)).replace(/[\u007f-\uffff]/g, c => `\\u${c.charCodeAt(0).toString(16).padStart(4, '0')}`);
  return digest(json);
}
function pathEntry(target) {
  try { return fs.lstatSync(target, { bigint: true }); }
  catch (error) { if (error.code === 'ENOENT') return null; throw error; }
}
function publicationOwned(config, status) {
  if (!status || typeof status.TCP !== 'object' || typeof status.Web !== 'object') throw new Error('publication unavailable');
  const port = String(config.https_port), origin = new URL(config.origin);
  const authority = origin.port ? origin.host : origin.host + ':443';
  const matches = Object.entries(status.Web).filter(([key]) => key === authority || key.endsWith(':' + port));
  const present = Object.hasOwn(status.TCP, port);
  if (!present) {
    if (matches.length) throw new Error('publication inconsistent');
    return false;
  }
  let bind = config.bind; if (bind.includes(':')) bind = `[${bind}]`;
  const target = `http://${bind}:${config.port}`;
  const entry = matches[0];
  if (JSON.stringify(status.TCP[port]) !== JSON.stringify({ HTTPS: true }) || matches.length !== 1 || entry[0] !== authority ||
      JSON.stringify(entry[1]) !== JSON.stringify({ Handlers: { '/': { Proxy: target } } })) throw new Error('publication ownership unavailable');
  return true;
}
async function desktopPreimage(io, config, configPath) {
  const statePath = path.join(path.dirname(configPath), '.desktop-release-state.json');
  const stateInfo = pathEntry(statePath), plistInfo = pathEntry(config.plist), rootInfo = pathEntry(config.release_root);
  const status = await io.publications(), job = await io.job(), listeners = await io.targetListeners();
  if (!Array.isArray(listeners) || listeners.some(pid => !/^[1-9][0-9]*$/.test(pid))) throw new Error('listener unavailable');
  let mapping;
  try { mapping = publicationOwned(config, status); } catch (_) { throw new Error('desktop ownership unavailable'); }
  if (!stateInfo) {
    if (plistInfo || rootInfo || job !== null || listeners.length || mapping) throw new Error('desktop preimage collision');
    return digest(JSON.stringify([configFingerprint(config), 'absent']));
  }
  if (!stateInfo.isFile() || stateInfo.isSymbolicLink() || Number(stateInfo.uid) !== process.getuid() || Number(stateInfo.mode & 0o077n) !== 0) throw new Error('desktop state unavailable');
  const state = JSON.parse(fs.readFileSync(statePath));
  if (state.phase !== 'active' || state.config_sha256 !== configFingerprint(config) || !/^[a-f0-9]{40}$/.test(state.sha || '') ||
      !rootInfo?.isDirectory() || rootInfo.isSymbolicLink() || String(rootInfo.ino) !== state.root_inode || !plistInfo?.isFile() || plistInfo.isSymbolicLink()) throw new Error('desktop ownership unavailable');
  const release = path.join(config.release_root, state.sha), releaseInfo = pathEntry(release);
  const profileInfo = pathEntry(config.profile);
  if (!profileInfo?.isFile() || profileInfo.isSymbolicLink() || Number(profileInfo.uid) !== process.getuid() || Number(profileInfo.mode & 0o077n) !== 0 ||
      digest(fs.readFileSync(config.profile)) !== state.profile_sha256) throw new Error('desktop profile unavailable');
  const plistDigest = digest(fs.readFileSync(config.plist));
  if (!releaseInfo?.isDirectory() || releaseInfo.isSymbolicLink() || String(releaseInfo.ino) !== state.release_inode || plistDigest !== state.plist_sha256 ||
      !mapping || typeof job !== 'string' || !verifyBinding(job, config.plist, path.join(release, 'app/server/index.js'), listeners) ||
      !/^[a-f0-9]{64}$/.test(state.release_digest || '') || await io.treeDigest(release) !== state.release_digest) throw new Error('desktop ownership unavailable');
  return digest(JSON.stringify([state.config_sha256, state.sha, state.release_digest, plistDigest]));
}
function releaseTreeDigest(directory) {
  const root = fs.realpathSync(directory);
  const rootInfo = fs.lstatSync(directory);
  if (rootInfo.isSymbolicLink() || !rootInfo.isDirectory()) throw new Error('release tree unavailable');
  const links = new Map();
  function checkLinks(base) {
    for (const entry of fs.readdirSync(base, { withFileTypes: true })) {
      const item = path.join(base, entry.name), info = fs.lstatSync(item, { bigint: true });
      if (info.isSymbolicLink()) {
        const real = fs.realpathSync(item);
        if (real !== root && !real.startsWith(root + path.sep)) throw new Error('external release symlink refused');
      } else if (info.isDirectory()) checkLinks(item);
      else if (info.isFile()) {
        const key = `${info.dev}:${info.ino}`, current = links.get(key) || { count: 0n, expected: info.nlink };
        if (current.expected !== info.nlink) throw new Error('release links changed');
        current.count++; links.set(key, current);
      } else throw new Error('unsupported release file');
    }
  }
  checkLinks(root);
  if ([...links.values()].some(link => link.count !== link.expected)) throw new Error('external hard-linked release file refused');
  const hash = crypto.createHash('sha256');
  const compare = (a, b) => {
    const left = Array.from(a, c => c.codePointAt(0)), right = Array.from(b, c => c.codePointAt(0));
    for (let i = 0; i < Math.min(left.length, right.length); i++) if (left[i] !== right[i]) return left[i] - right[i];
    return left.length - right.length;
  };
  const number = value => { const out = Buffer.alloc(4); out.writeUInt32BE(value); return out; };
  function visit(base) {
    const entries = fs.readdirSync(base, { withFileTypes: true });
    const dirs = [], files = [];
    for (const entry of entries) {
      const full = path.join(base, entry.name);
      let isDirectory = entry.isDirectory();
      if (entry.isSymbolicLink()) { try { isDirectory = fs.statSync(full).isDirectory(); } catch (_) { isDirectory = false; } }
      (isDirectory ? dirs : files).push(entry.name);
    }
    dirs.sort(compare); files.sort(compare);
    for (const name of [...dirs, ...files]) {
      const item = path.join(base, name), info = fs.lstatSync(item, { bigint: true }), rel = Buffer.from(path.relative(root, item).split(path.sep).join('/'));
      hash.update(number(rel.length)); hash.update(rel); hash.update(number(Number(info.mode & 0o7777n)));
      if (info.isSymbolicLink()) {
        const target = Buffer.from(fs.readlinkSync(item)), real = fs.realpathSync(item);
        if (real !== root && !real.startsWith(root + path.sep)) throw new Error('external release symlink refused');
        hash.update('L'); hash.update(number(target.length)); hash.update(target);
      } else if (info.isDirectory()) hash.update('D');
      else if (info.isFile()) {
        hash.update('F');
        const inner = crypto.createHash('sha256'), fd = fs.openSync(item, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW || 0));
        try {
          const opened = fs.fstatSync(fd, { bigint: true });
          if (opened.dev !== info.dev || opened.ino !== info.ino || !opened.isFile()) throw new Error('release tree changed');
          const buffer = Buffer.allocUnsafe(1024 * 1024); let count;
          while ((count = fs.readSync(fd, buffer, 0, buffer.length, null)) > 0) inner.update(buffer.subarray(0, count));
        } finally { fs.closeSync(fd); }
        hash.update(inner.digest());
      } else throw new Error('unsupported release file');
    }
    for (const name of dirs) {
      const item = path.join(base, name);
      if (!fs.lstatSync(item).isSymbolicLink()) visit(item);
    }
  }
  visit(root);
  return hash.digest('hex');
}
function bridgeRange(bridge, release, expectedSha = null) {
  if (!bridge || typeof bridge.init !== 'function') return null;
  try {
    const metadata = JSON.parse(fs.readFileSync(path.join(release, 'renderer/dist/web/build-commit.json'), 'utf8'));
    const min = metadata.min_protocol_version, max = metadata.max_protocol_version;
    if (metadata.schema_version !== 1 || !/^[a-f0-9]{40}$/.test(metadata.build_commit || '') ||
        (expectedSha && metadata.build_commit !== expectedSha) || !Number.isInteger(min) || !Number.isInteger(max) ||
        min < 1 || min > max) return null;
    return { min, max };
  } catch (_) { return null; }
}
function loadPrivateInputs(configPath) {
  function privateFile(file) {
    const absolute = path.resolve(file), parent = path.dirname(absolute);
    const p = fs.lstatSync(parent), f = fs.lstatSync(absolute);
    if (p.isSymbolicLink() || !p.isDirectory() || p.uid !== process.getuid() || (p.mode & 0o077) ||
        f.isSymbolicLink() || !f.isFile() || f.uid !== process.getuid() || (f.mode & 0o077) || f.size > 1024 * 1024)
      throw new Error('private input unavailable');
    return fs.readFileSync(absolute, 'utf8');
  }
  const config = JSON.parse(privateFile(configPath));
  if (typeof config.profile !== 'string' || !path.isAbsolute(config.profile)) throw new Error('private profile unavailable');
  const source = privateFile(config.profile);
  const match = /^module\.exports = ([\s\S]*);\s*$/.exec(source);
  if (!match) throw new Error('private profile unavailable');
  const profile = JSON.parse(match[1]);
  if (!profile || typeof profile !== 'object') throw new Error('private profile unavailable');
  return { config, profile };
}
class ProbeFailure extends Error { constructor(verdict, cause) { super('probe failed'); this.verdict = verdict; this.stderr = cause?.stderr; } }
async function runProbe(argv, suppliedIO = null) {
  let phase = 'inputs';
  try {
  if (!['before', 'after', 'continuity'].includes(argv[0]) || !path.isAbsolute(argv[1] || '') || (['after', 'continuity'].includes(argv[0]) && !path.isAbsolute(argv[2] || '')) || (argv[0] === 'after' && !/^[a-f0-9]{40}$/.test(argv[3] || '')))
    throw new Error('probe input unavailable');
  const configPath = argv[1], { config, profile } = loadPrivateInputs(configPath), io = suppliedIO || createIO(config, argv[0] === 'continuity');
  if (config.identity !== 'tailscale' || typeof profile.chatStream?.url !== 'string') throw new Error('probe input unavailable');
  if (argv[0] === 'continuity') {
    phase = 'baseline';
    const info = fs.lstatSync(argv[2]);
    if (info.isSymbolicLink() || !info.isFile() || info.uid !== process.getuid() || (info.mode & 0o077) || info.size > 16384) throw new Error('baseline unavailable');
    const baseline = JSON.parse(fs.readFileSync(argv[2], 'utf8'));
    if (baseline.ok !== true || baseline.live !== true || !/^[a-f0-9]{64}$/.test(baseline.web || '') ||
        !/^[a-f0-9]{64}$/.test(baseline.daemon || '') || !/^[a-f0-9]{40}$/.test(baseline.runtime_sha || '')) throw new Error('baseline unavailable');
    phase = 'priorServices';
    let current;
    try { current = await captureCurrent(io, profile.chatStream.url); }
    catch (error) {
      if (error instanceof ObservedContinuityFailure) return { ok: false, verdicts: { continuity: false, ...(error.check ? { [error.check]: false } : {}) } };
      throw error;
    }
    const matches = compareBaseline(baseline, current) && current.runtime_sha === baseline.runtime_sha;
    return { ok: matches, verdicts: { continuity: matches } };
  }
  phase = 'priorServices';
  const current = await captureCurrent(io, profile.chatStream.url, true);
  phase = 'desktopPreimage';
  const statePath = path.join(path.dirname(configPath), '.desktop-release-state.json');
  const stateBefore = argv[0] === 'after' ? fs.readFileSync(statePath) : null;
  const desktop_preimage = await desktopPreimage(io, config, configPath);
  if (stateBefore && !fs.readFileSync(statePath).equals(stateBefore)) throw new Error('release state changed');
  if (argv[0] === 'before') return { ok: true, ...current, config_fingerprint: configFingerprint(config), desktop_preimage };

  phase = 'baseline';
  const baselineInfo = fs.lstatSync(argv[2]);
  if (baselineInfo.isSymbolicLink() || !baselineInfo.isFile() || baselineInfo.uid !== process.getuid() || (baselineInfo.mode & 0o077) || baselineInfo.size > 16384) throw new Error('baseline unavailable');
  const baseline = JSON.parse(fs.readFileSync(argv[2], 'utf8'));
  const state = JSON.parse(stateBefore.toString());
  const previous = state.previous;
  const expectedPreimage = previous
    ? digest(JSON.stringify([previous.config_sha256, previous.sha, previous.release_digest, previous.plist_sha256]))
    : digest(JSON.stringify([configFingerprint(config), 'absent']));
  if (baseline.ok !== true || baseline.live !== true || baseline.config_fingerprint !== configFingerprint(config) ||
      baseline.desktop_preimage !== expectedPreimage || !/^[a-f0-9]{64}$/.test(baseline.design_sha256 || '') || !/^[a-f0-9]{40}$/.test(baseline.runtime_sha || '')) throw new Error('baseline unavailable');
  phase = 'releaseIdentity';
  if (state.sha !== argv[3] || state.phase !== 'active') throw new Error('release unavailable');
  const release = path.join(config.release_root, state.sha, 'app');
  const bridge = require(path.join(release, 'main/chat_stream_client.js'));
  const range = bridgeRange(bridge, release, state.sha);
  const pin = JSON.parse(fs.readFileSync(path.join(release, 'config/pentacle-daemon-pin.json'), 'utf8'));
  if (!range || pin.repository !== 'HJK6/pentacle' || !/^[a-f0-9]{40}$/.test(pin.commit || '')) throw new Error('release identity unavailable');
  phase = 'authorized';
  const health = await io.health(config.origin);
  phase = 'daemonIdentity';
  const snapshot = await io.snapshot(config.origin);
  phase = 'unauthorizedRejected';
  const unauthorizedRejected = await io.unauthorized();
  phase = 'wrongOriginRejected';
  const wrongOriginRejected = await io.snapshot(config.origin, true);
  phase = 'assets';
  const publicResponse = await io.get(config.origin, '/api/config');
  if (publicResponse.status !== 200) throw new Error('configuration unavailable');
  const observedConfig = JSON.parse(publicResponse.body);
  const loadedConfig = io.localConfig ? io.localConfig() : require(path.join(release, 'config-loader.js')).loadConfig(release, { ...process.env, PENTACLE_CONFIG: config.profile });
  const publicConfig = expectedPublicConfig(loadedConfig, health, require('node:os').hostname(), process.platform);
  if (!require('node:util').isDeepStrictEqual(observedConfig, publicConfig)) throw new Error('configuration mismatch');
  const manifest = JSON.parse(fs.readFileSync(path.join(config.release_root, state.sha, 'asset-manifest.json'), 'utf8'));
  const entry = fs.readFileSync(path.join(release, 'renderer/dist/web/next/index.html'));
  const assets = await verifyAssets(async name => {
    const routes = { 'next/index.html': '/next/', 'next/design-embed.html': '/next/embed/design',
      'next/forge-embed.html': '/next/embed/forge' };
    const response = await io.get(config.origin, routes[name] || '/' + name);
    return response.status === 200 ? response.body : null;
  }, manifest, entry, publicConfig);
  phase = 'privateData';
  const { catalogAllowlist } = require(path.join(release, 'server/private_dashboards.js'));
  const catalog = findDashboardSample(profile.dashboards?.catalogRoot, catalogAllowlist);
  const catalogResponse = catalog ? await io.get(config.origin, catalog.route) : null;
  const designResponse = await io.get(config.origin, '/api/designs');
  const design = findDesignDigest(designResponse);
  const data = [!!catalogResponse && catalogResponse.status === 200 && digest(catalogResponse.body) === catalog.sha256,
    !!design && design === baseline.design_sha256];
  const binding = verifyBinding(await io.job(), config.plist, path.join(release, 'server/index.js'), await io.targetListeners());
  const authorized = health?.ok === true;
  const verdict = assessPost({ baseline, current, release: state.sha, health, range,
    // The live daemon may run past the CI pin; bind the desktop snapshot to the unchanged serving runtime.
    runtimeMatches: current.runtime_sha === baseline.runtime_sha && snapshot?.runtime_sha === baseline.runtime_sha,
    snapshotConnected: snapshot?.connected === true && Array.isArray(snapshot.sessions), binding,
    authorized, unauthorizedRejected, wrongOriginRejected, assets, data });
  return { ...verdict, web: current.web, daemon: current.daemon, runtime_sha: current.runtime_sha, desktop_preimage,
    data_roots: { catalogRoot: catalog ? { content_sha256: catalog.sha256 } : {},
      designLibraryRoot: design ? { content_sha256: design } : {} } };
  } catch (error) { throw new ProbeFailure(phase, error); }
}
module.exports = { verifyAssets, compareBaseline, verifyBinding, expectedPublicConfig, assessPost, findDashboardSample, findDesignDigest, serviceProcesses, listenerPort, listenerHasPort, currentOrigin, captureCurrent, createIO, configFingerprint, publicationOwned, desktopPreimage, releaseTreeDigest, bridgeRange, loadPrivateInputs, runProbe, identityHeaders, checkUnauthorized };
if (require.main === module) {
  runProbe(process.argv.slice(2)).then(result => {
    process.stdout.write(JSON.stringify(result) + '\n');
    if (!result.ok) process.exitCode = 1;
  }).catch(error => { if (process.argv[2] === 'continuity' && error.stderr) process.stderr.write(error.stderr); const key = error instanceof ProbeFailure ? error.verdict : 'probe'; process.stdout.write(JSON.stringify({ ok: false, verdicts: { [key]: false } }) + '\n'); process.exitCode = 1; });
}
