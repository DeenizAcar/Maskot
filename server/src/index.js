/*
 * Ağ Maskotu bulut sunucusu (Cloudflare Worker + Durable Objects).
 *
 * Her kurulumun (cfg "id") kendi posta kutusu var: User nesnesi. İstemci ona WebSocket ile bağlı
 * kalır (boştayken uyur, ücret saymaz); olaylar (gelen maskot, eşleşme, çevrimiçi bilgisi) bu
 * bağlantıdan gelir. Dosyalar ve istekler HTTP ile gider.
 *
 * Kimlik: her istekte X-Id (kurulum kimliği) ve X-Token (gizli anahtar). İlk istekte anahtarın
 * özeti saklanır, sonra hep o istenir: başkası bu kurulumun yerine geçemez.
 *
 * Akış (Ali → Ayşe):
 *   POST /send/begin {to, msg}        Ayşe eşleşmiş ve çevrimiçi mi? → {msgId}
 *   PUT  /send/file/<msgId>/<i>       her dosya Ayşe'nin kutusuna 1 MB'lık parçalar hâlinde yazılır
 *   POST /send/commit {msgId}         Ayşe'ye "mascot" olayı gider
 *   (Ayşe) GET /file/<msgId>/<i>      dosyaları indirir
 *   (Ayşe) POST /ack {msgId, ok}      parçalar silinir, Ali'ye "sent" olayı gider
 *
 * Aynı ağ: iki arkadaş aynı genel IP'den bağlıysa birbirlerinin yerel adresini (lan) alırlar;
 * istemci o zaman doğrudan (eski, IP'li) yoldan gönderir. Genel IP istemciye hiç verilmez.
 */
import { DurableObject } from "cloudflare:workers";

const CHUNK = 1024 * 1024;                 // DO deposunda tek değer en çok 2 MB
const MAX_FILE = 95 * 1024 * 1024;         // Worker istek gövdesi sınırı 100 MB
const MAX_FILES = 50;
const MSG_TTL = 60 * 60 * 1000;            // teslim edilmeyen mesaj/dosya 1 saat sonra silinir
const CODE_TTL = 10 * 60 * 1000;           // eşleşme kodu 10 dakika geçerli
const ID_RE = /^[A-Za-z0-9]{8,64}$/;
const WORDS = ["mavi", "kedi", "elma", "bulut", "deniz", "yildiz", "limon", "kartal", "roket", "kalem",
  "orman", "nehir", "tavsan", "balon", "cicek", "kum", "dag", "gunes", "ruzgar", "mantar", "kirpi",
  "zeytin", "portakal", "kurbaga", "pamuk", "fener", "kaktus", "penguen", "ceviz", "kiraz"];

const json = (o, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { "content-type": "application/json; charset=utf-8" } });
const err = (text, status = 400) => json({ error: text }, status);

async function sha256(s) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function rand(n) {
  return crypto.getRandomValues(new Uint32Array(1))[0] % n;
}

const userStub = (env, id) => env.USER.get(env.USER.idFromName(id));

/** Nesneler arası çağrı (yalnızca sunucu içinde; dışarıdan /_/ yollarına erişilemez). */
async function call(stub, path, body) {
  const r = await stub.fetch("https://do" + path, {
    method: "POST", body: JSON.stringify(body || {}), headers: { "content-type": "application/json" },
  });
  let data = {};
  try { data = await r.json(); } catch { /* boş yanıt */ }
  return { status: r.status, data };
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === "/") return new Response("Ag Maskotu sunucusu calisiyor\n");
    if (url.pathname.startsWith("/_/")) return err("yok", 404);
    const id = req.headers.get("X-Id") || "";
    const token = req.headers.get("X-Token") || "";
    if (!ID_RE.test(id) || token.length < 16 || token.length > 128) return err("kimlik eksik", 401);
    const h = new Headers(req.headers);
    h.set("X-Ip", req.headers.get("CF-Connecting-IP") || "");
    return userStub(env, id).fetch(new Request(req, { headers: h }));
  },
};

// ------------------------------------------------------------------ bir kurulumun posta kutusu
export class User extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    // istemcinin 30 sn'de bir gönderdiği "ping"e nesneyi uyandırmadan "pong" denir
    this.ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }

  async fetch(req) {
    const url = new URL(req.url);
    const p = url.pathname;
    try {
      if (p.startsWith("/_/")) return await this.internal(req, p);
      if (!(await this.authed(req))) return err("anahtar yanlış", 403);
      return await this.external(req, p);
    } catch (e) {
      return err(String((e && e.message) || e), 500);
    }
  }

  async authed(req) {
    const id = req.headers.get("X-Id");
    const h = await sha256(req.headers.get("X-Token"));
    const s = await this.ctx.storage.get(["me", "tokenHash"]);
    if (!s.get("tokenHash")) {
      await this.ctx.storage.put({ me: id, tokenHash: h });
      return true;
    }
    return s.get("tokenHash") === h && s.get("me") === id;
  }

  // ---- yardımcılar
  async friends() { return (await this.ctx.storage.get("friends")) || {}; }
  async me() { return this.ctx.storage.get("me"); }
  sockets(except) { return this.ctx.getWebSockets().filter((w) => w !== except); }
  online(except) { return this.sockets(except).length > 0; }

  push(ev) {
    const s = JSON.stringify(ev);
    for (const ws of this.ctx.getWebSockets()) {
      try { ws.send(s); } catch { /* kapanmış */ }
    }
  }

  async presence(except) {
    const pr = (await this.ctx.storage.get("pres")) || {};
    return { online: this.online(except), ip: pr.ip || "", lan: pr.lan || "" };
  }

  /** Arkadaşın durumunu istemciye bildir. Aynı genel IP'deysek yerel adresini de ver. */
  async presenceEvent(fid, theirs) {
    const mine = (await this.ctx.storage.get("pres")) || {};
    const same = !!(theirs.online && theirs.ip && mine.ip && theirs.ip === mine.ip);
    this.push({ type: "presence", id: fid, online: !!theirs.online, same_net: same, lan: same ? theirs.lan || "" : "" });
  }

  /** Durumumu tüm arkadaşlara söyle, onların durumunu öğren. */
  async broadcastPresence(except) {
    const me = await this.me();
    const mine = await this.presence(except);
    const fr = await this.friends();
    await Promise.all(Object.keys(fr).map(async (fid) => {
      try {
        const r = await call(userStub(this.env, fid), "/_/presence", { from: me, ...mine });
        if (r.status === 200 && mine.online) await this.presenceEvent(fid, r.data);
      } catch { /* o arkadaşa ulaşılamadı */ }
    }));
  }

  async deleteMsg(msgId) {
    for (;;) {
      const keys = [...(await this.ctx.storage.list({ prefix: `c:${msgId}:`, limit: 128 })).keys()];
      if (!keys.length) break;
      await this.ctx.storage.delete(keys);
    }
    await this.ctx.storage.delete(`in:${msgId}`);
  }

  async ensureAlarm() {
    if (!(await this.ctx.storage.getAlarm())) await this.ctx.storage.setAlarm(Date.now() + MSG_TTL);
  }

  /** Süresi geçmiş (teslim edilmemiş) gelen ve giden kayıtları temizle. */
  async alarm() {
    const old = Date.now() - MSG_TTL;
    let left = false;
    for (const [k, v] of await this.ctx.storage.list({ prefix: "in:" })) {
      if (v.at < old) await this.deleteMsg(k.slice(3)); else left = true;
    }
    for (const [k, v] of await this.ctx.storage.list({ prefix: "out:" })) {
      if (v.at < old) await this.ctx.storage.delete(k); else left = true;
    }
    if (left) await this.ctx.storage.setAlarm(Date.now() + MSG_TTL);
  }

  // ---- WebSocket (uyuyabilen)
  async webSocketMessage() { /* istemci sadece "ping" gönderir; o da otomatik yanıtlanır */ }

  async webSocketClose(ws, code) {
    try { ws.close(code === 1005 ? 1000 : code, "bye"); } catch { /* zaten kapalı */ }
    if (!this.online(ws)) await this.broadcastPresence(ws);
  }

  async webSocketError(ws) {
    if (!this.online(ws)) await this.broadcastPresence(ws);
  }

  // ---- istemciden gelenler
  async external(req, p) {
    const me = await this.me();
    const body = req.method === "POST" ? await req.json().catch(() => ({})) : {};

    if (p === "/ws") {
      if (req.headers.get("Upgrade") !== "websocket") return err("websocket bekleniyor", 426);
      const pair = new WebSocketPair();
      this.ctx.acceptWebSocket(pair[1]);
      await this.ctx.storage.put("pres", {
        ip: req.headers.get("X-Ip") || "", lan: (req.headers.get("X-Lan") || "").slice(0, 64),
      });
      const name = decodeURIComponent(req.headers.get("X-Name") || "").slice(0, 40);
      if (name) await this.ctx.storage.put("name", name);
      this.ctx.waitUntil(this.broadcastPresence());
      return new Response(null, { status: 101, webSocket: pair[0] });
    }

    if (p === "/friends") return json({ friends: await this.friends() });

    if (p === "/pair/create") {
      const name = String(body.name || (await this.ctx.storage.get("name")) || "Arkadaş").slice(0, 40);
      const r = await call(this.env.PAIRS.get(this.env.PAIRS.idFromName("pairs")), "/_/create", { id: me, name });
      return json(r.data, r.status);
    }

    if (p === "/pair/join") {
      // kod tahminini zorlaştır: saatte en çok 10 yanlış deneme
      const fails = ((await this.ctx.storage.get("joinFails")) || []).filter((t) => t > Date.now() - 3600e3);
      if (fails.length >= 10) return err("çok fazla yanlış kod, biraz sonra dene", 429);
      const r = await call(this.env.PAIRS.get(this.env.PAIRS.idFromName("pairs")), "/_/take", { code: body.code });
      if (r.status !== 200) {
        fails.push(Date.now());
        await this.ctx.storage.put("joinFails", fails);
        return err("kod yanlış ya da süresi dolmuş", 404);
      }
      const other = r.data.id;
      if (other === me) return err("kendi kodunu girdin", 400);
      const myName = String(body.name || (await this.ctx.storage.get("name")) || "Arkadaş").slice(0, 40);
      const fr = await this.friends();
      fr[other] = r.data.name;
      await this.ctx.storage.put("friends", fr);
      await call(userStub(this.env, other), "/_/paired", { id: me, name: myName });
      this.ctx.waitUntil(this.broadcastPresence());
      return json({ id: other, name: r.data.name });
    }

    if (p === "/unpair") {
      const fr = await this.friends();
      const fid = String(body.id || "");
      delete fr[fid];
      await this.ctx.storage.put("friends", fr);
      if (ID_RE.test(fid)) await call(userStub(this.env, fid), "/_/unpaired", { id: me });
      return json({ ok: true });
    }

    if (p === "/send/begin") {
      const to = String(body.to || "");
      const fr = await this.friends();
      if (!(to in fr)) return err("bu kişiyle eşleşme yok", 403);
      const msg = body.msg && typeof body.msg === "object" ? body.msg : {};
      const files = Array.isArray(msg.files) ? msg.files : [];
      if (files.length > MAX_FILES) return err(`en çok ${MAX_FILES} dosya`, 413);
      if (files.some((f) => !(Number(f.size) >= 0) || Number(f.size) > MAX_FILE)) {
        return err(`bir dosya en çok ${MAX_FILE / 1048576} MB olabilir`, 413);
      }
      const msgId = crypto.randomUUID().replace(/-/g, "");
      const r = await call(userStub(this.env, to), "/_/begin", { from: me, msgId, msg });
      if (r.status !== 200) return json({ error: r.data.error || "ulaşılamadı" }, 409);
      await this.ctx.storage.put(`out:${msgId}`, { to, at: Date.now() });
      await this.ensureAlarm();
      return json({ msgId });
    }

    let m = p.match(/^\/send\/file\/([0-9a-f]{32})\/(\d+)$/);
    if (m && req.method === "PUT") {
      const out = await this.ctx.storage.get(`out:${m[1]}`);
      if (!out) return err("gönderim yok", 404);
      const r = await userStub(this.env, out.to).fetch(`https://do/_/file/${me}/${m[1]}/${m[2]}`,
        { method: "PUT", body: req.body });
      return new Response(r.body, { status: r.status, headers: r.headers });
    }

    if (p === "/send/commit") {
      const out = await this.ctx.storage.get(`out:${body.msgId}`);
      if (!out) return err("gönderim yok", 404);
      const r = await call(userStub(this.env, out.to), "/_/deliver", { from: me, msgId: body.msgId });
      if (r.status !== 200) await this.ctx.storage.delete(`out:${body.msgId}`);
      return json(r.data, r.status);
    }

    m = p.match(/^\/file\/([0-9a-f]{32})\/(\d+)$/);
    if (m && req.method === "GET") {
      const rec = await this.ctx.storage.get(`in:${m[1]}`);
      const i = Number(m[2]);
      if (!rec || !rec.ready || i >= rec.files.length) return err("dosya yok", 404);
      const n = rec.chunks[i] || 0;
      const st = this.ctx.storage;
      let k = 0;
      const stream = new ReadableStream({
        async pull(c) {
          if (k >= n) { c.close(); return; }
          const v = await st.get(`c:${m[1]}:${i}:${k++}`);
          c.enqueue(v instanceof Uint8Array ? v : new Uint8Array(v));
        },
      });
      return new Response(stream, { headers: { "content-type": "application/octet-stream" } });
    }

    if (p === "/ack") {
      const rec = await this.ctx.storage.get(`in:${body.msgId}`);
      if (!rec) return json({ ok: true });
      await this.deleteMsg(body.msgId);
      await call(userStub(this.env, rec.from), "/_/sent", { msgId: body.msgId, ok: !!body.ok });
      return json({ ok: true });
    }

    return err("yok", 404);
  }

  // ---- başka posta kutularından gelenler
  async internal(req, p) {
    const m = p.match(/^\/_\/file\/([A-Za-z0-9]{8,64})\/([0-9a-f]{32})\/(\d+)$/);
    if (m) return this.receiveFile(req, m[1], m[2], Number(m[3]));
    const b = await req.json().catch(() => ({}));
    const fr = await this.friends();

    if (p === "/_/presence") {
      if (!(b.from in fr)) return err("eşleşme yok", 403);
      if (this.online()) await this.presenceEvent(b.from, b);
      return json(await this.presence());
    }
    if (p === "/_/paired") {
      fr[b.id] = String(b.name || "Arkadaş").slice(0, 40);
      await this.ctx.storage.put("friends", fr);
      this.push({ type: "paired", id: b.id, name: fr[b.id] });
      return json({ ok: true });
    }
    if (p === "/_/unpaired") {
      delete fr[b.id];
      await this.ctx.storage.put("friends", fr);
      this.push({ type: "unpaired", id: b.id });
      return json({ ok: true });
    }
    if (p === "/_/begin") {
      if (!(b.from in fr)) return err("seni arkadaşı olarak eklememiş", 403);
      if (!this.online()) return err("çevrimdışı", 409);
      const files = (b.msg.files || []).map((f) => ({ name: String(f.name || "dosya").slice(0, 200), size: Number(f.size) }));
      await this.ctx.storage.put(`in:${b.msgId}`, {
        from: b.from, msg: { ...b.msg, files }, files, chunks: files.map(() => null), at: Date.now(), ready: false,
      });
      await this.ensureAlarm();
      return json({ ok: true });
    }
    if (p === "/_/deliver") {
      const rec = await this.ctx.storage.get(`in:${b.msgId}`);
      if (!rec || rec.from !== b.from) return err("gönderim yok", 404);
      if (rec.chunks.some((c) => c === null)) return err("dosyalar eksik", 409);
      if (!this.online()) { await this.deleteMsg(b.msgId); return err("çevrimdışı", 409); }
      rec.ready = true;
      await this.ctx.storage.put(`in:${b.msgId}`, rec);
      this.push({ type: "mascot", msgId: b.msgId, from: b.from, name: fr[b.from] || "", msg: rec.msg });
      return json({ ok: true });
    }
    if (p === "/_/sent") {
      await this.ctx.storage.delete(`out:${b.msgId}`);
      this.push({ type: "sent", msgId: b.msgId, ok: !!b.ok });
      return json({ ok: true });
    }
    return err("yok", 404);
  }

  /** Gelen dosyayı 1 MB'lık parçalar hâlinde depoya yaz. */
  async receiveFile(req, from, msgId, i) {
    const rec = await this.ctx.storage.get(`in:${msgId}`);
    if (!rec || rec.from !== from || i >= rec.files.length) return err("gönderim yok", 404);
    let buf = new Uint8Array(CHUNK);
    let fill = 0, k = 0, total = 0;
    const flush = async (part) => { await this.ctx.storage.put(`c:${msgId}:${i}:${k++}`, part); };
    if (req.body) {
      const reader = req.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        let off = 0;
        while (off < value.length) {
          const n = Math.min(CHUNK - fill, value.length - off);
          buf.set(value.subarray(off, off + n), fill);
          fill += n; off += n; total += n;
          if (total > MAX_FILE) return err("dosya çok büyük", 413);
          if (fill === CHUNK) { await flush(buf); buf = new Uint8Array(CHUNK); fill = 0; }
        }
      }
    }
    if (fill > 0) await flush(buf.slice(0, fill));
    if (total !== rec.files[i].size) return err("dosya eksik geldi", 400);
    rec.chunks[i] = k;
    await this.ctx.storage.put(`in:${msgId}`, rec);
    return json({ ok: true, size: total });
  }
}

// ------------------------------------------------------------------ eşleşme kodları
export class Pairs extends DurableObject {
  async fetch(req) {
    const p = new URL(req.url).pathname;
    const b = await req.json().catch(() => ({}));
    const now = Date.now();
    if (p === "/_/create") {
      for (const [k, v] of await this.ctx.storage.list({ prefix: "code:" })) {
        if (v.exp < now || v.id === b.id) await this.ctx.storage.delete(k);   // eskiler ve önceki kodum
      }
      let code = "";
      for (let t = 0; t < 20; t++) {
        code = `${WORDS[rand(WORDS.length)]}-${WORDS[rand(WORDS.length)]}-${10 + rand(90)}`;
        if (!(await this.ctx.storage.get("code:" + code))) break;
      }
      await this.ctx.storage.put("code:" + code, { id: b.id, name: b.name, exp: now + CODE_TTL });
      return json({ code, minutes: CODE_TTL / 60000 });
    }
    if (p === "/_/take") {
      const code = String(b.code || "").trim().toLowerCase().replace(/\s+/g, "-");
      const v = await this.ctx.storage.get("code:" + code);
      if (!v || v.exp < now) return err("kod yok", 404);
      await this.ctx.storage.delete("code:" + code);
      return json({ id: v.id, name: v.name });
    }
    return err("yok", 404);
  }
}
