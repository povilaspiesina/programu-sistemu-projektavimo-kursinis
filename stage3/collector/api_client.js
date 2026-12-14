// Rinktuvo ryšys su SaaS API: prisijungia kliento vadybininku ir siunčia surinktus duomenis į POST /api/sync.
// Rinktuvas pats nesprendžia, ką gali rašyti: tai tikrina serveris pagal žetoną.

class ApiError extends Error {
  constructor(status, body) {
    const detail = Array.isArray(body.detail) ? body.detail.map(item => item.msg).join('; ') : body.detail;
    super(`API ${status}: ${detail || 'nežinoma klaida'}${body.line ? ` (CSV ${body.line} eilutė)` : ''}`);
    this.status = status;
  }
}

class ApiClient {
  constructor(baseUrl, fetchImpl = globalThis.fetch) {
    if (!baseUrl) throw new Error('Nenustatytas GYM_SYNC_API_URL');
    this.baseUrl = baseUrl.replace(/\/+$/, '');
    this.fetch = fetchImpl;
    this.token = null;
  }

  async request(method, path, body) {
    const headers = { 'Content-Type': 'application/json' };
    if (this.token) headers.Authorization = `Bearer ${this.token}`;
    const response = await this.fetch(this.baseUrl + path, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new ApiError(response.status, data);
    return data;
  }

  async login(username, password) {
    const data = await this.request('POST', '/api/login', { username, password });
    this.token = data.access_token;
    return data;
  }

  async ownClubIds() {
    const data = await this.request('GET', '/api/coverage');
    return new Set(data.clubs.map(club => club.club_id));
  }

  async reviewIds(clubId) {
    const data = await this.request('GET', `/api/clubs/${encodeURIComponent(clubId)}/reviews`);
    return new Set(data.reviews.map(review => review.review_id));
  }

  // Grąžina, kiek klubo atsiliepimų yra serverio archyve po sinchronizavimo, ir serverio nustatytą būseną.
  async uploadClub(clubId, csvText, report) {
    const data = await this.request('POST', '/api/sync', { csv: csvText, reports: { [clubId]: report } });
    const coverage = data.coverage.find(item => item.club_id === clubId);
    if (!coverage) throw new Error(`API atsakyme nėra klubo ${clubId} aprėpties`);
    return { received: data.received, stored: coverage.stored, status: coverage.status };
  }
}

async function clientFromEnv(env = process.env, fetchImpl = globalThis.fetch) {
  const client = new ApiClient(env.GYM_SYNC_API_URL, fetchImpl);
  if (!env.GYM_SYNC_USER || !env.GYM_SYNC_PASSWORD) throw new Error('Nenustatyti GYM_SYNC_USER ir GYM_SYNC_PASSWORD');
  const session = await client.login(env.GYM_SYNC_USER, env.GYM_SYNC_PASSWORD);
  console.log(`Prisijungta prie ${client.baseUrl} kaip ${session.username} (${session.tenant.name}, ${session.role})`);
  return client;
}

module.exports = { ApiClient, ApiError, clientFromEnv };
