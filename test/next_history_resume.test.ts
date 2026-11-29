// After a reconnect, every tab reads each chat again from a resume cursor, and a
// reply that says rows are missing replaces the chat's daemon rows in every tab
// instead of merging above a gap. The real host client runs against a scripted
// daemon socket, and each tab is a real store with its history reads.

import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import Module, { createRequire } from 'node:module';
import path from 'node:path';
import { ChatStoreController } from '../renderer/src/chat_store_controller';

const nodeRequire = createRequire(path.join(process.cwd(), 'package.json'));

class Socket extends EventEmitter {
  static OPEN = 1;
  static instances: Socket[] = [];
  readyState = 1;
  sent: any[] = [];
  constructor() { super(); Socket.instances.push(this); }
  send(raw: string) { this.sent.push(JSON.parse(raw)); }
  terminate() { this.readyState = 3; }
  close() { this.readyState = 3; }
  ping() {}
}

const moduleLoad = (Module as any)._load;
(Module as any)._load = function load(name: string, parent: unknown, isMain: boolean) {
  return name === 'ws' ? Socket : moduleLoad.call(this, name, parent, isMain);
};
let client: any;
try { client = nodeRequire('./main/chat_stream_client'); } finally { (Module as any)._load = moduleLoad; }
const { createChatHistory } = nodeRequire('./renderer/next/chat_history');

const flush = () => new Promise<void>(resolve => setImmediate(resolve));
const streams: string[] = [];
let sink: (frame: any) => void = () => {};
client._readToken = () => '';
client.init({ chatStream: { url: 'fixture' } }, (frame: any) => sink(frame));
after(() => client.destroy());

const session = (id: string) => ({ stream_id: id, host: 'h', session_name: id.slice(2), provider: 'claude', session_generation: 'g1' });
const ev = (seq: number, stream: string, text = `Reply number ${seq}`) => ({
  stream_id: stream, daemon_seq: seq, kind: 'ASSISTANT', text, message_id: `${stream}-${seq}`,
  timestamp: new Date(1_800_000_000_000 + seq * 1000).toISOString(),
});
const range = (from: number, to: number, stream: string) => Array.from({ length: to - from + 1 }, (_, i) => ev(from + i, stream));

function handshake() {
  const socket = Socket.instances.at(-1)!;
  socket.emit('open');
  socket.emit('message', JSON.stringify({ type: 'welcome', min_protocol_version: 2, max_protocol_version: 2 }));
  socket.emit('message', JSON.stringify({ type: 'snapshot', sessions: streams.map(session), events: [] }));
  return socket;
}

type Tab = ReturnType<typeof makeTab>;
function makeTab(ids: string[]) {
  const store = new ChatStoreController();
  store.applyFrame({ type: 'snapshot', sessions: streams.map(session), events: [] });
  const timers: { fn: () => void; ms: number }[] = [];
  const history = createChatHistory({
    cc: { requestStreamEvents: (args: any) => client.requestStreamEvents(args) },
    store, onChange() {}, logger: { warn() {}, info() {} }, setTimer: (fn: () => void, ms: number) => timers.push({ fn, ms }),
  });
  return {
    store, history, timers, ids,
    // The order the page applies a host frame in (entry.js onChatStreamFrame).
    frame(frame: any) {
      store.applyFrame(frame);
      history.frame?.(frame);
      if (frame?.type === '__reconnect') history.reconnected();
    },
    seqs(stream: string) {
      return store.getState().events.filter(e => e.stream_id === stream && Number.isInteger(e.daemon_seq))
        .map(e => e.daemon_seq).sort((a, b) => a - b);
    },
    text(stream: string, seq: number) {
      return store.getState().events.find(e => e.stream_id === stream && e.daemon_seq === seq)?.text;
    },
  };
}

let counter = 0;
function world(count = 1) {
  counter += 1;
  const ids = Array.from({ length: count }, (_, i) => `h:t${counter}s${i}`);
  streams.push(...ids);
  const tabs: Tab[] = [];
  sink = frame => { for (const tab of tabs) tab.frame(frame); };
  // A dropped socket settles every read still in flight, as the real close does.
  client._rejectPending('Stream disconnected');
  client._connect();
  let socket = handshake();
  const api = {
    ids,
    tab(focus = [ids[0]]) {
      const tab = makeTab(ids);
      tabs.push(tab);
      tab.history.setConnected(true);
      tab.history.focus(focus);
      return tab;
    },
    socket: () => socket,
    // The daemon restarts: the host reconnects and every tab sees __reconnect.
    reconnect() { client._rejectPending('Stream disconnected'); client._connect(); socket = handshake(); },
    requests(stream: string) { return socket.sent.filter(m => m.type === 'request_stream_events' && m.stream_id === stream); },
    last(stream: string) { return api.requests(stream).at(-1); },
    reply(request: any, events: any[], extra: Record<string, unknown> = {}) {
      socket.emit('message', JSON.stringify({ type: 'request_stream_events.ok', stream_id: request.stream_id, events, complete: true, request_id: request.request_id, ...extra }));
    },
    live(event: any) { socket.emit('message', JSON.stringify({ type: 'chat.event', event })); },
  };
  return api;
}

// A tab that read 1-100 of its chat; the newest 64 held rows start at 37.
async function loaded(w: ReturnType<typeof world>, focus?: string[]) {
  const tab = w.tab(focus);
  for (const stream of focus || [w.ids[0]]) w.reply(w.last(stream), range(1, 100, stream));
  await flush();
  return tab;
}

const missing = (oldest: number, extra: Record<string, unknown> = {}) => ({ resume: { after_daemon_seq: 36, complete: false, oldest_daemon_seq: oldest, ...extra } });

test('(1) a reconnect re-read resumes below the held window, with the session generation and no lane generation', async () => {
  const w = world();
  await loaded(w);
  const first = w.requests(w.ids[0])[0];
  assert.equal(first.after_daemon_seq, undefined, 'a first open carries no cursor');
  w.reconnect();
  const request = w.last(w.ids[0]);
  assert.equal(request.after_daemon_seq, 36, 'newest 64 held rows start at 37');
  assert.equal(request.expected_session_generation, 'g1');
  assert.equal(request.limit, 64);
  assert.ok(!('generation' in request), 'the lane-history key is never sent');
});

test('(2) live rows after the reconnect do not move the cursor of a chat read later', async () => {
  const w = world(2);
  const tab = await loaded(w, [w.ids[0], w.ids[1]]);
  tab.history.focus([w.ids[0]]);
  w.reconnect();
  for (let seq = 101; seq <= 105; seq++) w.live(ev(seq, w.ids[1]));
  tab.history.focus([w.ids[0], w.ids[1]]);
  assert.equal(w.last(w.ids[1]).after_daemon_seq, 36);
});

test('(3) a complete resume reply merges, and older pages stay where they were', async () => {
  const w = world();
  const tab = await loaded(w);
  w.reconnect();
  const request = w.last(w.ids[0]);
  assert.equal(request.after_daemon_seq, 36);
  w.reply(request, [...range(37, 100, w.ids[0]), ...range(101, 103, w.ids[0])], { resume: { after_daemon_seq: 36, complete: true, oldest_daemon_seq: 37 } });
  await flush();
  assert.deepEqual(tab.seqs(w.ids[0]), range(1, 103, w.ids[0]).map(e => e.daemon_seq));
  void tab.history.loadOlder(w.ids[0], () => true);
  assert.equal(w.last(w.ids[0]).before_daemon_seq, 1);
});

test('(4) rows missing after the cursor replace the chat, so no gap is shown, and earlier pages start at the floor', async () => {
  const w = world();
  const tab = await loaded(w);
  w.reconnect();
  const request = w.last(w.ids[0]);
  assert.equal(request.after_daemon_seq, 36);
  w.reply(request, range(300, 363, w.ids[0]), missing(300));
  await flush();
  assert.deepEqual(tab.seqs(w.ids[0]), range(300, 363, w.ids[0]).map(e => e.daemon_seq));
  assert.equal(tab.history.hasOlder(w.ids[0]), true);
  void tab.history.loadOlder(w.ids[0], () => true);
  assert.equal(w.last(w.ids[0]).before_daemon_seq, 300);
  assert.equal(w.last(w.ids[0]).after_daemon_seq, undefined, 'an older page never carries a cursor');
});

test('(5) stale rows go whatever their seq: unknown cursor, generation mismatch and an empty expired page', async () => {
  for (const [reason, page] of [['cursor_unknown', range(37, 60, '')], ['generation_mismatch', range(70, 80, '')], ['cursor_expired', []]] as const) {
    const w = world();
    const tab = await loaded(w);
    w.reconnect();
    const events = page.map(e => ev(e.daemon_seq, w.ids[0], 'Restored reply'));
    w.reply(w.last(w.ids[0]), events, missing(events[0]?.daemon_seq ?? null, { reason }));
    await flush();
    assert.deepEqual(tab.seqs(w.ids[0]), events.map(e => e.daemon_seq), reason);
    for (const e of events) assert.equal(tab.text(w.ids[0], e.daemon_seq), 'Restored reply', `${reason}: no stale copy survives`);
    if (!events.length) assert.equal(tab.history.hasOlder(w.ids[0]), false, 'an empty incarnation has nothing older');
  }
});

test('(6) a live event that reaches the host during the read survives the replace, even where the tab dropped it as a duplicate', async () => {
  const w = world();
  const tab = await loaded(w);
  w.reconnect();
  const request = w.last(w.ids[0]);
  // A restored database reuses seq 90 for a new row while the read is in flight.
  w.live(ev(90, w.ids[0], 'New row from the restored database'));
  w.live(ev(370, w.ids[0]));
  w.reply(request, range(40, 89, w.ids[0]).map(e => ev(e.daemon_seq, w.ids[0], 'Restored reply')), missing(40, { reason: 'cursor_unknown' }));
  await flush();
  assert.equal(tab.text(w.ids[0], 90), 'New row from the restored database');
  assert.ok(tab.seqs(w.ids[0]).includes(370));
  assert.equal(tab.seqs(w.ids[0])[0], 40);
});

test('(7) without resume (an older daemon), a full page above the cursor replaces and a short page merges', async () => {
  const w = world(2);
  const tab = await loaded(w, [w.ids[0], w.ids[1]]);
  w.reconnect();
  w.reply(w.last(w.ids[0]), range(500, 563, w.ids[0]));
  w.reply(w.last(w.ids[1]), range(37, 102, w.ids[1]).slice(-10));
  await flush();
  assert.deepEqual(tab.seqs(w.ids[0]), range(500, 563, w.ids[0]).map(e => e.daemon_seq));
  assert.deepEqual(tab.seqs(w.ids[1]), range(1, 102, w.ids[1]).map(e => e.daemon_seq));
});

test('(8) every tab applies the replace, and its earlier pages restart from the floor', async () => {
  const w = world();
  const one = await loaded(w);
  const two = w.tab([w.ids[0]]);
  w.reply(w.last(w.ids[0]), range(1, 100, w.ids[0]));
  await flush();
  w.reconnect();
  const resumes = w.requests(w.ids[0]).filter(r => r.after_daemon_seq !== undefined);
  assert.equal(resumes.length, 2, 'each tab resumes the chat');
  w.reply(resumes[0], range(300, 363, w.ids[0]), missing(300));
  await flush();
  for (const tab of [one, two]) {
    assert.deepEqual(tab.seqs(w.ids[0]), range(300, 363, w.ids[0]).map(e => e.daemon_seq));
    void tab.history.loadOlder(w.ids[0], () => true);
  }
  const older = w.requests(w.ids[0]).filter(r => r.before_daemon_seq !== undefined);
  assert.deepEqual(older.map(r => r.before_daemon_seq), [300, 300]);
});

test('(9) chunks followed by an error merge nothing, and the retry keeps the cursor', async () => {
  const w = world();
  const tab = await loaded(w);
  w.reconnect();
  const request = w.last(w.ids[0]);
  w.socket().emit('message', JSON.stringify({ type: 'request_stream_events.chunk', stream_id: w.ids[0], events: range(300, 310, w.ids[0]), complete: false, request_id: request.request_id }));
  w.socket().emit('message', JSON.stringify({ type: 'request_stream_events.error', request_id: request.request_id, error: 'history worker failed' }));
  await flush();
  assert.deepEqual(tab.seqs(w.ids[0]), range(1, 100, w.ids[0]).map(e => e.daemon_seq));
  tab.history.retry(w.ids[0]);
  assert.equal(w.last(w.ids[0]).after_daemon_seq, 36);
});

test('(11) only a reconnect re-read carries a cursor; a first open and older pages never do', async () => {
  const w = world();
  const tab = await loaded(w);
  void tab.history.loadOlder(w.ids[0], () => true);
  assert.deepEqual(w.requests(w.ids[0]).map(r => r.after_daemon_seq ?? null), [null, null]);
  w.reconnect();
  assert.equal(w.last(w.ids[0]).after_daemon_seq, 36);
});

test('(13) a chat off screen at the reconnect sends its held cursor when it comes into view', async () => {
  const w = world(2);
  const tab = await loaded(w, [w.ids[0], w.ids[1]]);
  tab.history.focus([w.ids[0]]);
  w.reconnect();
  assert.equal(w.requests(w.ids[1]).length, 0, 'only the chat on screen is read at once');
  tab.history.focus([w.ids[0], w.ids[1]]);
  assert.equal(w.last(w.ids[1]).after_daemon_seq, 36);
});

test('(14) a tab whose own socket dropped keeps the cursor from before the drop', async () => {
  const w = world();
  const tab = await loaded(w);
  tab.history.setConnected(false);
  for (let seq = 101; seq <= 110; seq++) w.live(ev(seq, w.ids[0]));
  tab.history.setConnected(true);
  assert.equal(w.last(w.ids[0]).after_daemon_seq, 36);
});

test('(15) a second restart while a cursor is pending does not raise it', async () => {
  const w = world();
  const tab = await loaded(w);
  w.reconnect();
  w.socket().emit('message', JSON.stringify({ type: 'request_stream_events.error', request_id: w.last(w.ids[0]).request_id, error: 'busy' }));
  await flush();
  for (let seq = 101; seq <= 200; seq++) w.live(ev(seq, w.ids[0]));
  w.reconnect();
  assert.equal(w.last(w.ids[0]).after_daemon_seq, 36);
  assert.ok(tab);
});

test('(16) an older page sent before a replace and answered after it is not merged', async () => {
  const w = world();
  const one = await loaded(w);
  const two = w.tab([w.ids[0]]);
  w.reply(w.last(w.ids[0]), range(37, 100, w.ids[0]));
  await flush();
  void one.history.loadOlder(w.ids[0], () => true);
  const older = w.last(w.ids[0]);
  assert.equal(older.before_daemon_seq, 1);
  two.history.setConnected(false);
  two.history.setConnected(true);
  w.reply(w.last(w.ids[0]), range(300, 363, w.ids[0]), missing(300));
  await flush();
  w.reply(older, range(1, 1, w.ids[0]).map(e => ({ ...e, daemon_seq: 0 })));
  await flush();
  for (const tab of [one, two]) assert.deepEqual(tab.seqs(w.ids[0]), range(300, 363, w.ids[0]).map(e => e.daemon_seq));
});

test('(17) an empty replace reaches every tab through the host', async () => {
  const w = world();
  const one = await loaded(w);
  const two = w.tab([w.ids[0]]);
  w.reply(w.last(w.ids[0]), range(37, 100, w.ids[0]));
  await flush();
  w.reconnect();
  const [first] = w.requests(w.ids[0]).filter(r => r.after_daemon_seq !== undefined);
  w.reply(first, [], missing(null as any, { reason: 'cursor_expired' }));
  await flush();
  for (const tab of [one, two]) {
    assert.deepEqual(tab.seqs(w.ids[0]), []);
    assert.equal(tab.history.hasOlder(w.ids[0]), false);
  }
});

test('(18) a short complete resume reply keeps the way to earlier messages', async () => {
  const w = world();
  const tab = w.tab([w.ids[0]]);
  w.reply(w.last(w.ids[0]), range(37, 100, w.ids[0]));
  await flush();
  tab.history.focus([]);
  w.reconnect();
  tab.history.focus([w.ids[0]]);
  const request = w.last(w.ids[0]);
  assert.equal(request.after_daemon_seq, 36);
  w.reply(request, range(101, 103, w.ids[0]), { resume: { after_daemon_seq: 36, complete: true, oldest_daemon_seq: 101 } });
  await flush();
  assert.equal(tab.history.hasOlder(w.ids[0]), true);
  void tab.history.loadOlder(w.ids[0], () => true);
  assert.equal(w.last(w.ids[0]).before_daemon_seq, 37);
});

test('(19) a read answered after another tab replaced the chat is refused, and its tab settles without a retry', async () => {
  const w = world();
  const one = await loaded(w);
  const two = w.tab([w.ids[0]]);
  w.reply(w.last(w.ids[0]), range(1, 100, w.ids[0]));
  await flush();
  w.reconnect();
  const [first, second] = w.requests(w.ids[0]).filter(r => r.after_daemon_seq !== undefined);
  assert.ok(first && second, 'both tabs resume the chat');
  w.reply(first, range(300, 363, w.ids[0]), missing(300));
  w.reply(second, range(300, 363, w.ids[0]), missing(300));
  await flush();
  const before = w.requests(w.ids[0]).length;
  for (const tab of [one, two]) {
    tab.history.focus([w.ids[0]]);
    assert.equal(tab.timers.length, 0, 'no retry is scheduled');
    assert.deepEqual(tab.seqs(w.ids[0]), range(300, 363, w.ids[0]).map(e => e.daemon_seq));
  }
  assert.equal(w.requests(w.ids[0]).length, before, 'the refused read is not sent again');
});

test('(20) a live event handled after the settling reply survives the replace in every tab', async () => {
  const w = world();
  const one = await loaded(w);
  const two = w.tab([]);
  two.store.applyFrame({ type: 'stream_events', stream_id: w.ids[0], events: range(1, 100, w.ids[0]) });
  w.reconnect();
  const request = w.last(w.ids[0]);
  // Both frames arrive in one socket read, before any continuation runs.
  w.reply(request, range(300, 363, w.ids[0]), missing(300));
  w.live(ev(364, w.ids[0]));
  await flush();
  for (const tab of [one, two]) assert.deepEqual(tab.seqs(w.ids[0]), range(300, 364, w.ids[0]).map(e => e.daemon_seq));
});

test('(21) an overflowing live buffer replaces with the newest 256 buffered events and the page rows above them', async () => {
  const w = world();
  const tab = await loaded(w);
  w.reconnect();
  const request = w.last(w.ids[0]);
  for (let seq = 1064; seq <= 1363; seq++) w.live(ev(seq, w.ids[0]));
  w.reply(request, range(1000, 1063, w.ids[0]), missing(1000));
  await flush();
  assert.deepEqual(tab.seqs(w.ids[0]), range(1108, 1363, w.ids[0]).map(e => e.daemon_seq));
  void tab.history.loadOlder(w.ids[0], () => true);
  assert.equal(w.last(w.ids[0]).before_daemon_seq, 1108);
  // Lagging broadcasts: buffered rows older than the page keep the page rows above them.
  const v = world();
  const lag = await loaded(v);
  v.reconnect();
  const lagging = v.last(v.ids[0]);
  for (let seq = 500; seq <= 799; seq++) v.live(ev(seq, v.ids[0]));
  v.reply(lagging, range(1000, 1063, v.ids[0]), missing(1000));
  await flush();
  assert.deepEqual(lag.seqs(v.ids[0]), [...range(544, 799, v.ids[0]), ...range(1000, 1063, v.ids[0])].map(e => e.daemon_seq));
});

test('(22) an older page joins the tab that asked for it and is ignored where it would sit under a gap', async () => {
  const w = world();
  const one = await loaded(w);
  const two = makeTab(w.ids);
  two.store.applyFrame({ type: 'stream_events', stream_id: w.ids[0], events: range(80, 100, w.ids[0]) });
  const otherTabFrames = (frame: any) => two.frame(frame);
  const previous = sink;
  sink = frame => { previous(frame); otherTabFrames(frame); };
  void one.history.loadOlder(w.ids[0], () => true);
  const older = w.last(w.ids[0]);
  assert.equal(older.before_daemon_seq, 1);
  w.reply(older, [ev(0, w.ids[0])]);
  await flush();
  assert.equal(one.seqs(w.ids[0])[0], 0);
  assert.deepEqual(two.seqs(w.ids[0]), range(80, 100, w.ids[0]).map(e => e.daemon_seq));
});

test('(23) a tab that applied another tab\'s replace resumes nothing from its old cursor', async () => {
  const w = world();
  const one = await loaded(w);
  const two = w.tab([w.ids[0]]);
  w.reply(w.last(w.ids[0]), range(1, 100, w.ids[0]));
  await flush();
  two.history.setConnected(false);
  one.history.setConnected(false);
  one.history.setConnected(true);
  w.reply(w.last(w.ids[0]), range(300, 363, w.ids[0]), missing(300));
  await flush();
  assert.deepEqual(two.seqs(w.ids[0]), range(300, 363, w.ids[0]).map(e => e.daemon_seq));
  two.history.setConnected(true);
  const request = w.last(w.ids[0]);
  assert.equal(request.after_daemon_seq, undefined, 'the replace spent its cursor');
});

test('(24) a live row older than every held row is not applied under a gap', async () => {
  const w = world();
  const tab = await loaded(w);
  w.reconnect();
  w.reply(w.last(w.ids[0]), range(300, 363, w.ids[0]), missing(300));
  await flush();
  w.live(ev(42, w.ids[0], 'A late re-broadcast of an old row'));
  w.live(ev(364, w.ids[0]));
  assert.deepEqual(tab.seqs(w.ids[0]), range(300, 364, w.ids[0]).map(e => e.daemon_seq));
});

test('(25) the cursor never passes rows only live delivery reported, and a resume page refreshes held rows', async () => {
  const w = world();
  const tab = await loaded(w);
  for (let seq = 101; seq <= 200; seq++) w.live(ev(seq, w.ids[0]));
  w.reconnect();
  const request = w.last(w.ids[0]);
  assert.equal(request.after_daemon_seq, 100, 'live rows past the last history read do not raise it');
  const updated = range(101, 164, w.ids[0]).map(e => e.daemon_seq === 150 ? ev(150, w.ids[0], 'Updated while away') : e);
  w.reply(request, updated, missing(101));
  await flush();
  assert.equal(tab.text(w.ids[0], 150), 'Updated while away');
  // A complete page within the window refreshes rows the tab still holds.
  const v = world();
  const kept = await loaded(v);
  v.reconnect();
  const window = range(37, 100, v.ids[0]).map(e => e.daemon_seq === 60 ? ev(60, v.ids[0], 'Projection updated') : e);
  v.reply(v.last(v.ids[0]), window, { resume: { after_daemon_seq: 36, complete: true, oldest_daemon_seq: 37 } });
  await flush();
  assert.equal(kept.text(v.ids[0], 60), 'Projection updated');
  assert.equal(kept.seqs(v.ids[0])[0], 1, 'older rows stay');
});
