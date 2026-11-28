#!/usr/bin/env node
'use strict';
const fs = require('fs');
const path = require('path');
const esbuild = require('esbuild');
const { execFileSync } = require('node:child_process');
const ROOT = path.join(__dirname, '..');
const RENDERER = path.join(ROOT, 'renderer');
const OUT = path.join(RENDERER, 'dist', 'web');
function sourceCommit() {
  try {
    const sha = execFileSync('git', ['-C', ROOT, 'rev-parse', 'HEAD'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    if (/^[0-9a-f]{40}$/.test(sha)) return sha;
  } catch (_) { /* An exported release carries build-sha.txt instead. */ }
  try {
    const sha = fs.readFileSync(path.join(ROOT, 'build-sha.txt'), 'utf8').trim();
    if (/^[0-9a-f]{40}$/.test(sha)) return sha;
  } catch (_) { /* An unversioned copy has no source identity. */ }
  return null;
}

function rendererResolvePlugin() {
  return {
    name: 'pentacle-renderer-resolve',
    setup(build) {
      build.onResolve({ filter: /[\/]dashboards[\/](catalog_loader|report_board)$/ }, args => ({ path: args.path.endsWith('catalog_loader') ? 'DashboardCatalogLoader' : 'DashboardReportBoard', namespace: 'dashboard-global' }));
      build.onLoad({ filter: /.*/, namespace: 'dashboard-global' }, args => ({ contents: `module.exports = window.${args.path};`, loader: 'js' }));
      build.onResolve({ filter: /(^|\/)config-loader$/ }, () => ({
        path: path.join(RENDERER, 'shims', 'config_loader.js'),
      }));
    },
  };
}

async function build({ minify = false } = {}) {
  await esbuild.build({ entryPoints: [path.join(ROOT, 'renderer/src/chat_core_entry.ts')], bundle: true,
    format: 'iife', target: 'chrome134', outfile: path.join(ROOT, 'renderer/dist/chat_core.bundle.js'), logLevel: 'warning' });
  fs.rmSync(OUT, { recursive: true, force: true });
  fs.mkdirSync(OUT, { recursive: true });
  // The redesign is a separate entry in the same frozen release. Its assets
  // remain relative to /next/ so the entry can later move without rewriting.
  const nextSource = path.join(RENDERER, 'next');
  const nextOut = path.join(OUT, 'next');
  fs.mkdirSync(nextOut, { recursive: true });
  await esbuild.build({
    entryPoints: [path.join(nextSource, 'entry.js')], bundle: true,
    format: 'iife', target: 'chrome134', platform: 'browser',
    outfile: path.join(nextOut, 'bundle.js'), minify,
    plugins: [rendererResolvePlugin()], logLevel: 'info',
  });
  for (const name of ['design', 'forge']) {
    await esbuild.build({
      entryPoints: [path.join(nextSource, name + '-embed-entry.js')], bundle: true,
      format: 'iife', target: 'es2020', platform: 'browser',
      outfile: path.join(nextOut, name + '-embed.bundle.js'), minify, logLevel: 'info',
    });
    fs.copyFileSync(path.join(nextSource, name + '-embed.html'), path.join(nextOut, name + '-embed.html'));
  }
  await esbuild.build({
    entryPoints: [path.join(nextSource, 'model_viewer.js')], bundle: true,
    format: 'iife', globalName: 'PentacleModelViewer', target: 'chrome134',
    banner: { js: '/*!\n' + fs.readFileSync(path.join(ROOT, 'node_modules', 'three', 'LICENSE'), 'utf8').trimEnd() + '\n*/' },
    outfile: path.join(nextOut, 'model-viewer.bundle.js'), minify: true, logLevel: 'info',
  });
  fs.copyFileSync(path.join(nextSource, 'index.html'), path.join(nextOut, 'index.html'));
  for (const file of ['melody.css', 'melody_instrument.css']) {
    fs.copyFileSync(path.join(nextSource, file), path.join(nextOut, file));
  }
  fs.copyFileSync(path.join(nextSource, 'style.css'), path.join(nextOut, 'style.css'));
  fs.copyFileSync(path.join(ROOT, 'node_modules', '@xterm', 'xterm', 'css', 'xterm.css'), path.join(nextOut, 'xterm.css'));
  fs.copyFileSync(path.join(RENDERER, 'dist', 'chat_core.bundle.js'), path.join(nextOut, 'chat_core.bundle.js'));
  fs.cpSync(path.join(nextSource, 'fonts'), path.join(nextOut, 'fonts'), { recursive: true });
  fs.copyFileSync(path.join(nextSource, 'pentacle.png'), path.join(nextOut, 'pentacle.png'));


  const clientSource = fs.readFileSync(path.join(ROOT, 'main/chat_stream_client.js'), 'utf8');
  const range = clientSource.match(/const DESKTOP_PROTOCOL_RANGE = \{ min: (\d+), max: (\d+) \};/);
  if (!range) throw new Error('desktop protocol range literal missing');
  fs.writeFileSync(path.join(OUT, 'build-commit.json'), JSON.stringify({ schema_version: 1,
    build_commit: sourceCommit(), protocol_version: Number(range[2]), min_protocol_version: Number(range[1]), max_protocol_version: Number(range[2]) }) + '\n');
}
module.exports = { build, OUT, RENDERER };
if (require.main === module) build({ minify: process.argv.includes('--minify') }).catch(e => { console.error(e); process.exit(1); });
