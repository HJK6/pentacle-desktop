'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { OUT } = require('../scripts/build-web');

test('the next build contains its entry and all local script and style assets', () => {
  const next = path.join(OUT, 'next');
  const html = fs.readFileSync(path.join(next, 'index.html'), 'utf8');
  assert.match(html, /<!--PENTACLE_CONFIG-->/);
  const references = [...html.matchAll(/(?:src|href)="(\/next\/[^"?#]+)"/g)].map(match => match[1]);
  assert.ok(references.length > 0);
  for (const reference of references) {
    const asset = path.join(next, reference.slice('/next/'.length));
    assert.ok(fs.statSync(asset).isFile(), 'entry asset missing');
  }
  const metadata = JSON.parse(fs.readFileSync(path.join(OUT, 'build-commit.json'), 'utf8'));
  assert.ok(Number.isInteger(metadata.min_protocol_version));
  assert.ok(Number.isInteger(metadata.max_protocol_version));
});
