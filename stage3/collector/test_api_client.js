const assert = require('node:assert/strict');
const test = require('node:test');
const { ApiClient, clientFromEnv } = require('./api_client');

function fakeFetch(responses) {
  const calls = [];
  const fetchImpl = async (url, options) => {
    calls.push({ url, ...options, body: options.body && JSON.parse(options.body) });
    const [status, body] = responses.shift();
    return { ok: status < 400, status, json: async () => body };
  };
  return { calls, fetchImpl };
}

test('login stores token and later requests send it', async () => {
  const { calls, fetchImpl } = fakeFetch([
    [200, { access_token: 'abc', username: 'gym-vadovas', role: 'manager', tenant: { name: 'Gym+' } }],
    [200, { clubs: [{ club_id: 'k1' }, { club_id: 'k2' }] }],
  ]);
  const client = new ApiClient('http://api/', fetchImpl);
  await client.login('gym-vadovas', 'demo123');
  const clubs = await client.ownClubIds();

  assert.deepEqual([...clubs], ['k1', 'k2']);
  assert.equal(calls[1].url, 'http://api/api/coverage');
  assert.equal(calls[1].headers.Authorization, 'Bearer abc');
});

test('uploadClub sends csv and report and returns server coverage', async () => {
  const { calls, fetchImpl } = fakeFetch([
    [200, { received: 2, coverage: [{ club_id: 'k1', stored: 5, status: 'partial' }] }],
  ]);
  const client = new ApiClient('http://api', fetchImpl);
  const result = await client.uploadClub('k1', 'csv', { displayed_review_count: 6, last_error: null });

  assert.deepEqual(result, { received: 2, stored: 5, status: 'partial' });
  assert.deepEqual(calls[0].body, { csv: 'csv', reports: { k1: { displayed_review_count: 6, last_error: null } } });
});

test('server refusal is reported with status, detail and CSV line', async () => {
  const { fetchImpl } = fakeFetch([[422, { detail: 'rating netinkamas', line: 3 }]]);
  const client = new ApiClient('http://api', fetchImpl);

  await assert.rejects(client.uploadClub('k1', 'csv', {}), /API 422: rating netinkamas \(CSV 3 eilutė\)/);
});

test('missing configuration is rejected before any request', async () => {
  await assert.rejects(clientFromEnv({ GYM_SYNC_API_URL: 'http://api' }, async () => { throw new Error('no'); }),
    /GYM_SYNC_USER/);
});
