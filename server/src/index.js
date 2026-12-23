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
 *   PUT  /send/file/<msgId>/<i>       her dosya Ayşe'nin kutusuna parçalar hâlinde yazılır
 *   POST /send/commit {msgId}         Ayşe'ye "mascot" olayı gider
 *   (Ayşe) GET /file/<msgId>/<i>      dosyaları indirir
 *   (Ayşe) POST /ack {msgId, ok}      parçalar silinir, Ali'ye "sent" olayı gider
 *   POST /send/cancel {msgId}         Ali vazgeçti: dosyalar silinir. Ayşe hepsini aldıysa olmaz (409)
 * Ayşe çevrimdışıysa ve begin'de hold: true varsa dosyasız mesaj 24 saat bekletilir ({msgId, held: true}, commit gerekmez);
 * Ayşe bağlanınca msg.held (ne zaman bırakıldığı, ms) ile gider. Alınmadan süresi dolarsa Ali'ye "sent" ok: false gider.
 * Büyük dosya: begin'de parts: true varsa yanıtta part (bayt) gelir; dosya PUT /send/file/<msgId>/<i>?at=<yer> ile en çok bu kadarlık
 * bölümlerle yollanır (yanıt {have}: sunucudaki bayt). Koparsa GET /send/file/<msgId>/<i> → {have}, oradan sürer.
 * İndirirken koparsa GET /file/... "Range: bytes=<yer>-" ile kaldığı yerden sürer (206).
 * Ayşe büyük dosyayı indirirken Ali'ye "progress" {msgId, done, total} olayı gider.
 *
 * İstemci /ws'e "X-Proto: 2" ile bağlanırsa arkadaş listesi ilk olay ("friends") olarak gelir, GET /friends gerekmez.
 *
 * Bağlantı kopukken kaçan "mascot" ve "sent" olayları yeniden bağlanınca bir kez daha gönderilir.
 *
 * Aynı ağ: iki arkadaş aynı genel IP'den bağlıysa birbirlerinin yerel adresini (lan) alırlar;
 * istemci o zaman doğrudan (eski, IP'li) yoldan gönderir. Genel IP istemciye hiç verilmez.
 */
import { DurableObject } from "cloudflare:workers";

const CHUNK = 1920 * 1024;                 // DO deposunda tek değer: belgelerin bir sayfası 8, biri 2 MB diyor; ikisinin de altında
const OLD_CHUNK = 1024 * 1024;             // parça boyu ("cs") yazılmamış eski kayıtlar
const PART = 40 * CHUNK;                   // büyük dosyanın tek istekte gelen bölümü, 75 MB (CHUNK'ın katı; istek gövdesi sınırı 100 MB)
const SERVER = 3;                          // istemciye X-Server ile söylenir; 2: arkadaş listesi bağlantıdan gelir, 3: kaldığı yerden indirme
const PROGRESS_MIN = 4 * 1024 * 1024;      // bundan küçük gönderimde "progress" yollanmaz
const PROGRESS_GAP = 2000;                 // ... ve en sık bu aralıkla, her %10'da bir (olay başına bir nesne isteği)
const MAX_FILE = 95 * 1024 * 1024;         // bölmeyi bilmeyen (0.8.9 ve öncesi) istemcide bir dosya
const MAX_FILES = 50;
const MAX_MSG = 64 * 1024;                 // maskot bilgisi (mesaj, dosya adları...) en çok bu kadar harf
const MAX_BODY = 1024 * 1024;              // JSON istekleri (dosyalar PUT ile gider)
const MAX_BOX = 900 * 1024 * 1024;         // bir kutuda bekleyen toplam (ücretsiz planda nesne başına 1 GB)
const MAX_ALL = 4096;                      // bütün kutularda bekleyen toplam, MB (ücretsiz planda hesap başına 5 GB)
const MAX_NET = 1800;                      // ... bunun bir genel IP'den gelen bölümü (kendi açtığı kimliklerle sunucuyu dolduran olmasın)
const HOUR = 60 * 60 * 1000;
const QUOTA_HOURS = 8;                     // geri verilmeyen yer bu kadar saat sonra kendiliğinden boşalır (hiçbir dosya bu kadar kalmaz)
const MAX_FRIENDS = 100;                   // her bağlanma, arkadaş başına bir istek demek
const IDLE_TTL = 10 * 60 * 1000;           // yarım kalan yükleme bu kadar hareketsizse silinir (yalnızca yer ayırtıp dolduran olmasın)
const MSG_TTL = 60 * 60 * 1000;            // teslim edilmeyen mesaj/dosya 1 saat sonra silinir
const LIFE = 6 * HOUR;                     // ... ama yüklenen ya da inen gönderim son hareketten sayılır, en çok bu kadar (QUOTA_HOURS'tan kısa)
const HOLD_TTL = 24 * 60 * 60 * 1000;      // çevrimdışı arkadaşa bırakılan mesaj bu kadar bekler
const HELD_MAX = 5;                        // bir kişiden bir kutuda bekleyen mesaj
const HELD_BOX = 50;                       // bir kutuda bekleyen bütün mesajlar
const NEWS_TTL = 7 * 24 * 60 * 60 * 1000;  // bırakılan mesajın sonucu, gönderen bağlanana dek saklanır
const RESEND_TTL = 200 * 1000;             // kaçan maskot bu süre içinde yeniden yollanır (gönderen 300 sn bekler)
const PING_DEAD = 100 * 1000;              // istemci 30-40 sn'de bir ping atar; bu kadar susan bağlantı ölüdür
const PHONE_DEAD = 15 * 60 * 1000;         // ekranı kapalı telefon ping atamaz ama gelen olay onu uyandırabilir
const CODE_TTL = 10 * 60 * 1000;           // eşleşme kodu 10 dakika geçerli
const FAIL_TTL = 60 * 60 * 1000;           // yanlış kod sayaçları bu sürede sıfırlanır
const MAX_FAILS = 10;                      // kurulum başına yanlış kod
const MAX_FAILS_IP = 100;                  // genel IP başına yanlış kod (okulda çok kişi aynı IP'den çıkar)
const ID_RE = /^[A-Za-z0-9]{8,64}$/;
const MSG_RE = /^[0-9a-f]{32}$/;
const LAN_RE = /^(?!0|127\.)\d{1,3}(\.\d{1,3}){3}:\d{1,5}$/;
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

/** Nesnenin kendi alanı mı ("constructor" gibi hazır adlar arkadaş sayılmasın). */
const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
const plain = (o) => (o && typeof o === "object" && !Array.isArray(o) ? o : {});

/** Metin ya da sayı; başkası (nesne, boş) yok sayılır. */
const str = (v) => (typeof v === "string" || typeof v === "number" ? String(v) : "");

/** İlk n harf; emoji ortadan bölünmez. */
const clip = (s, n) => [...str(s).slice(0, n * 2)].slice(0, n).join("").toWellFormed();

/** En çok 200 harflik dosya adı; uzunsa sonundaki uzantı korunur. */
function fileName(n) {
  n = str(n) || "dosya";
  if (n.length <= 200) return n;
  const ext = (n.match(/\.[^.\\/]{1,15}$/) || [""])[0];
  return clip(n, 200 - ext.length) + ext;
}

/** İstek gövdesi: her zaman düz bir nesne (bozuksa boş). Yarım emoji (tek vekil) istemcinin dosyasını bozmasın. */
async function readBody(req) {
  try {
    return plain(JSON.parse(await req.text(), (k, v) => (typeof v === "string" ? v.toWellFormed() : v)));
  } catch { return {}; }
}

/** Aynı ağı gösteren anahtar: IPv4'te adresin kendisi, IPv6'da ilk n×16 bit (aynı evdeki cihazların sonu farklıdır). */
function netKey(ip, n = 4) {
  ip = String(ip || "").toLowerCase().replace(/^::ffff:(?=\d+\.)/, "");
  if (!ip.includes(":")) return ip;
  const [head, tail] = ip.split("::");
  const h = head ? head.split(":") : [], t = tail ? tail.split(":") : [];
  while (tail !== undefined && h.length + t.length < 8) h.push("0");
  return [...h, ...t].slice(0, n).map((x) => parseInt(x, 16).toString(16)).join(":") + "::";
}

/** Söylenen kodu sunucudaki yazıma çevir: "Çiçek - KEDİ 42" → "cicek-kedi-42". */
function normalCode(s) {
  s = str(s).slice(0, 100).replace(/[ıİI]/g, "i").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  return (s.match(/[a-z]+|\d+/g) || []).join("-");
}

/** Hatayı günlüğe yaz. Hata metni kullanıcının verisini alıntılayabilir: yalnızca türü, SQLite kodu ve koddaki yeri yazılır. */
function logError(path, e) {
  const o = Object(e), code = String(o.message).match(/SQLITE_[A-Z]+/);
  const at = String(o.stack).replace(String(o.message), "").split("\n").filter((l) => /^ +at [^"'`]*:\d+:\d+\)?$/.test(l)).slice(0, 8);
  console.error(path.replace(/[A-Za-z0-9]{8,}/g, "…"), String(o.name || typeof e).slice(0, 40), code ? code[0] : "", at.join("\n"));
}

const userStub = (env, id) => env.USER.get(env.USER.idFromName(id));
const pairsStub = (env) => env.PAIRS.get(env.PAIRS.idFromName("pairs"));

const quotaStub = (env) => env.PAIRS.get(env.PAIRS.idFromName("quota"));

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
    if (req.method === "POST" && Number(req.headers.get("content-length")) > MAX_BODY) return err("istek çok büyük", 413);
    // Dosya: gönderenin kutusuna yalnızca "kime?" diye sorulur, baytlar doğrudan alıcının kutusuna akar
    // (yoksa yükleme boyunca iki nesne birden açık kalır)
    const m = (req.method === "PUT" || req.method === "GET") && url.pathname.match(/^\/send\/file\/([0-9a-f]{32})\/(\d{1,4})$/);
    try {
      if (!m) return await userStub(env, id).fetch(new Request(req, { headers: h }));
      const r = await userStub(env, id).fetch(`https://do/send/to/${m[1]}`, { headers: { "X-Id": id, "X-Token": token } });
      if (r.status !== 200) return r;
      const at = /^\?at=\d{1,12}$/.test(url.search) ? url.search : "";
      return await userStub(env, (await r.json()).to).fetch(`https://do/_/file/${id}/${m[1]}/${m[2]}${at}`,
        { method: req.method, body: req.body });
    } catch (e) {                          // günlük sınır doldu ya da nesne aşırı yüklü
      logError(url.pathname, e);
      return err("sunucu şu an yanıt veremiyor, biraz sonra dene", 503);
    }
  },
};

// ------------------------------------------------------------------ bir kurulumun posta kutusu
export class User extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    // istemcinin 30 sn'de bir gönderdiği "ping"e nesneyi uyandırmadan "pong" denir
    this.ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
    this.joining = 0;                      // sonucu beklenen kod denemeleri
    this.uploading = new Map();            // şu an yüklenen dosyalar: "msgId:sıra" → {k: yazılan parça}
    this.busy = new Map();                 // msgId → yükleme ya da indirmenin son hareketi
    this.fetching = new Set();             // indirilmeye başlanan gelen maskotlar
    this.acking = new Set();               // onayı işlenen gelen maskotlar
    this.told = new Map();                 // msgId → son "progress": {at, done}
  }

  async fetch(req) {
    const url = new URL(req.url);
    const p = url.pathname;
    try {
      if (p.startsWith("/_/")) return await this.internal(req, p);
      if (!(await this.authed(req))) return err("anahtar yanlış", 403);
      return await this.external(req, p);
    } catch (e) {
      logError(p, e);                      // ayrıntı günlükte kalsın, istemciye gitmesin
      if (String(e && e.message).includes("SQLITE_FULL")) return err("sunucudaki kutu dolu, biraz sonra dene", 507);
      return err("sunucuda hata oldu, biraz sonra dene", 500);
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

  /** Canlı bağlantılar, en son ses gelen (ping ya da bağlanma) önde. Ağı değişen ya da uyuyan
   *  bilgisayarın bağlantısı kapanmadan ölür: uzun süredir ping gelmediyse sayılmaz. */
  sockets(except) {
    const live = [];
    for (const ws of this.ctx.getWebSockets()) {
      if (ws === except || ws.readyState !== 1) continue;
      const { at = 0, dead = PING_DEAD } = ws.deserializeAttachment() || {};
      const ping = this.ctx.getWebSocketAutoResponseTimestamp(ws);
      const seen = Math.max(at, ping ? ping.getTime() : 0);
      if (Date.now() - seen < dead) live.push({ ws, seen });
    }
    return live.sort((a, b) => b.seen - a.seen).map((x) => x.ws);
  }
  online(except) { return this.sockets(except).length > 0; }

  /** Ölü bağlantıları kapat; kapanan oldu mu? */
  sweep() {
    const live = new Set(this.sockets());
    const dead = this.ctx.getWebSockets().filter((w) => w.readyState === 1 && !live.has(w));
    for (const w of dead) try { w.close(1001, "ses yok"); } catch { /* zaten kapalı */ }
    return dead.length > 0;
  }

  /** Çevrimdışı mıyım? Ölü bağlantı yüzünden "çevrimiçi" görünüyorsam arkadaşlara doğrusunu da söyle. */
  offline() {
    if (this.online()) return false;
    if (this.sweep()) this.ctx.waitUntil(this.broadcastPresence());
    return true;
  }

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
    const same = !!(theirs.online && theirs.ip && mine.ip && netKey(theirs.ip) === netKey(mine.ip));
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

  /** Bir dosyanın ilk n parçasını sil (anahtarlar hesapla bulunur: list() parçaların içeriğini de belleğe alırdı). */
  async dropChunks(msgId, i, n) {
    for (let k = 0; k < n; k += 128) {
      await this.ctx.storage.delete(Array.from({ length: Math.min(128, n - k) }, (_, j) => `c:${msgId}:${i}:${k + j}`));
    }
  }

  async deleteMsg(msgId, rec) {
    // süren yükleme dursun, yazdıklarını kendi siler
    for (const i of rec.msg.files.keys()) { const job = this.uploading.get(`${msgId}:${i}`); if (job) job.stop = true; }
    // yarım dosyada kaç parça olduğu bilinmez: en küçük parça boyuna göre say (olmayanı silmek zararsız)
    for (const [i, f] of rec.msg.files.entries()) await this.dropChunks(msgId, i, rec.chunks[i] ?? Math.ceil(f.size / OLD_CHUNK));
    const had = await this.ctx.storage.delete(`in:${msgId}`);        // aynı anda gelen ikinci onay yeri bir daha boşaltmasın
    this.fetching.delete(msgId);
    this.told.delete(msgId);
    this.busy.delete(msgId);
    if (had && rec.quota) this.ctx.waitUntil(call(quotaStub(this.env), "/_/release", rec.quota).catch(() => {}));   // olmazsa saati gelince boşalır
  }

  async ensureAlarm(due = Date.now() + MSG_TTL) {
    const at = await this.ctx.storage.getAlarm();
    if (!at || at > due) await this.ctx.storage.setAlarm(due);
  }

  /** Verilen önekle başlayan kayıtlar; hepsi birden belleğe alınmaz. */
  async *records(prefix) {
    for (let startAfter; ;) {
      const page = await this.ctx.storage.list({ prefix, limit: 100, ...(startAfter && { startAfter }) });
      yield* page;
      if (page.size < 100) return;
      startAfter = [...page.keys()].at(-1);
    }
  }

  /** Süresi geçmiş (teslim edilmemiş) gelen ve giden kayıtları temizle; sıradaki süre dolunca yine uyan. */
  async alarm() {
    try { await this.cleanup(); } catch (e) { logError("alarm", e); throw new Error("alarm"); }     // Cloudflare yeniden dener
  }

  async cleanup() {
    const now = Date.now();
    let next = Infinity;
    for await (const [k, v] of this.records("in:")) {
      const end = v.held ? v.at + HOLD_TTL
        : Math.min(Math.max(v.at, v.seen || 0, v.sentAt || 0, this.busy.get(k.slice(3)) || 0) + (v.ready ? MSG_TTL : IDLE_TTL), v.at + LIFE);
      if (end <= now) {
        // onayı hiç gelmemiş ama bağlantısına yollanmış mesaj görülmüştür (eski istemci onayı bir kez dener)
        if (v.held && v.pushed) await call(userStub(this.env, v.from), "/_/sent", { msgId: k.slice(3), ok: true }).catch(() => {});
        await this.deleteMsg(k.slice(3), v);
      } else next = Math.min(next, end);
    }
    for await (const [k, v] of this.records("out:")) {
      const end = v.at + (!v.held ? (v.parts ? LIFE : MSG_TTL) : v.ok === undefined ? HOLD_TTL + MSG_TTL : NEWS_TTL);    // + : alıcının kutusundan önce silinmesin
      if (end > now) { next = Math.min(next, end); continue; }
      if (v.held && v.ok === undefined) {                    // bırakılan mesajı alan olmadı
        await this.ctx.storage.put(k, { ...v, ok: false, at: now });
        this.push({ type: "sent", msgId: k.slice(4), ok: false });
        next = Math.min(next, now + NEWS_TTL);
      } else await this.ctx.storage.delete(k);
    }
    if (next < Infinity) await this.ctx.storage.setAlarm(next);
  }

  mascotEvent(msgId, rec, name) {
    return JSON.stringify({ type: "mascot", msgId, from: rec.from, name: name || "", msg: rec.msg });
  }

  /** Yeni bağlanana, bağlantısı yokken (ya da ölüyken) kaçan olayları yolla. İstemciler tanımadığı "sent"i yok sayar. */
  async resend(ws, proto) {
    const done = [];
    for await (const [k, v] of this.records("out:")) {
      if (v.ok === undefined) continue;
      ws.send(JSON.stringify({ type: "sent", msgId: k.slice(4), ok: v.ok }));
      if (!v.held) done.push(k);           // bırakılan mesajın sonucu süresi dolana dek her bağlanışta gider: kaçmasın
    }
    for (let i = 0; i < done.length; i += 128) await this.ctx.storage.delete(done.slice(i, i + 128));
    const fr = await this.friends(), held = [];
    for await (const [k, v] of this.records("in:")) {
      const msgId = k.slice(3);
      if (v.held) {
        // aynısını tanımayan eski istemciye yineleme kısa sürer: her bağlanışta ikizi olmasın
        if (own(fr, v.from) && (proto >= 2 || !v.pushed || Date.now() - v.pushed < RESEND_TTL)) held.push([k, v]);
      } else if (v.ready && own(fr, v.from)
          && Date.now() - v.sentAt < RESEND_TTL + (v.parts ? v.msg.files.reduce((n, f) => n + f.size, 0) / 100 : 0)     // gönderen boya göre bekler
          && (proto >= 2 || !this.fetching.has(msgId))) {     // yeni istemci aynısını tanır; eskisinde ikizi olurdu
        ws.send(this.mascotEvent(msgId, v, fr[v.from]));
      }
    }
    for (const [k, v] of held.sort((a, b) => a[1].at - b[1].at)) {                  // bırakıldıkları sırayla
      if (!v.pushed) await this.ctx.storage.put(k, { ...v, pushed: Date.now() });   // artık geri alınamaz
      ws.send(this.mascotEvent(k.slice(3), v, fr[v.from]));
    }
  }

  // ---- WebSocket (uyuyabilen)
  async webSocketMessage() { /* istemci sadece "ping" gönderir; o da otomatik yanıtlanır */ }

  async webSocketClose(ws, code) {
    try { ws.close(code === 1005 ? 1000 : code, "bye"); } catch { /* zaten kapalı */ }
    if (!this.online(ws)) await this.broadcastPresence(ws).catch((e) => logError("close", e));
  }

  async webSocketError(ws) {
    if (!this.online(ws)) await this.broadcastPresence(ws).catch((e) => logError("close", e));
  }

  // ---- istemciden gelenler
  async external(req, p) {
    const me = await this.me();
    const post = req.method === "POST";
    const body = post ? await readBody(req) : {};

    if (p === "/ws") {
      if (req.headers.get("Upgrade") !== "websocket") return err("websocket bekleniyor", 426);
      const ip = req.headers.get("X-Ip") || "", lan = req.headers.get("X-Lan") || "";
      const pres = { ip, lan: LAN_RE.test(lan) ? lan : "" };
      let name = "";
      try { name = clip(decodeURIComponent(req.headers.get("X-Name") || ""), 40); } catch { /* bozuk ad: eskisi kalsın */ }
      const was = await this.ctx.storage.get(["pres", "name"]);
      const p0 = was.get("pres") || {}, put = {};
      if (p0.ip !== pres.ip || p0.lan !== pres.lan) put.pres = pres;     // değişmediyse yazma
      if (name && name !== was.get("name")) put.name = name;
      if (Object.keys(put).length) await this.ctx.storage.put(put);
      this.sweep();
      const pair = new WebSocketPair();
      this.ctx.acceptWebSocket(pair[1]);
      const phone = (req.headers.get("User-Agent") || "").includes("Android");
      const proto = Number(req.headers.get("X-Proto")) || 1;
      pair[1].serializeAttachment({ at: Date.now(), dead: phone ? PHONE_DEAD : PING_DEAD });
      if (proto >= 2) pair[1].send(JSON.stringify({ type: "friends", friends: await this.friends() }));
      await this.resend(pair[1], proto);
      this.ctx.waitUntil(this.broadcastPresence());
      return new Response(null, { status: 101, webSocket: pair[0], headers: { "X-Server": String(SERVER) } });
    }

    if (p === "/friends") return json({ friends: await this.friends() });

    if (post && p === "/pair/create") {
      const name = clip(body.name || (await this.ctx.storage.get("name")) || "Arkadaş", 40);
      const r = await call(pairsStub(this.env), "/_/create", { id: me, name });
      return json(r.data, r.status);
    }

    if (post && p === "/pair/join") {
      if (Object.keys(await this.friends()).length >= MAX_FRIENDS) return err(`en çok ${MAX_FRIENDS} arkadaş`, 409);
      // kod tahminini zorlaştır: sonucu beklenenler de sayılır (aynı anda yüzlerce istek sınırı atlatamasın)
      const recent = async () => ((await this.ctx.storage.get("joinFails")) || []).filter((t) => t > Date.now() - FAIL_TTL);
      if ((await recent()).length + this.joining >= MAX_FAILS) return err("çok fazla yanlış kod, biraz sonra dene", 429);
      let r;
      this.joining++;
      try {
        r = await call(pairsStub(this.env), "/_/take", { code: body.code, id: me, net: netKey(req.headers.get("X-Ip"), 3) });   // IPv6: tek kişide binlerce /64 olabilir
        if (r.status === 404) await this.ctx.storage.put("joinFails", [...await recent(), Date.now()]);
      } finally { this.joining--; }
      if (r.status !== 200) return err(r.data.error || "eşleşilemedi", r.status);
      const other = r.data.id;
      const myName = clip(body.name || (await this.ctx.storage.get("name")) || "Arkadaş", 40);
      const pr = await call(userStub(this.env, other), "/_/paired", { id: me, name: myName });
      if (pr.status !== 200) return err(pr.data.error || "eşleşilemedi, yeni kod iste", 409);
      const fr = await this.friends();
      fr[other] = r.data.name;
      await this.ctx.storage.put("friends", fr);
      this.ctx.waitUntil(this.broadcastPresence());
      return json({ id: other, name: r.data.name });
    }

    if (post && p === "/unpair") {
      const fr = await this.friends();
      const fid = str(body.id);
      if (own(fr, fid)) {
        delete fr[fid];
        await this.ctx.storage.put("friends", fr);
      }
      if (ID_RE.test(fid)) await call(userStub(this.env, fid), "/_/unpaired", { id: me });
      return json({ ok: true });
    }

    if (post && p === "/send/begin") {
      const to = str(body.to);
      const fr = await this.friends();
      if (!own(fr, to)) return err("bu kişiyle eşleşme yok", 403);
      const msg = plain(body.msg);
      const files = (Array.isArray(msg.files) ? msg.files : []).map(plain)
        .map((f) => ({ ...f, name: fileName(f.name), size: Number(str(f.size) || NaN) }));   // "folder" gibi ek alanlar kalır
      if (files.length > MAX_FILES) return err(`en çok ${MAX_FILES} dosya`, 413);
      const parts = body.parts === true;
      if (!parts && files.some((f) => f.size > MAX_FILE)) return err(`bir dosya en çok ${MAX_FILE / 1048576} MB olabilir`, 413);
      if (files.some((f) => !Number.isInteger(f.size) || f.size < 0)) return err("dosya boyutu bozuk", 400);
      msg.files = files;
      if (JSON.stringify(msg).length > MAX_MSG) return err("mesaj çok uzun", 413);
      let msgId = crypto.randomUUID().replace(/-/g, "");
      const hold = body.hold === true && !files.length && !!(msg.say || msg.said);
      // bekletilecekse önce kendi kaydım: arkadaş o an bağlanıp hemen onaylarsa sonucu yazacak yer olsun
      if (hold) await this.ctx.storage.put(`out:${msgId}`, { to, at: Date.now() });
      const r = await call(userStub(this.env, to), "/_/begin", { from: me, msgId, msg, hold, parts, net: netKey(req.headers.get("X-Ip"), 3) });
      if (hold && (r.status !== 200 || r.data.msgId)) await this.ctx.storage.delete(`out:${msgId}`);
      if (r.status !== 200) return json({ error: r.data.error || "ulaşılamadı" }, r.status >= 500 ? 503 : 409);
      const held = r.data.held;                              // yoksa kayda da yanıta da yazılmaz
      msgId = r.data.msgId || msgId;                         // aynı mesaj zaten bekliyormuş
      const was = await this.ctx.storage.get(`out:${msgId}`);
      if (was?.ok === undefined) await this.ctx.storage.put(`out:${msgId}`, { to, at: Date.now(), held, parts: parts || undefined });
      await this.ensureAlarm();
      return json({ msgId, held, part: parts ? PART : undefined });
    }

    let m = p.match(/^\/send\/to\/([0-9a-f]{32})$/);       // Worker sorar: bu gönderim kime?
    if (m) {
      const out = await this.ctx.storage.get(`out:${m[1]}`);
      return out ? json({ to: out.to }) : err("gönderim yok", 404);
    }

    const msgId = MSG_RE.test(body.msgId) ? body.msgId : "yok";
    if (post && p === "/send/commit") {
      const out = await this.ctx.storage.get(`out:${msgId}`);
      if (!out) return err("gönderim yok", 404);
      if (out.ok !== undefined) return json({ ok: true });   // zaten teslim alınmış
      const r = await call(userStub(this.env, out.to), "/_/deliver", { from: me, msgId });
      if (r.data.held) await this.ctx.storage.put(`out:${msgId}`, { ...out, held: true });
      if (r.status >= 400 && r.status < 500) await this.ctx.storage.delete(`out:${msgId}`);     // 5xx: istemci yeniden dener
      return json(r.data, r.status);
    }

    if (post && p === "/send/cancel") {
      const key = `out:${msgId}`;
      let out = await this.ctx.storage.get(key);
      if (!out) return err("gönderim yok", 404);
      let r = { status: 409 };
      if (out.ok === undefined) {
        r = await call(userStub(this.env, out.to), "/_/cancel", { from: me, msgId });
        out = (await this.ctx.storage.get(key)) || out;
      }
      if (out.ok !== undefined) return json({ error: "zaten ulaşmış", ok: out.ok }, 409);
      if (r.status === 200) await this.ctx.storage.delete(key);
      return json(r.data, r.status);
    }

    m = p.match(/^\/file\/([0-9a-f]{32})\/(\d{1,4})$/);
    if (m && req.method === "GET") {
      const rec = await this.ctx.storage.get(`in:${m[1]}`);
      const i = Number(m[2]);
      if (!rec || !rec.ready || i >= rec.chunks.length) return err("dosya yok", 404);
      this.fetching.add(m[1]);
      const n = rec.chunks[i] || 0;
      const st = this.ctx.storage, sizes = rec.msg.files.map((f) => f.size), sum = (a) => a.reduce((x, y) => x + y, 0);
      const total = sum(sizes), before = sum(sizes.slice(0, i)), last = i === sizes.length - 1;
      const progress = (k) => this.progress(m[1], rec.from, before + Math.min(sizes[i], k * (rec.cs || OLD_CHUNK)), total);
      const cs = rec.cs || OLD_CHUNK, busy = () => this.busy.set(m[1], Date.now());
      const range = (req.headers.get("Range") || "").match(/^bytes=(\d{1,12})-$/), from = range ? Number(range[1]) : 0;
      if (from && from >= sizes[i]) return err("dosya o kadar uzun değil", 416);
      let k = Math.floor(from / cs), skip = from % cs;
      const stream = new ReadableStream({
        async pull(c) {
          busy();
          if (last && k === Math.max(0, n - 1)) {        // istemciler sırayla indirir: son parçayı da veriyorsak artık geri alınamaz
            const now = await st.get(`in:${m[1]}`);
            if (now && !now.got) await st.put(`in:${m[1]}`, { ...now, got: true });
          }
          if (k >= n) { c.close(); return; }
          progress(k);
          const v = await st.get(`c:${m[1]}:${i}:${k++}`);
          // indirirken silindiyse bağlantıyı kopar: istemci eksik dosyayı tam sanmasın
          if (v) { c.enqueue(skip ? new Uint8Array(v).subarray(skip) : v); skip = 0; } else c.error(new Error("dosya silindi"));
        },
        cancel: () => { this.fetching.delete(m[1]); },   // indirme koptu: yeniden bağlanınca maskot tekrar yollanabilir
      });
      return new Response(stream, { status: range ? 206 : 200, headers: { "content-type": "application/octet-stream",
        ...(range && { "content-range": `bytes ${from}-${sizes[i] - 1}/${sizes[i]}` }) } });
    }

    if (post && p === "/ack") {
      const rec = await this.ctx.storage.get(`in:${msgId}`);
      if (!rec || !rec.ready) return json({ ok: true });
      this.acking.add(msgId);
      try {
        // önce haber: gönderene ulaşılamadıysa kayıt dursun, istemci onayı yineler
        const r = await call(userStub(this.env, rec.from), "/_/sent", { msgId, ok: !!body.ok });
        if (r.status !== 200) return err("gönderene ulaşılamadı", 503);
        await this.deleteMsg(msgId, rec);
      } finally { this.acking.delete(msgId); }
      return json({ ok: true });
    }

    return err("yok", 404);
  }

  // ---- başka posta kutularından gelenler
  async internal(req, p) {
    const m = p.match(/^\/_\/file\/([A-Za-z0-9]{8,64})\/([0-9a-f]{32})\/(\d+)$/);
    if (m) return await this.receiveFile(req, m[1], m[2], Number(m[3]));
    const b = await req.json().catch(() => ({}));
    const fr = await this.friends();

    if (p === "/_/presence") {
      if (!own(fr, b.from)) return err("eşleşme yok", 403);
      if (this.online()) await this.presenceEvent(b.from, b);
      return json(await this.presence());
    }
    if (p === "/_/paired") {
      if (!own(fr, b.id) && Object.keys(fr).length >= MAX_FRIENDS) return err("arkadaşının kişi listesi dolu", 409);
      fr[b.id] = b.name || "Arkadaş";
      await this.ctx.storage.put("friends", fr);
      this.push({ type: "paired", id: b.id, name: fr[b.id] });
      return json({ ok: true });
    }
    if (p === "/_/unpaired") {
      if (!own(fr, b.id)) return json({ ok: true });
      delete fr[b.id];
      await this.ctx.storage.put("friends", fr);
      this.push({ type: "unpaired", id: b.id });
      return json({ ok: true });
    }
    if (p === "/_/begin") {
      if (!own(fr, b.from)) return err("seni arkadaşı olarak eklememiş", 403);
      let all = 0, his = 0;                  // his: aynı kişiden (mesajlar ve "görüldü" bilgileri ayrı sayılır)
      if (b.hold) for await (const [k, v] of this.records("in:")) {
        if (!v.held) continue;
        all++;
        if (v.from === b.from && !v.msg.say === !b.msg.say) his++;
        // istemci yanıtı alamayıp yinelemiş: ikinci kez bırakma
        if (v.from === b.from && v.msg.sid && v.msg.sid === b.msg.sid) return json({ ok: true, held: true, msgId: k.slice(3) });
      }
      if (this.offline()) {
        if (!b.hold) return err("çevrimdışı", 409);
        if (his >= HELD_MAX) return err(`çevrimdışı, bekleyen ${HELD_MAX} mesajın var`, 409);
        if (all >= HELD_BOX) return err("çevrimdışı, posta kutusu dolu", 409);
        const at = Date.now();
        await this.ctx.storage.put(`in:${b.msgId}`, { from: b.from, msg: { ...b.msg, held: at }, chunks: [], at, ready: true, held: true });
        await this.ensureAlarm();
        return json({ ok: true, held: true });
      }
      delete b.msg.held;                     // yalnızca sunucu yazar
      const total = b.msg.files.reduce((n, f) => n + f.size, 0);
      if (total > MAX_BOX) return err(`bir seferde en çok ${MAX_BOX / 1048576} MB gönderilebilir`, 413);
      let used = 0;                        // yeri ayrılmış ama daha yüklenmemişler de sayılır
      if (total) for await (const [, v] of this.records("in:")) used += v.msg.files.reduce((n, f) => n + f.size, 0);
      // veritabanının kendi yükü de var (tek başına 900 MB'lık gönderim sığsın)
      if (used + total > MAX_BOX || this.ctx.storage.sql.databaseSize + total > MAX_BOX * 1.05) return err("arkadaşının kutusu dolu, biraz sonra dene", 409);
      let quota;
      if (total) {                         // hesabın ortak deposunda yer ayır
        quota = { net: b.net, mb: Math.ceil(total / 1048576), hour: Math.floor(Date.now() / HOUR) };
        const q = await call(quotaStub(this.env), "/_/reserve", quota).catch(() => ({ status: 503 }));
        if (q.status === 409) return err(q.data.error, 409);
        if (q.status !== 200) quota = undefined;             // sayaca ulaşılamadı: gönderimi engelleme
      }
      await this.ctx.storage.put(`in:${b.msgId}`, {
        from: b.from, msg: b.msg, chunks: b.msg.files.map(() => null), cs: CHUNK, at: Date.now(), ready: false, quota,
        parts: b.parts || undefined, hold: b.hold || undefined,
      });
      await this.ensureAlarm(total ? Date.now() + IDLE_TTL : undefined);
      return json({ ok: true });
    }
    if (p === "/_/deliver") {
      const rec = await this.ctx.storage.get(`in:${b.msgId}`);
      if (!rec || rec.from !== b.from) return err("gönderim yok", 404);
      if (rec.ready) return json({ ok: true });              // tekrar: maskot ikinci kez gelmesin
      const why = rec.chunks.some((c) => c === null) ? "dosyalar eksik"
        : !own(fr, b.from) ? "seni arkadaşı olarak eklememiş" : this.offline() ? "çevrimdışı" : "";
      if (why) {
        if (why === "çevrimdışı" && rec.hold) {              // tam arada kapattı: mesajı beklet
          await this.ctx.storage.put(`in:${b.msgId}`, { ...rec, msg: { ...rec.msg, held: Date.now() }, at: Date.now(), ready: true, held: true });
          return json({ ok: true, held: true });
        }
        await this.deleteMsg(b.msgId, rec);
        return err(why, 409);
      }
      rec.ready = true;
      rec.sentAt = Date.now();
      await this.ctx.storage.put(`in:${b.msgId}`, rec);
      // birden çok bağlantı varsa yalnızca en taze olana: maskot iki kez gelmesin
      try { this.sockets()[0].send(this.mascotEvent(b.msgId, rec, fr[b.from])); } catch { /* koptu: bağlanınca yeniden gider */ }
      return json({ ok: true });
    }
    if (p === "/_/cancel") {
      const rec = await this.ctx.storage.get(`in:${b.msgId}`);
      if (rec && rec.from !== b.from) return err("gönderim yok", 404);
      // dosyasız maskot ulaştığı an görünür; dosyalı olan, son parçası da indiyse
      if (rec && rec.ready && (rec.got || (rec.held ? rec.pushed : !rec.msg.files.length) || this.acking.has(b.msgId))) {
        return json({ error: "çoktan ulaştı", got: rec.got }, 409);
      }
      if (rec) await this.deleteMsg(b.msgId, rec);           // indiriyorsa bağlantısı kopar, yeniden deneyince 404 görür
      return json({ ok: true });
    }
    if (p === "/_/progress") {
      const out = await this.ctx.storage.get(`out:${b.msgId}`);
      if (out && out.to === b.from) this.push({ type: "progress", msgId: b.msgId, done: b.done, total: b.total });
      return json({ ok: true });
    }
    if (p === "/_/sent") {
      // silinmez, işaretlenir: gönderenin bağlantısı o an kopuksa olay bağlanınca yeniden gider
      const out = await this.ctx.storage.get(`out:${b.msgId}`);
      if (!out) return json({ ok: true });
      await this.ctx.storage.put(`out:${b.msgId}`, { ...out, ok: !!b.ok, at: out.held ? Date.now() : out.at });
      this.push({ type: "sent", msgId: b.msgId, ok: !!b.ok });
      return json({ ok: true });
    }
    return err("yok", 404);
  }

  /** Büyük dosya inerken gönderene ne kadarının indiğini söyle (kaybolursa önemli değil). */
  progress(msgId, from, done, total) {
    if (total < PROGRESS_MIN) return;
    const t = this.told.get(msgId) || { at: 0, done: 0 };
    if (Date.now() - t.at < PROGRESS_GAP || done - t.done < total / 10) return;
    this.told.set(msgId, { at: Date.now(), done });
    this.ctx.waitUntil(this.me().then((me) => call(userStub(this.env, from), "/_/progress", { from: me, msgId, done, total })).catch(() => {}));
  }

  /** Büyük dosyanın "at" baytından başlayan bölümü. Koparsa yazılan parçalar durur, istemci {have}'den sürdürür. */
  async receivePart(req, msgId, i, rec, at) {
    const key = `in:${msgId}`, up = `${msgId}:${i}`, old = this.uploading.get(up);
    const size = rec.msg.files[i].size, cs = rec.cs;
    const have = old ? old.k : rec.chunks[i] ?? (rec.have?.[i] || 0), bytes = (k) => Math.min(size, k * cs);
    if (old) old.stop = true;                // istemci soruyorsa eski istek kopmuştur, sunucu daha fark etmemiş olabilir
    if (at === null) return json({ have: bytes(have) });
    if (at !== have * cs || (at && at >= size)) return json({ error: "yükleme kaldığı yerden sürmüyor", have: bytes(have) }, 409);
    const job = { k: have }, limit = Math.min(PART, size - at);
    this.uploading.set(up, job);
    let total = 0, bad = "";
    try {
      const reader = req.body?.getReader({ mode: "byob" });
      for (let done = !reader; !done && !job.stop;) {
        const r = await reader.readAtLeast(cs, new Uint8Array(cs)), n = r.value ? r.value.byteLength : 0;
        this.busy.set(msgId, Date.now());
        done = r.done || n < cs;
        total += n;
        if (total > limit) { bad = "dosya boyutu tutmuyor"; break; }
        if (job.stop || !n || (n < cs && at + total !== size)) break;        // yarım parça yazılmaz
        await this.ctx.storage.put(`c:${msgId}:${i}:${job.k}`, n < cs ? r.value.slice() : r.value);
        job.k++;
      }
    } finally {
      if (this.uploading.get(up) === job) {
        const now = await this.ctx.storage.get(key);
        if (now && this.uploading.get(up) === job) {
          if (bytes(job.k) === size && job.k === Math.ceil(size / cs)) now.chunks[i] = job.k;
          else now.have = { ...now.have, [i]: job.k };
          await this.ctx.storage.put(key, { ...now, seen: Date.now() });
        } else if (!now) await this.dropChunks(msgId, i, job.k);            // bu arada vazgeçildi
        this.uploading.delete(up);
      }
    }
    return bad ? err(bad, 400) : json({ ok: true, have: bytes(job.k) });
  }

  /** Gelen dosyayı parçalar hâlinde depoya yaz. Olmazsa yazdıklarını siler. */
  async receiveFile(req, from, msgId, i) {
    const key = `in:${msgId}`, up = `${msgId}:${i}`;
    const rec = await this.ctx.storage.get(key);
    if (!rec || rec.from !== from || i >= rec.chunks.length) return err("gönderim yok", 404);
    if (rec.ready) return err("dosya zaten gönderildi", 409);
    const at = new URL(req.url).searchParams.get("at");
    if (rec.parts && (at !== null || req.method === "GET")) return await this.receivePart(req, msgId, i, rec, at === null ? null : Number(at));
    if (req.method !== "PUT") return err("yok", 404);
    if (this.uploading.has(up)) return err("dosya zaten gönderildi", 409);
    const job = { k: 0 };
    this.uploading.set(up, job);
    const size = rec.msg.files[i].size, cs = rec.cs || OLD_CHUNK;
    let k = 0, total = 0;
    try {
      if (rec.chunks[i] !== null) {        // aynı dosya yeniden: eskisi geçersiz
        rec.chunks[i] = null;
        await this.ctx.storage.put(key, rec);
      }
      if (req.body) {
        const reader = req.body.getReader({ mode: "byob" });
        for (let done = false; !done && total <= size && !job.stop;) {
          const r = await reader.readAtLeast(cs, new Uint8Array(cs));
          const n = r.value ? r.value.byteLength : 0;
          this.busy.set(msgId, Date.now());
          done = r.done || n < cs;
          total += n;
          if (n && total <= size) await this.ctx.storage.put(`c:${msgId}:${i}:${k++}`, n < cs ? r.value.slice() : r.value);
        }
      }
      if (total !== size) return err(total > size ? "dosya boyutu tutmuyor" : "dosya eksik geldi", 400);
      // kayıt bu arada değişmiş olabilir (yandaki dosya bitti, gönderim silindi): tazesini güncelle
      const now = await this.ctx.storage.get(key);
      if (!now) return err("gönderim yok", 404);
      now.chunks[i] = k;
      await this.ctx.storage.put(key, now);
      k = 0;                               // başarılı: aşağıda silinecek parça yok
      return json({ ok: true, size: total });
    } finally {
      this.uploading.delete(up);
      await this.dropChunks(msgId, i, k);
    }
  }
}

// ------------------------------------------------------------------ eşleşme kodları ("pairs") ve ortak depo sayacı ("quota")
export class Pairs extends DurableObject {
  async fetch(req) {
    try { return await this.handle(req); } catch (e) {
      logError(new URL(req.url).pathname, e);
      return err("sunucuda hata oldu, biraz sonra dene", 500);
    }
  }

  async handle(req) {
    const p = new URL(req.url).pathname;
    const b = await req.json().catch(() => ({}));
    const now = Date.now(), st = this.ctx.storage;
    if (p === "/_/reserve" || p === "/_/release") {
      // tek kayıt: {saat: {ağ: MB}}. Bırakılmayan (nesne çökmüş olabilir) eski saatler atılır
      const all = (await st.get("quota")) || {}, hour = Math.floor(now / HOUR);
      let sum = 0, net = 0;
      for (const [h, nets] of Object.entries(all)) {
        if (Number(h) <= hour - QUOTA_HOURS) { delete all[h]; continue; }
        for (const [k, mb] of Object.entries(nets)) { sum += mb; if (k === b.net) net += mb; }
      }
      const nets = all[b.hour] || {}, had = own(nets, b.net) ? nets[b.net] : 0;
      if (p === "/_/reserve") {
        if (sum + b.mb > MAX_ALL || net + b.mb > MAX_NET) return err("sunucuda şu an yer yok, biraz sonra dene", 409);
        all[b.hour] = { ...nets, [b.net]: had + b.mb };
      } else {
        if (!had) return json({ ok: true });
        if (had > b.mb) nets[b.net] = had - b.mb; else delete nets[b.net];
        if (!Object.keys(nets).length) delete all[b.hour];
      }
      await st.put("quota", all);
      return json({ ok: true });
    }
    if (p === "/_/create") {
      const old = await st.get(`own:${b.id}`);               // yeni kod isteyince önceki geçersiz olur
      if (old && ((await st.get(`code:${old.code}`)) || {}).id === b.id) await st.delete(`code:${old.code}`);
      let code = "";
      for (let t = 0; t < 20 && !code; t++) {
        const w = () => WORDS[rand(WORDS.length)];
        const c = `${w()}-${w()}-${w()}-${10 + rand(90)}`;       // 30³ × 90 = 2.430.000 ihtimal
        const v = await st.get(`code:${c}`);
        if (!v || v.exp < now) code = c;
      }
      if (!code) return err("şu an kod üretilemedi, biraz sonra dene", 503);   // başkasının kodunun üstüne yazma
      const exp = now + CODE_TTL;
      await st.put({ [`code:${code}`]: { id: b.id, name: b.name, exp }, [`own:${b.id}`]: { code, exp } });
      await this.ensureAlarm();
      return json({ code, minutes: CODE_TTL / 60000 });
    }
    if (p === "/_/take") {
      // kurulum kimliği bedava olduğundan sınır genel IP'ye de konur
      const fk = `fail:${b.net}`, f = b.net ? await st.get(fk) : null;
      const n = f && f.exp > now ? f.n : 0;
      if (n >= MAX_FAILS_IP) return err("çok fazla yanlış kod, biraz sonra dene", 429);
      const key = `code:${normalCode(b.code)}`;
      const v = await st.get(key);
      if (!v || v.exp < now) {
        if (b.net) {
          await st.put(fk, { n: n + 1, exp: n ? f.exp : now + FAIL_TTL });
          await this.ensureAlarm();
        }
        return err("kod yanlış ya da süresi dolmuş", 404);
      }
      if (v.id === b.id) return err("kendi kodunu girdin", 400);               // kod boşa harcanmasın
      await st.delete([key, `own:${v.id}`]);
      return json({ id: v.id, name: v.name });
    }
    return err("yok", 404);
  }

  async ensureAlarm() {
    if (!(await this.ctx.storage.getAlarm())) await this.ctx.storage.setAlarm(Date.now() + CODE_TTL);
  }

  /** Süresi geçen kodları ve sayaçları sil. */
  async alarm() {
    try { await this.cleanup(); } catch (e) { logError("alarm", e); throw new Error("alarm"); }
  }

  async cleanup() {
    const now = Date.now();
    let left = false;
    for (const [k, v] of await this.ctx.storage.list()) {
      if (v.exp < now) await this.ctx.storage.delete(k); else left = true;
    }
    if (left) await this.ctx.storage.setAlarm(now + CODE_TTL);
  }
}
