import { DurableObject } from 'cloudflare:workers';

const COOKIE = '__Host-sentinel-demo';
const DAY = 86400;
const error = (status, code, message) => Response.json({error: {code, message}}, {
  status, headers: {'Cache-Control': 'no-store'},
});
function unbase64(value) {
  return Uint8Array.from(atob(value), c => c.charCodeAt(0));
}
function base64(bytes) {
  let text = '';
  for (const byte of bytes) text += String.fromCharCode(byte);
  return btoa(text);
}
async function sign(value, secret) {
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret),
    {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
  return Array.from(new Uint8Array(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(value))))
    .map(x => x.toString(16).padStart(2, '0')).join('');
}
async function workspace(request, env) {
  const value = (request.headers.get('Cookie') || '').split(';').map(x => x.trim())
    .find(x => x.startsWith(COOKIE + '='))?.slice(COOKIE.length + 1);
  const parts = value?.split('.') || [];
  if (parts.length === 3 && /^[a-f0-9-]{36}$/.test(parts[0]) && /^\d{10}$/.test(parts[1])) {
    const issued = Number(parts[1]), now = Math.floor(Date.now() / 1000);
    if (issued <= now && now - issued < DAY && parts[2] === await sign(parts.slice(0, 2).join('.'), env.WORKSPACE_KEY))
      return {id: parts[0], cookie: null};
  }
  const id = crypto.randomUUID(), message = `${id}.${Math.floor(Date.now() / 1000)}`;
  const signed = `${message}.${await sign(message, env.WORKSPACE_KEY)}`;
  return {id, cookie: `${COOKIE}=${signed}; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=${DAY}`};
}
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!env.WORKSPACE_KEY || !env.DEMO_GATEWAY_KEY) return error(503, 'DEMO_UNAVAILABLE', '演示服务正在配置，请稍后重试');
    if (url.pathname === '/demo/reset' && request.method === 'POST') {
      if (request.headers.get('Origin') !== env.PUBLIC_ORIGIN) return error(403, 'ORIGIN_DENIED', '请求来源不受信任');
      const headers = new Headers({'Cache-Control': 'no-store'});
      headers.append('Set-Cookie', `${COOKIE}=; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=0`);
      headers.append('Set-Cookie', 'sentinel_refresh=; Path=/api/auth; Secure; HttpOnly; SameSite=Strict; Max-Age=0');
      return new Response(null, {status: 204, headers});
    }
    if (!(url.pathname.startsWith('/api/') || ['/ready', '/health'].includes(url.pathname)))
      return env.ASSETS ? env.ASSETS.fetch(request) : error(404, 'NOT_FOUND', '接口不存在');
    if (request.headers.get('Origin') && request.headers.get('Origin') !== env.PUBLIC_ORIGIN) return error(403, 'ORIGIN_DENIED', '请求来源不受信任');
    if (Number(request.headers.get('Content-Length') || 0) > 250000) return error(413, 'BODY_TOO_LARGE', '演示请求过大');
    const session = await workspace(request, env);
    const response = await env.WORKSPACES.get(env.WORKSPACES.idFromName(session.id)).fetch(request);
    const headers = new Headers(response.headers);
    headers.set('Cache-Control', 'no-store');
    headers.set('X-Content-Type-Options', 'nosniff');
    if (session.cookie) headers.append('Set-Cookie', session.cookie);
    return new Response(response.body, {status: response.status, headers});
  },
};

export class DemoWorkspace extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.queue = Promise.resolve();
    ctx.storage.sql.exec('CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)');
  }
  fetch(request) {
    // Network awaits can interleave Durable Object requests. Explicitly serialize
    // restore -> execute -> durable commit, including auth refresh and audit writes.
    const operation = this.queue.then(() => this.execute(request));
    this.queue = operation.catch(() => {});
    return operation;
  }
  async execute(request) {
    try {
      const url = new URL(request.url);
      const bytes = new Uint8Array(await request.arrayBuffer());
      if (bytes.length > 250000) return error(413, 'BODY_TOO_LARGE', '演示请求过大');
      const row = this.ctx.storage.sql.exec('SELECT payload FROM snapshot WHERE id=1').toArray()[0];
      const previous = row ? JSON.parse(row.payload) : {database_base64: null, cache: {}, created: Date.now()};
      if (Date.now() - previous.created > DAY * 1000) return error(401, 'DEMO_EXPIRED', '本轮演示已结束，请点击重新开始演示');
      if ((previous.rate?.until || 0) < Date.now()) previous.rate = {until: Date.now() + 60000, count: 0};
      if (++previous.rate.count > 120) return error(429, 'DEMO_RATE_LIMIT', '操作过于频繁，请稍等一分钟');
      const headers = {};
      for (const name of ['authorization', 'cookie', 'content-type', 'origin']) {
        if (request.headers.has(name)) headers[name] = request.headers.get(name);
      }
      const upstream = await fetch(this.env.GATEWAY_URL + '/gateway', {
        method: 'POST', headers: {'Content-Type': 'application/json', 'X-Demo-Key': this.env.DEMO_GATEWAY_KEY},
        body: JSON.stringify({database_base64: previous.database_base64, cache: previous.cache,
          request: {method: request.method, path: url.pathname + url.search, headers, body_base64: base64(bytes)}}),
        signal: AbortSignal.timeout(25000),
      });
      if (!upstream.ok) return error(503, 'DEMO_BACKEND_UNAVAILABLE', '后台暂时未就绪，请稍后重试');
      const result = await upstream.json();
      if (!result.database_base64 || !result.response || !result.cache) throw new Error('Invalid upstream response');
      const payload = JSON.stringify({database_base64: result.database_base64, cache: result.cache,
        created: previous.created, rate: previous.rate});
      if (payload.length > 1900000) return error(413, 'DEMO_FULL', '本轮演示空间已满，请重新开始演示');
      this.ctx.storage.sql.exec('INSERT INTO snapshot(id,payload) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload', payload);
      if (!row) await this.ctx.storage.setAlarm(previous.created + DAY * 1000);
      // Do not acknowledge a successful write before it is durably stored.
      await this.ctx.storage.sync();
      const outgoing = new Headers(result.response.headers);
      outgoing.set('Cache-Control', 'no-store');
      return new Response([204, 304].includes(result.response.status) ? null : unbase64(result.response.body_base64), {status: result.response.status, headers: outgoing});
    } catch {
      return error(503, 'DEMO_UNAVAILABLE', '演示服务暂时不可用，请稍后刷新重试');
    }
  }
  async alarm() { await this.ctx.storage.deleteAll(); }
}
