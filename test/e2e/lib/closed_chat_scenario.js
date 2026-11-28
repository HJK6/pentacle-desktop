'use strict';
const WebSocket = require('ws');

// Control only the hermetic seed sessions. No fixture token enters the page.
async function fixtureRequest(runtime, streamId, message) {
  const token = runtime.fixtureTokens?.[streamId];
  if (!token || !runtime.fixtureDaemonPort) throw new Error('isolated fixture authority missing');
  const ws = new WebSocket(`ws://127.0.0.1:${runtime.fixtureDaemonPort}`);
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => finish(new Error('fixture RPC timeout')), 10000);
    const finish = (error, value) => {
      clearTimeout(timer);
      ws.close();
      error ? reject(error) : resolve(value);
    };
    ws.on('error', finish);
    ws.on('open', () => ws.send(JSON.stringify({ type: 'hello', client: 'test', subscribe: { all: true } })));
    ws.on('message', raw => {
      const frame = JSON.parse(raw);
      if (frame.type === 'snapshot') ws.send(JSON.stringify({ ...message,
        request_id: 'gate-fixture-control', from_stream_id: streamId, stream_token: token }));
      if (frame.request_id === 'gate-fixture-control') finish(null, frame);
    });
  });
}

module.exports = { fixtureRequest };
