/*
 * Bulut sunucusunun (server/src/index.js) yerel testi. Ek paket istemez (Node 22+).
 *
 *   node testler/test_sunucu.mjs            wrangler dev'i kendi başlatır, bitince kapatır (~30 sn)
 *
 * Ortam değişkenleri:
 *   WRANGLER=<...>/wrangler/bin/wrangler.js   kurulu wrangler (yoksa: npx --yes wrangler; ilki indirme yapar)
 *   KAYNAK=<klasör>                           başka bir server/ kopyasını sına (ör. düzeltmeden önceki)
 *   KAPI=8740                                 kullanılacak ilk port (dört port kullanılır)
 *   SUNUCU=http://127.0.0.1:8787              hazır açık yerel sunucu (depoya bakan ve süre bekleyen testler atlanır)
 *   node testler\test_sunucu.mjs E-11          yalnızca adında bu geçenler
 *   BUYUK=1                                   gerçek 95 MB'lık dosyayı da yolla (yavaş)
 *
 * Canlı sunucuya ASLA istek atmaz: yerel olmayan adres reddedilir.
 * Sunucu kodu değiştirilmeden, geçici bir kopyada çalışır; kopyada yalnızca süre sabitleri küçültülür ve
 * depoya bakabilmek için dışına bir sarmalayıcı (GIRIS) eklenir.
 */
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BURASI = path.dirname(fileURLToPath(import.meta.url));
const KAYNAK = path.resolve(process.env.KAYNAK || path.join(BURASI, "..", "server"));
const KAPI = Number(process.env.KAPI || 8740);
const uyu = (ms) => new Promise((r) => setTimeout(r, ms));
const yeniKimlik = () => crypto.randomUUID().replace(/-/g, "");

// ------------------------------------------------------------------ sunucuyu başlat
const GIRIS = `
import asil, { User as U, Pairs as P } from "./index.js";
const S = { istek: 0, okuma: 0, yazma: 0 };
function sar(C) {
  return class extends C {
    constructor(ctx, env) {
      super(ctx, env);
      this.asilCtx = ctx;
      const storage = new Proxy(ctx.storage, { get(t, k) {
        const v = t[k];
        if (typeof v !== "function") return v;
        return (...a) => {
          if (k === "get") S.okuma += Array.isArray(a[0]) ? a[0].length : 1;
          if (k === "getAlarm") S.okuma++;
          if (k === "put") S.yazma += typeof a[0] === "string" ? 1 : Object.keys(a[0]).length;
          if (k === "delete") S.yazma += Array.isArray(a[0]) ? a[0].length : 1;
          if (k === "setAlarm") S.yazma++;
          const r = v.apply(t, a);
          return k === "list" ? r.then((m) => { S.okuma += Math.max(1, m.size); S.bayt = Math.max(S.bayt || 0, [...m.values()].reduce((n, x) => n + (x.byteLength || 0), 0)); return m; }) : r;
        };
      } });
      Object.defineProperty(this, "ctx", { value: new Proxy(ctx, { get(t, k) {
        if (k === "storage") return storage;
        const v = t[k];
        return typeof v === "function" ? v.bind(t) : v;
      } }) });
    }
    async fetch(req) {
      const u = new URL(req.url), st = this.asilCtx.storage;
      if (u.pathname === "/_test/bak") {
        const kayit = {};
        for (const [k, v] of await st.list()) kayit[k] = v instanceof Uint8Array ? v.length : v;
        return Response.json({ kayit, soket: this.asilCtx.getWebSockets().length });
      }
      if (u.pathname === "/_test/koy") {                    // {"$bayt": "metin"}: ikili değer
        await st.put(JSON.parse(await req.text(), (k, v) => (v && v.$bayt !== undefined ? new TextEncoder().encode(v.$bayt) : v)));
        return Response.json({});
      }
      if (/^\\/_test\\/(boz|duzelt)$/.test(u.pathname)) { this.bozuk = u.pathname.endsWith("boz"); return Response.json({}); }
      if (this.bozuk) return new Response("{}", { status: 500 });       // nesneye ulaşılamıyor
      S.istek++;
      return super.fetch(req);
    }
  };
}
export class User extends sar(U) {}
export class Pairs extends sar(P) {}
export default { async fetch(req, env, ctx) {
  const u = new URL(req.url);
  if (u.pathname === "/_test/sayac") {
    const c = Response.json(S);
    Object.assign(S, { istek: 0, okuma: 0, yazma: 0, bayt: 0 });
    return c;
  }
  const m = u.pathname.match(/^\\/_test\\/(USER|PAIRS)\\/([^/]+)\\/(bak|koy|boz|duzelt)$/);
  if (!m) return asil.fetch(req, env, ctx);
  return env[m[1]].get(env[m[1]].idFromName(m[2])).fetch("https://do/_test/" + m[3],
    m[3] === "koy" ? { method: "POST", body: await req.text() } : {});
} };
`;

const acik = [];

/** KAYNAK'ın geçici kopyasını (verilen sabitleri değiştirerek) wrangler dev ile çalıştırır → adres. */
async function baslat(port, sabitler) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "maskot-sunucu-test-"));
  fs.mkdirSync(path.join(dir, "src"));
  let kod = fs.readFileSync(path.join(KAYNAK, "src", "index.js"), "utf8");
  for (const [ad, deger] of Object.entries(sabitler)) {
    kod = kod.replace(new RegExp(`^const ${ad} = [^;]+;`, "m"), `const ${ad} = ${deger};`);
  }
  fs.writeFileSync(path.join(dir, "src", "index.js"), kod);
  fs.writeFileSync(path.join(dir, "src", "giris.js"), GIRIS);
  fs.writeFileSync(path.join(dir, "wrangler.toml"),
    fs.readFileSync(path.join(KAYNAK, "wrangler.toml"), "utf8").replace("src/index.js", "src/giris.js"));
  const args = ["dev", "--local", "--ip", "127.0.0.1", "--port", String(port), "--inspector-port", String(port + 1),
    "--persist-to", path.join(dir, "veri"), "--log-level", "error"];
  const env = { ...process.env, WRANGLER_SEND_METRICS: "false", WRANGLER_HIDE_BANNER: "true", CI: "1",
    X_LOCAL_EXPLORER: "false", X_LOCAL_OBSERVABILITY: "false" };        // izleme eki yerelde her şeyi yavaşlatıyor
  const p = process.env.WRANGLER ? spawn(process.execPath, [process.env.WRANGLER, ...args], { cwd: dir, env })
    : spawn(`npx --yes wrangler ${args.map((a) => `"${a}"`).join(" ")}`, { cwd: dir, env, shell: true });
  const s = { url: `http://127.0.0.1:${port}`, p, dir, gunluk: "" };
  acik.push(s);
  p.stdout.on("data", (d) => { s.gunluk += d; });
  p.stderr.on("data", (d) => { s.gunluk += d; });
  for (const son = Date.now() + 120000; Date.now() < son && p.exitCode === null; await uyu(200)) {
    try { if ((await fetch(s.url + "/")).ok) return s; } catch { /* daha açılmadı */ }
  }
  throw new Error("wrangler dev başlamadı:\n" + s.gunluk);
}

async function hepsiniKapat() {
  for (const s of acik.splice(0)) {                  // yalnızca kendi başlattığımız süreç ağacı
    if (process.platform === "win32") spawnSync("taskkill", ["/PID", String(s.p.pid), "/T", "/F"], { stdio: "ignore" });
    else s.p.kill("SIGTERM");
    for (let i = 0; i < 20; i++) {                   // Windows dosyaları süreç kapandıktan biraz sonra bırakır
      await uyu(250);
      try { fs.rmSync(s.dir, { recursive: true, force: true }); break; } catch { /* daha bırakmadı */ }
    }
  }
}

// ------------------------------------------------------------------ istemci
/** Ham HTTP isteği: yol olduğu gibi gider (kodlanmış yol, çift eğik çizgi). */
function ham(url, yontem, yol, basliklar = {}, govde = null) {
  const u = new URL(url);
  return new Promise((coz, red) => {
    const r = http.request({ host: u.hostname, port: u.port, method: yontem, path: yol, headers: basliklar }, (res) => {
      const p = [];
      res.on("data", (d) => p.push(d));
      res.on("error", red);
      res.on("end", () => {
        const veri = Buffer.concat(p);
        let j = null;
        try { j = JSON.parse(veri); } catch { /* JSON değil */ }
        coz({ durum: res.statusCode, metin: veri.toString().slice(0, 300), veri, j });
      });
    });
    r.on("error", red);
    if (govde) r.write(govde);
    r.end();
  });
}

let sayacIP = 0;
class Istemci {
  constructor(sv, ad = "Ali", o = {}) {
    this.url = sv.url; this.ad = ad; this.olaylar = [];
    this.id = o.id || yeniKimlik(); this.token = o.token || yeniKimlik() + yeniKimlik();
    this.ip = o.ip || `10.9.${++sayacIP >> 8}.${sayacIP & 255}`; this.lan = o.lan ?? "192.168.1.5:5050";
    this.ua = o.ua || "AgMaskotu/0.8.8";
  }
  basliklar(ek) {
    return { "X-Id": this.id, "X-Token": this.token, "User-Agent": this.ua, "CF-Connecting-IP": this.ip, ...ek };
  }
  istek(yontem, yol, govde, ek) {
    if (govde === undefined) return ham(this.url, yontem, yol, this.basliklar(ek));
    const v = govde instanceof Uint8Array ? govde : Buffer.from(typeof govde === "string" ? govde : JSON.stringify(govde));
    return ham(this.url, yontem, yol, this.basliklar({ "Content-Type": "application/json", "Content-Length": v.length, ...ek }), v);
  }
  post(yol, govde = {}) { return this.istek("POST", yol, govde); }
  baglan(ek) {
    const u = new URL(this.url);
    return new Promise((coz, red) => {
      const r = http.request({ host: u.hostname, port: u.port, path: "/ws", headers: this.basliklar({
        Connection: "Upgrade", Upgrade: "websocket", "Sec-WebSocket-Version": "13",
        "Sec-WebSocket-Key": crypto.randomBytes(16).toString("base64"),
        "X-Name": encodeURIComponent(this.ad), "X-Lan": this.lan, ...ek }) });
      r.on("upgrade", (res, s, tampon) => {
        const b = { kapandi: false, basliklar: res.headers };
        const oku = () => {
          while (tampon.length >= 2) {
            let n = tampon[1] & 127, o = 2;
            if (n === 126) { if (tampon.length < 4) return; n = tampon.readUInt16BE(2); o = 4; }
            else if (n === 127) { if (tampon.length < 10) return; n = Number(tampon.readBigUInt64BE(2)); o = 10; }
            if (tampon.length < o + n) return;
            const op = tampon[0] & 15, t = tampon.subarray(o, o + n).toString();
            tampon = tampon.subarray(o + n);
            if (op === 1) this.olaylar.push(t === "pong" ? { type: "pong" } : JSON.parse(t));
            if (op === 8) { b.kapandi = true; s.end(); }
          }
        };
        s.on("data", (d) => { tampon = Buffer.concat([tampon, d]); oku(); });
        s.on("close", () => { b.kapandi = true; });
        s.on("error", () => { b.kapandi = true; });
        const yolla = (op, d) => {                  // istemci çerçevesi maskelenir
          const m = crypto.randomBytes(4);
          s.write(Buffer.concat([Buffer.from([0x80 | op, 0x80 | d.length]), m, Buffer.from(d.map((x, i) => x ^ m[i % 4]))]));
        };
        b.ping = () => yolla(1, Buffer.from("ping"));
        b.kapat = () => yolla(8, Buffer.from([3, 232]));
        b.kopar = () => s.destroy();
        this.ws = b;
        oku();
        coz(b);
      });
      r.on("response", (res) => { res.resume(); red(new Error("el sıkışma " + res.statusCode)); });
      r.on("error", red);
      r.end();
    });
  }
  async bekle(tur, kosul = () => true, ms = 4000) {
    for (const son = Date.now() + ms; ; await uyu(10)) {
      const e = this.olaylar.find((x) => x.type === tur && kosul(x));
      if (e || Date.now() > son) return e || null;
    }
  }
  say(tur, kosul = () => true) { return this.olaylar.filter((x) => x.type === tur && kosul(x)).length; }
}

async function esles(a, b) {
  const k = await a.post("/pair/create", { name: a.ad });
  const r = await b.post("/pair/join", { code: k.j.code, name: b.ad });
  esit(r.durum, 200, "eşleşme");
}
async function cift(sv, o1, o2) {
  const a = new Istemci(sv, "Ali", o1), b = new Istemci(sv, "Ayşe", o2);
  await Promise.all([a.baglan(), b.baglan()]);
  await esles(a, b);
  return [a, b];
}
const basla = (a, b, files = [], msg = {}) => a.post("/send/begin", { to: b.id, msg: { type: "mascot", owner: a.id, ...msg, files } });
async function gonder(a, b, dosyalar = [], msg = {}) {
  const r = await basla(a, b, dosyalar.map((d, i) => ({ name: `d${i}.bin`, size: d.length })), msg);
  esit(r.durum, 200, "begin");
  for (const [i, d] of dosyalar.entries()) esit((await a.istek("PUT", `/send/file/${r.j.msgId}/${i}`, d)).durum, 200, "dosya");
  const c = await a.post("/send/commit", { msgId: r.j.msgId });
  esit(c.durum, 200, "commit");
  return r.j.msgId;
}
const bak = async (sv, id, tur = "USER") => (await fetch(`${sv.url}/_test/${tur}/${id}/bak`)).json();
const koy = (sv, id, o, tur = "USER") => fetch(`${sv.url}/_test/${tur}/${id}/koy`, { method: "POST", body: JSON.stringify(o) });

// ------------------------------------------------------------------ testler
function esit(x, y, ne = "") {
  const a = JSON.stringify(x), b = JSON.stringify(y);
  if (a !== b) throw new Error(`${ne ? ne + ": " : ""}beklenen ${b}, gelen ${a}`);
}
function dogru(x, ne) { if (!x) throw new Error(ne); }

const testler = [];
/** o.kisa: süreleri küçültülmüş sunucuda; o.depo: depoya bakar (hazır SUNUCU'da atlanır); o.tek: yalnız çalışır. */
const test = (ad, fn, o = {}) => testler.push({ ad, fn, ...o });

test("Kimlik: anahtar uzunluğu, biçim, yanlış anahtar, sahiplenme", async (sv) => {
  for (const [n, durum] of [[15, 401], [16, 200], [128, 200], [129, 401]]) {
    esit((await new Istemci(sv, "x", { token: "t".repeat(n) }).istek("GET", "/friends")).durum, durum, `anahtar ${n}`);
  }
  for (const id of ["kisa", "x".repeat(65), "bosluk var12", "nokta.nokta"]) {
    esit((await new Istemci(sv, "x", { id }).istek("GET", "/friends")).durum, 401, id);
  }
  const a = new Istemci(sv);
  await a.istek("GET", "/friends");
  const r = await Promise.all(["GET /friends", "POST /pair/create", "POST /ack"].map((x) =>
    new Istemci(sv, "hırsız", { id: a.id }).istek(x.split(" ")[0], x.split(" ")[1], x[0] === "P" ? {} : undefined)));
  esit(r.map((x) => x.durum), [403, 403, 403]);
  let hata = ""; await new Istemci(sv, "hırsız", { id: a.id }).baglan().catch((e) => { hata = e.message; });
  esit(hata, "el sıkışma 403");
});
test("İç yollara (/_/) dışarıdan girilemiyor", async (sv) => {
  const a = new Istemci(sv);
  for (const y of ["/_/presence", "//_/presence", "/%5F/presence", "/%5f%2fpresence", "/x/../_/presence", "/_//presence", "/_/file/aaaaaaaa/" + "0".repeat(32) + "/0", "/_"]) {
    for (const yontem of ["GET", "POST", "PUT"]) esit((await a.istek(yontem, y, yontem === "GET" ? undefined : { from: a.id })).durum, 404, `${yontem} ${y}`);
  }
});
test("X-Ip dışarıdan verilemiyor", async (sv) => {
  const a = new Istemci(sv, "x", { ip: "5.5.5.5" });
  await a.baglan({ "X-Ip": "9.9.9.9" });
  esit((await bak(sv, a.id)).kayit.pres.ip, "5.5.5.5");
}, { depo: true });
test("Tarayıcıdan (başlıksız, Origin'li) istek kabul edilmiyor", async (sv) => {
  const r = await ham(sv.url, "OPTIONS", "/friends", { Origin: "https://kotu.example", "Access-Control-Request-Method": "GET" });
  esit(r.durum, 401);
  esit((await fetch(sv.url + "/friends", { headers: { Origin: "https://kotu.example" } })).headers.get("access-control-allow-origin"), null);
});
test("Maskot gidip geliyor: olaylar, dosya içeriği, onay", async (sv) => {
  const [a, b] = await cift(sv);
  dogru(await a.bekle("paired", (e) => e.id === b.id && e.name === "Ayşe"), "paired olayı");
  dogru(await a.bekle("presence", (e) => e.id === b.id && e.online), "presence olayı");
  esit((await b.istek("GET", "/friends")).j.friends, { [a.id]: "Ali" });
  const d = [crypto.randomBytes(3 * 1048576 + 17), Buffer.alloc(0), crypto.randomBytes(1048576), Buffer.from("ğüş")];
  const id = await gonder(a, b, d, { say: "selam 👋", say_id: "abc", y: 0.5 });
  const e = await b.bekle("mascot", (x) => x.msgId === id);
  esit([e.from, e.name, e.msg.say, e.msg.say_id, e.msg.y, e.msg.files.map((f) => f.size)], [a.id, "Ali", "selam 👋", "abc", 0.5, d.map((x) => x.length)]);
  for (const [i, x] of d.entries()) dogru((await b.istek("GET", `/file/${id}/${i}`)).veri.equals(x), `dosya ${i} bozuk`);
  esit((await a.istek("GET", `/file/${id}/0`)).durum, 404, "gönderen okuyamaz");
  esit((await b.istek("GET", `/file/${id}/4`)).durum, 404, "olmayan sıra");
  await b.post("/ack", { msgId: id, ok: true });
  esit((await a.bekle("sent", (x) => x.msgId === id)).ok, true);
  esit((await b.post("/ack", { msgId: id, ok: true })).durum, 200, "ikinci onay");
  await uyu(50);
  esit(a.say("sent", (x) => x.msgId === id), 1, "sent sayısı");
  esit((await b.istek("GET", `/file/${id}/0`)).durum, 404, "onaydan sonra silinir");
});
test("SU-01 klasör işareti (folder) karşıya ulaşıyor", async (sv) => {
  const [a, b] = await cift(sv);
  const r = await basla(a, b, [{ name: "resimler.zip", size: 3, folder: true }]);
  await a.istek("PUT", `/send/file/${r.j.msgId}/0`, Buffer.from("abc"));
  await a.post("/send/commit", { msgId: r.j.msgId });
  esit((await b.bekle("mascot")).msg.files, [{ name: "resimler.zip", size: 3, folder: true }]);
});
test("SU-02 kod tahmini: aynı anda gönderilen istekler sınırı aşamıyor", async (sv) => {
  const s = new Istemci(sv);
  const r = await Promise.all(Array.from({ length: 40 }, (_, i) => s.post("/pair/join", { code: "yok-yok-" + i })));
  esit([r.filter((x) => x.durum === 404).length, r.filter((x) => x.durum === 429).length], [10, 30], "404/429");
  esit((await s.post("/pair/join", { code: "yok-yok-1" })).durum, 429, "sonraki");
});
test("SU-02 kod tahmini: yeni kimlikler açmak sınırı aşmıyor (genel IP)", async (sv) => {
  const r = [], on = "2001:db8:" + crypto.randomBytes(2).toString("hex");      // saldırganın /48'i, her denemede başka /64
  for (let i = 0; i < 5; i++) r.push(...await Promise.all(Array.from({ length: 25 }, (_, j) => new Istemci(sv, "x", { ip: `${on}:${i}::${j}` }).post("/pair/join", { code: "yok-yok-1" }))));
  esit([r.filter((x) => x.durum === 404).length, r.filter((x) => x.durum === 429).length], [100, 25], "404/429");
  esit((await new Istemci(sv).post("/pair/join", { code: "yok-yok-1" })).durum, 404, "başka IP etkilenmez");
});
test("SU-03 onay, dosya içeriğini belleğe almadan siliyor", async (sv) => {
  const [a, b] = await cift(sv);
  const id = await gonder(a, b, [Buffer.alloc(8 * 1048576)]);
  await fetch(sv.url + "/_test/sayac");
  await b.post("/ack", { msgId: id, ok: true });
  const s = await (await fetch(sv.url + "/_test/sayac")).json();
  dogru((s.bayt || 0) < 1048576, `silmek için ${(s.bayt / 1048576).toFixed(0)} MB okundu`);
  esit(Object.keys((await bak(sv, b.id)).kayit).filter((k) => /^(c|in):/.test(k)), []);
}, { depo: true, tek: true });
test("SU-04 bağlantısı kopan alıcı, yeniden bağlanınca maskotu alıyor", async (sv) => {
  const [a, b] = await cift(sv);
  const id = await gonder(a, b, [Buffer.from("merhaba")]);   // olay eski (ölü) bağlantıya gitti
  b.ws.kopar(); b.olaylar = [];
  await b.baglan();
  dogru(await b.bekle("mascot", (e) => e.msgId === id, 1500), "maskot kayboldu");
  esit((await b.istek("GET", `/file/${id}/0`)).metin, "merhaba");
  b.ws.kopar(); b.olaylar = [];
  await b.baglan(); await uyu(300);
  esit(b.say("mascot"), 0, "indirilmeye başlanan yeniden yollanmaz");
  await b.post("/ack", { msgId: id, ok: true });
  esit((await a.bekle("sent", (e) => e.msgId === id)).ok, true);
});
test("SU-04 gönderen vazgeçtikten sonra (süre dolunca) yeniden yollanmıyor", async (sv) => {
  const [a, b] = await cift(sv);
  await gonder(a, b);
  b.ws.kopar(); b.olaylar = []; await uyu(1300);
  await b.baglan(); await uyu(300);
  esit(b.say("mascot"), 0);
}, { kisa: true });
test("SU-05 ping atmayan (ölü) bağlantı çevrimiçi sayılmıyor", async (sv) => {
  const [a, b] = await cift(sv), [c, d] = await cift(sv, {}, { ua: "AgMaskotu/0.8.8 (Android)" });
  a.olaylar = [];
  for (let i = 0; i < 5; i++) { a.ws.ping(); await uyu(400); }     // b ve d 2 sn susar
  esit((await basla(a, b)).j.error, "çevrimdışı");
  dogru(await a.bekle("presence", (e) => e.id === b.id && !e.online), "arkadaşına çevrimdışı olduğu söylenmedi");
  esit((await basla(c, d)).durum, 200, "ekranı kapalı telefon hemen çevrimdışı sayılmaz");
  esit(a.ws.kapandi, false, "ping atan açık kalır");
  await b.baglan();
  esit((await basla(a, b)).durum, 200, "yeniden bağlanınca");
}, { kisa: true });
test("SU-06 gönderen kopukken gelen onay, bağlanınca ulaşıyor", async (sv) => {
  const [a, b] = await cift(sv);
  const id = await gonder(a, b);
  a.ws.kopar(); a.olaylar = []; await uyu(200);
  await b.post("/ack", { msgId: id, ok: true });
  await a.baglan();
  esit((await a.bekle("sent", (e) => e.msgId === id, 1500))?.ok, true);
});
test("SU-07 maskot bir kez geliyor: commit iki kez, iki bağlantı", async (sv) => {
  const [a, b] = await cift(sv);
  const id = await gonder(a, b);
  esit((await a.post("/send/commit", { msgId: id })).durum, 200);
  await uyu(200);
  esit(b.say("mascot"), 1, "iki commit");
  await b.post("/ack", { msgId: id, ok: true });
  b.olaylar = []; const ilk = b.ws; await uyu(20); await b.baglan();
  const id2 = await gonder(a, b);
  await uyu(200);
  esit(b.say("mascot", (e) => e.msgId === id2), 1, "iki bağlantı");
  a.olaylar = []; ilk.kapat(); await uyu(300);
  esit(a.say("presence", (e) => !e.online), 0, "biri kapanınca çevrimdışı denmez");
  b.ws.kapat();
  dogru(await a.bekle("presence", (e) => e.id === b.id && !e.online), "ikisi de kapanınca çevrimdışı");
});
test("SU-08 indirirken silinen dosya 'tamam' gibi bitmiyor", async (sv) => {
  const [a, b] = await cift(sv);
  const id = await gonder(a, b, [Buffer.alloc(24 * 1048576, 7)]);
  const son = await new Promise((coz) => http.get(`${sv.url}/file/${id}/0`, { headers: b.basliklar() }, (res) => {
    let n = 0, ilk = true;
    res.on("data", (d) => { n += d.length; if (ilk) { ilk = false; res.pause(); b.post("/ack", { msgId: id, ok: true }).then(() => res.resume()); } });
    res.on("end", () => coz(n === 24 * 1048576 ? "tam" : "eksik ama başarılı göründü"));
    res.on("error", () => coz("koptu"));
  }));
  dogru(son !== "eksik ama başarılı göründü", son);
});
test("SU-09 dev mesaj kabul edilmiyor", async (sv) => {
  const [a, b] = await cift(sv);
  esit((await basla(a, b, [], { say: "x".repeat(70000) })).durum, 413);
  esit((await basla(a, b, [], { say: "x".repeat(3e6) })).durum, 413);
  esit((await basla(a, b, [], { say: "ş".repeat(500), mname: "x".repeat(20) })).durum, 200, "normal mesaj");
  esit((await basla(a, b, Array.from({ length: 50 }, (_, i) => ({ name: "ç".repeat(190) + i, size: 1 })))).durum, 200, "50 uzun adlı dosya");
});
test("SU-10 posta kutusu sınırsız dolmuyor", async (sv) => {
  const [a, b] = await cift(sv);
  esit((await basla(a, b, Array(10).fill({ name: "x", size: 95 * 1048576 }))).durum, 409);
  esit((await basla(a, b, Array(9).fill({ name: "x", size: 95 * 1048576 }))).durum, 200, "855 MB");
});
test("SU-11 kod Türkçe harfle, büyük harfle, boşlukla da yazılabiliyor", async (sv) => {
  const b = new Istemci(sv, "B"); await b.istek("GET", "/friends");
  const yazimlar = [["cicek-kedi-11", "çiçek-kedi-11"], ["yildiz-dag-12", "YILDIZ-DAĞ-12"], ["mavi-kedi-13", "MAVİ-KEDİ-13"], ["gunes-ruzgar-14", " Güneş - Rüzgar - 14 "],
    ["mavi-kedi-15", "mavi kedi 15"], ["tavsan-kaktus-16", "tavşan kaktüs16"], ["mavi-kedi-17", "mavi-kedi-17"]];
  await koy(sv, "pairs", Object.fromEntries(yazimlar.map(([k]) => ["code:" + k, { id: b.id, name: "B", exp: Date.now() + 60000 }])), "PAIRS");
  const r = await Promise.all(yazimlar.map(([, y]) => new Istemci(sv).post("/pair/join", { code: y })));
  esit(yazimlar.filter((_, i) => r[i].durum !== 200).map(([, y]) => y), [], "reddedilenler");
}, { depo: true });
test("SU-12 kendi kodunu girmek kodu yakmıyor", async (sv) => {
  const a = new Istemci(sv), b = new Istemci(sv);
  const k = (await a.post("/pair/create")).j.code;
  esit((await a.post("/pair/join", { code: k })).j, { error: "kendi kodunu girdin" });
  esit((await b.post("/pair/join", { code: k })).durum, 200);
  esit((await new Istemci(sv).post("/pair/join", { code: k })).durum, 404, "ikinci kullanım");
});
test("Eşleşme: yeni kod eskisini geçersiz kılar, aynı anda iki kişi giremez", async (sv) => {
  const a = new Istemci(sv);
  const k1 = (await a.post("/pair/create")).j.code, k2 = (await a.post("/pair/create")).j.code;
  dogru(k1 === k2 || (await new Istemci(sv).post("/pair/join", { code: k1 })).durum === 404, "eski kod çalışıyor");
  const r = await Promise.all(Array.from({ length: 8 }, () => new Istemci(sv).post("/pair/join", { code: k2 })));
  esit(r.filter((x) => x.durum === 200).length, 1);
});
test("Eşleşme: süresi geçen kod çalışmıyor ve siliniyor", async (sv) => {
  const a = new Istemci(sv);
  const k = (await a.post("/pair/create")).j.code;
  await uyu(1300);
  esit((await new Istemci(sv).post("/pair/join", { code: k })).durum, 404);
  for (const son = Date.now() + 6000; Date.now() < son && ("code:" + k) in (await bak(sv, "pairs", "PAIRS")).kayit;) await uyu(100);
  dogru(!(("code:" + k) in (await bak(sv, "pairs", "PAIRS")).kayit), "SU-13 eski kod depoda kaldı");
}, { kisa: true });
test("SU-13 kod üretmek bekleyen bütün kodları okumuyor", async (sv) => {
  await Promise.all(Array.from({ length: 40 }, () => new Istemci(sv).post("/pair/create")));
  await fetch(sv.url + "/_test/sayac");
  await new Istemci(sv).post("/pair/create");
  const s = await (await fetch(sv.url + "/_test/sayac")).json();
  dogru(s.okuma < 20, `${s.okuma} satır okundu`);
}, { depo: true, tek: true });
test("SU-14 bozuk X-Name bağlantıyı bozmuyor, hayalet bırakmıyor", async (sv) => {
  const a = new Istemci(sv);
  const b = await a.baglan({ "X-Name": "%E0%A4%A" }).catch(() => null);
  dogru(b, "bağlanamadı (ve sunucuda hayalet soket kaldı)");
  esit((await bak(sv, a.id)).soket, 1);
}, { depo: true });
test("SU-15 yarıda kopan, eksik ve fazla yükleme iz bırakmıyor", async (sv) => {
  const [a, b] = await cift(sv);
  const parca = async () => Object.keys((await bak(sv, b.id)).kayit).filter((k) => k.startsWith("c:")).length;
  const r = await basla(a, b, [{ name: "x", size: 5e6 }]), yol = `/send/file/${r.j.msgId}/0`;
  await new Promise((coz) => {
    const q = http.request(sv.url + yol, { method: "PUT", headers: a.basliklar({ "Content-Length": 5e6 }) });
    q.on("error", () => {}); q.on("close", coz); q.write(Buffer.alloc(3e6)); setTimeout(() => q.destroy(), 400);
  });
  for (let i = 0, bos = 0; i < 200 && bos < 5; i++) { bos = await parca() ? 0 : bos + 1; await uyu(50); }      // makine yüklüyken sunucu geç fark eder
  esit(await parca(), 0, "yarıda kopan");
  esit((await a.istek("PUT", yol, Buffer.alloc(3e6))).durum, 400, "eksik");
  esit((await a.istek("PUT", yol, Buffer.alloc(6e6)).catch(() => ({ durum: 400 }))).durum, 400, "fazla");
  esit(await parca(), 0, "eksik/fazla");
  esit((await a.istek("PUT", yol, Buffer.alloc(5e6))).durum, 200, "düzgün yeniden deneme");
  esit((await a.istek("PUT", yol, Buffer.alloc(5e6))).durum, 200, "aynı dosya iki kez");
  esit(await parca(), 3);                       // 1.966.080 baytlık parçalar (SU-46)
}, { depo: true });
test("SU-15 alınmayan maskot süresi dolunca siliniyor (sonradan gelen de zamanında)", async (sv) => {
  const [a, b] = await cift(sv);
  await gonder(a, b, [Buffer.alloc(1e6)]); await uyu(1500); await basla(a, b);
  const t = Date.now(), kalan = async (id) => Object.keys((await bak(sv, id)).kayit).filter((k) => /^(in|c|out):/.test(k));
  while (Date.now() - t < 8000 && (await kalan(b.id)).length + (await kalan(a.id)).length) await uyu(50);
  dogru(Date.now() - t < 4200, `süre 3 sn iken ${((Date.now() - t) / 1000).toFixed(1)} sn kaldı`);
}, { kisa: true });
test("SU-15 dosyası eksik gönderim commit'te siliniyor", async (sv) => {
  const [a, b] = await cift(sv);
  const r = await basla(a, b, [{ name: "x", size: 3 }, { name: "y", size: 3 }]);
  await a.istek("PUT", `/send/file/${r.j.msgId}/0`, Buffer.from("abc"));
  esit((await a.post("/send/commit", { msgId: r.j.msgId })).j, { error: "dosyalar eksik" });
  esit(Object.keys((await bak(sv, b.id)).kayit).filter((k) => /^(in|c):/.test(k)), []);
}, { depo: true });
test("SU-16 yarım emoji alıcıya bozuk gitmiyor", async (sv) => {
  const [a, b] = await cift(sv);
  const r = await a.post("/send/begin", { to: b.id, msg: { say: "x\ud83d" } });
  await a.post("/send/commit", { msgId: r.j.msgId });
  dogru((await b.bekle("mascot")).msg.say.isWellFormed(), "tek vekil (surrogate) geçti");
  const c = new Istemci(sv, "x".repeat(39) + "😀😀"); await esles(c, b);
  dogru((await b.istek("GET", "/friends")).j.friends[c.id].isWellFormed(), "ad emojinin ortasından kesildi");
});
test("SU-17 iki dosya aynı anda yüklenebiliyor", async (sv) => {
  const [a, b] = await cift(sv);
  const d = [Buffer.alloc(3e6, 1), Buffer.alloc(3e6, 2), Buffer.alloc(2e6, 3)];
  const r = await basla(a, b, d.map((x) => ({ name: "x", size: x.length })));
  await Promise.all(d.map((x, i) => a.istek("PUT", `/send/file/${r.j.msgId}/${i}`, x)));
  esit((await a.post("/send/commit", { msgId: r.j.msgId })).j, { ok: true });
  const g = await Promise.all(d.map((_, i) => b.istek("GET", `/file/${r.j.msgId}/${i}`)));
  dogru(d.every((x, i) => g[i].veri.equals(x)), "içerik karıştı");
});
test("SU-18 teslim edilen dosya sonradan değiştirilemiyor", async (sv) => {
  const [a, b] = await cift(sv);
  const id = await gonder(a, b, [Buffer.from("abc")]);
  esit((await a.istek("PUT", `/send/file/${id}/0`, Buffer.from("XYZ"))).durum, 409);
  esit((await b.istek("GET", `/file/${id}/0`)).metin, "abc");
});
test("SU-19 bozuk istekler 500 vermiyor, iç ayrıntı sızmıyor", async (sv) => {
  const [a, b] = await cift(sv);
  for (const [yol, g] of [["/pair/create", "null"], ["/pair/join", "null"], ["/pair/join", "{bozuk"], ["/pair/join", { code: { a: 1 } }], ["/send/begin", []], ["/send/begin", { to: { a: 1 } }],
    ["/send/begin", { to: b.id, msg: { files: "abc" } }], ["/send/begin", { to: b.id, msg: { files: [null] } }], ["/send/begin", { to: b.id, msg: "metin" }],
    ["/send/begin", { to: b.id, msg: { files: [{ name: "x", size: 1.5 }] } }], ["/send/begin", { to: b.id, msg: { files: [{ name: "x", size: "abc" }] } }],
    ["/send/commit", { msgId: { a: 1 } }], ["/send/commit", { msgId: "x".repeat(5000) }], ["/ack", { msgId: null }], ["/unpair", { id: 5 }],
    ...["/send/begin", "/unpair", "/pair/create", "/pair/join"].map((y) => [y, { to: { toString: 1 }, id: { toString: 1 }, name: { toString: 1 }, code: { toString: 1 } }]),
    ["/send/begin", { to: b.id, msg: { files: [{ name: { toString: 1 }, size: { toString: 1 } }] } }]]) {
    const r = await a.post(yol, g), ne = `${yol} ${JSON.stringify(g).slice(0, 50)}`;
    dogru(r.durum < 500, `${ne}: ${r.durum} ${r.metin}`);
    dogru(!/undefined|null|function|reading|SQLITE|Error/i.test(r.j?.error || ""), `${ne}: ${r.metin}`);
  }
});
test("SU-20 'constructor' gibi kimlikler herkesle arkadaş sayılmıyor", async (sv) => {
  const [, b] = await cift(sv), k = new Istemci(sv, "Kötü", { id: "constructor", token: "k".repeat(32) });
  esit((await k.post("/send/begin", { to: "toString", msg: {} })).durum, 403);
  await koy(sv, k.id, { friends: { [b.id]: "B" } });       // tek taraflı kalmış eşleşme
  esit((await basla(k, b)).j?.error, "seni arkadaşı olarak eklememiş");
}, { depo: true });
test("SU-21 yabancının 'eşleşmeyi kaldır' isteği karşıya ulaşmıyor", async (sv) => {
  const [a, b] = await cift(sv), y = new Istemci(sv), bos = yeniKimlik();
  await y.post("/unpair", { id: b.id }); await y.post("/unpair", { id: bos }); await uyu(100);
  esit(b.say("unpaired"), 0);
  esit((await bak(sv, bos)).kayit, {}, "olmayan kişiye kayıt açıldı");
  await a.post("/unpair", { id: b.id });
  dogru(await b.bekle("unpaired", (e) => e.id === a.id), "gerçek silme ulaşmadı");
  esit([(await a.istek("GET", "/friends")).j.friends, (await b.istek("GET", "/friends")).j.friends], [{}, {}]);
  esit((await basla(b, a)).durum, 403, "silinen gönderemez");
}, { depo: true });
test("SU-21 silinen kişinin yoldaki maskotu teslim edilmiyor", async (sv) => {
  const [a, b] = await cift(sv);
  const r = await basla(a, b);
  await b.post("/unpair", { id: a.id });
  dogru((await a.post("/send/commit", { msgId: r.j.msgId })).durum !== 200, "teslim edildi");
  await uyu(100); esit(b.say("mascot"), 0);
});
test("SU-22 aynı ağ: IPv4 ve IPv6 (aynı /64)", async (sv) => {
  for (const [ip1, ip2, ayni] of [["7.7.7.7", "7.7.7.7", true], ["7.7.7.7", "7.7.7.8", false], ["2a02:e0:1:2:aaaa::1", "2a02:00e0:1:2:bbbb:0:0:9", true], ["2a02:e0:1:2::1", "2a02:e0:1:3::1", false]]) {
    const [a, b] = await cift(sv, { ip: ip1 }, { ip: ip2, lan: "192.168.1.9:5051" });
    const e = await a.bekle("presence", (x) => x.id === b.id && x.online);
    esit([e.same_net, e.lan], [ayni, ayni ? "192.168.1.9:5051" : ""], `${ip1} ${ip2}`);
  }
});
test("SU-23 yerel adres alanı (X-Lan) yalnızca IPv4:port", async (sv) => {
  for (const [lan, son] of [["127.0.0.1:5050", ""], ["kotu.example:80", ""], ["10.0.0.5:5050", "10.0.0.5:5050"]]) {
    const [a, b] = await cift(sv, { ip: "8.8.8.8" }, { ip: "8.8.8.8", lan });
    esit((await a.bekle("presence", (x) => x.id === b.id && x.online)).lan, son, lan);
  }
});
test("SU-24 uzun dosya adının uzantısı korunuyor", async (sv) => {
  const [a, b] = await cift(sv);
  const r = await basla(a, b, [{ name: "ş".repeat(230) + ".jpeg", size: 0 }]);
  await a.istek("PUT", `/send/file/${r.j.msgId}/0`, Buffer.alloc(0)); await a.post("/send/commit", { msgId: r.j.msgId });
  const ad = (await b.bekle("mascot")).msg.files[0].name;
  esit([ad.length, ad.slice(-5)], [200, ".jpeg"]);
});
test("SU-25 arkadaş sayısı sınırlı (iki tarafta da)", async (sv) => {
  const a = new Istemci(sv), b = new Istemci(sv), dolu = Object.fromEntries(Array.from({ length: 100 }, () => [yeniKimlik(), "x"]));
  await a.istek("GET", "/friends"); await koy(sv, a.id, { friends: dolu });
  esit((await a.post("/pair/join", { code: (await b.post("/pair/create")).j.code })).durum, 409, "giren dolu");
  esit((await b.post("/pair/join", { code: (await a.post("/pair/create")).j.code })).durum, 409, "kodu veren dolu");
  esit((await b.istek("GET", "/friends")).j.friends, {}, "yarım eşleşme kaldı");
}, { depo: true });
test("Sınırlar: 50 dosya, 95 MB, eksi boyut", async (sv) => {
  const [a, b] = await cift(sv), M = 95 * 1048576;
  const d = (n, size) => Array(n).fill({ name: "x", size });
  esit([(await basla(a, b, d(51, 1))).durum, (await basla(a, b, d(1, M + 1))).durum, (await basla(a, b, d(1, M))).durum, (await basla(a, b, d(50, 0))).durum], [413, 413, 200, 200]);
  dogru((await basla(a, b, d(1, -1))).durum >= 400, "eksi boyut");
  esit((await basla(a, new Istemci(sv))).durum, 403, "arkadaş olmayan");
  b.ws.kapat(); await a.bekle("presence", (e) => !e.online);
  esit((await basla(a, b)).j.error, "çevrimdışı");
});
test("Sıra bozuk: yabancı gönderim, erken indirme, bilinmeyen kimlik", async (sv) => {
  const [a, b] = await cift(sv), y = new Istemci(sv);
  const r = await basla(a, b, [{ name: "x", size: 3 }]), id = r.j.msgId;
  esit((await y.istek("PUT", `/send/file/${id}/0`, Buffer.from("abc"))).durum, 404, "yabancı yükleyemez");
  esit((await b.istek("PUT", `/send/file/${id}/0`, Buffer.from("abc"))).durum, 404, "alıcı yükleyemez");
  esit((await y.post("/send/commit", { msgId: id })).durum, 404, "yabancı commit");
  esit((await a.istek("PUT", `/send/file/${id}/0`, Buffer.from("abc"))).durum, 200);
  esit((await b.istek("GET", `/file/${id}/0`)).durum, 404, "commit'ten önce indirilemez");
  esit((await a.istek("PUT", `/send/file/${id}/1`, Buffer.from("abc"))).durum, 404, "olmayan sıra");
  esit((await a.istek("PUT", `/send/file/${id}/99999999999999999999`, Buffer.from("abc"))).durum, 404, "dev sıra");
  esit((await a.istek("GET", "/ws")).durum, 426, "düz /ws");
});
test("Çevrimiçi bilgisi: hızlı kopup bağlanmada son durum doğru", async (sv) => {
  const [a, b] = await cift(sv);
  for (let i = 0; i < 12; i++) {
    a.olaylar = [];
    if (i % 2) b.ws.kopar(); else b.ws.kapat();
    await b.baglan(); await uyu(250);
    const p = a.olaylar.filter((x) => x.type === "presence" && x.id === b.id);
    dogru(!p.length || p.at(-1).online, `${i}. turda çevrimdışı kaldı`);
  }
});
test("Yük: 50 istemci aynı anda", async (sv) => {
  const c = await Promise.all(Array.from({ length: 25 }, () => cift(sv)));
  const d = crypto.randomBytes(100000), t = performance.now();
  const id = await Promise.all(c.flatMap(([a, b]) => [gonder(a, b, [d]), gonder(b, a)]));
  const ms = performance.now() - t;
  await Promise.all(c.map(async ([a, b], i) => {
    const e = await b.bekle("mascot", (x) => x.msgId === id[2 * i], 10000);
    dogru((await b.istek("GET", `/file/${e.msgId}/0`)).veri.equals(d), "içerik");
    await b.post("/ack", { msgId: e.msgId, ok: true }); await a.post("/ack", { msgId: id[2 * i + 1], ok: true });
    dogru(await a.bekle("sent", (x) => x.msgId === id[2 * i], 10000), "sent"); dogru(await b.bekle("sent", (x) => x.msgId === id[2 * i + 1], 10000), "sent");
  }));
  return `50 gönderim (175 istek) ${ms.toFixed(0)} ms`;
}, { tek: true });
test("Maliyet: bir gidişin istek/okuma/yazma sayısı", async (sv) => {
  const [a, b] = await cift(sv); await uyu(200);
  const say = async () => (await fetch(sv.url + "/_test/sayac")).json();
  await gonder(a, b); await b.post("/ack", { msgId: (await b.bekle("mascot")).msgId, ok: true }); await a.bekle("sent");
  await say();
  const id = await gonder(a, b); await b.post("/ack", { msgId: id, ok: true }); await a.bekle("sent", (e) => e.msgId === id);
  const s = await say();
  b.ws.kapat(); await a.bekle("presence", (e) => !e.online); await uyu(100); await say();
  await b.baglan(); await uyu(300);
  const y = await say();
  dogru(s.istek <= 6 && s.yazma <= 6, JSON.stringify(s));
  return `dosyasız gidiş: ${s.istek} nesne isteği, ${s.yazma} yazma, ${s.okuma} okuma; yeniden bağlanma: ${y.istek} istek, ${y.yazma} yazma`;
}, { depo: true, tek: true });
test("Büyük: gerçek 95 MB gidiyor", async (sv) => {
  const [a, b] = await cift(sv), d = Buffer.alloc(95 * 1048576, 5), t = performance.now();
  const id = await gonder(a, b, [d]), t2 = performance.now();
  dogru((await b.istek("GET", `/file/${id}/0`)).veri.equals(d), "içerik"); const t3 = performance.now();
  await b.post("/ack", { msgId: id, ok: true });
  return `yükleme ${(t2 - t | 0)} ms, indirme ${(t3 - t2 | 0)} ms, onay ${(performance.now() - t3 | 0)} ms`;
}, { tek: true, buyuk: true });
test("Büyük: aynı kutuya art arda iki kez 600 MB (bölümlü), yer boşalıyor", async (sv) => {
  await koy(sv, "quota", { quota: {} }, "PAIRS");
  const [a, b] = await cift(sv), n = 600 * 1048576, d = crypto.randomBytes(75 * 1048576), t = performance.now();
  const p = setInterval(() => { for (const x of [a, b]) x.ws.ping(); }, 20000);
  for (let tur = 0; tur < 2; tur++) {
    const r = await a.post("/send/begin", { to: b.id, parts: true, msg: { type: "mascot", files: [{ name: "x", size: n }] } });
    esit(r.durum, 200, `${tur + 1}. tur: ${r.metin}`);
    for (let at = 0; at < n;) {
      const x = await a.istek("PUT", `/send/file/${r.j.msgId}/0?at=${at}`, d.subarray(0, Math.min(r.j.part, n - at)));
      esit([x.durum, x.j?.have > at], [200, true], x.metin); at = x.j.have;
    }
    esit((await a.post("/send/commit", { msgId: r.j.msgId })).durum, 200);
    const boy = await new Promise((coz, red) => http.get(`${sv.url}/file/${r.j.msgId}/0`, { headers: b.basliklar() }, (res) => {
      let k = 0; res.on("data", (v) => { k += v.length; }); res.on("end", () => coz(k)); res.on("error", red);
    }));
    esit(boy, n);
    await b.post("/ack", { msgId: r.j.msgId, ok: true });
  }
  clearInterval(p);
  console.log(`       iki tur ${((performance.now() - t) / 1000).toFixed(0)} sn`);
}, { tek: true, buyuk: true });

test("SU-41 kod üç kelime ve sayı; eski iki kelimelik kod da geçerli", async (sv) => {
  const k = (await new Istemci(sv).post("/pair/create")).j.code;
  dogru(/^[a-z]+-[a-z]+-[a-z]+-[1-9]\d$/.test(k), k);
  esit((await new Istemci(sv).post("/pair/join", { code: " " + k.toUpperCase().replaceAll("-", " ") })).durum, 200, "boşlukla ve büyük harfle");
  const b = new Istemci(sv, "B"); await b.istek("GET", "/friends");
  await koy(sv, "pairs", { "code:mavi-kum-77": { id: b.id, name: "B", exp: Date.now() + 60000 } }, "PAIRS");   // güncelleme anında bekleyen kod
  esit((await new Istemci(sv).post("/pair/join", { code: "mavi-kum-77" })).durum, 200, "iki kelimelik");
}, { depo: true });
test("SU-45 günlükte kimlik, anahtar, ad ve mesaj yok", async () => {
  const src = fs.readFileSync(path.join(KAYNAK, "src", "index.js"), "utf8");
  const yazilan = [], f = new Function("console", src.match(/function logError[\s\S]*?\n}/)[0] + "; return logError;")({ error: (...a) => yazilan.push(a.join(" ")) });
  const id = yeniKimlik(), msg = yeniKimlik();
  f(`/_/file/${id}/${msg}/3`, new TypeError(`Cannot read "Ayşe'nin gizli sözü" of ${id}`));
  f(`/send/to/${msg}`, new SyntaxError(`Unexpected token 'g', "gizli söz" is not valid JSON`));
  f("/ws", undefined);
  f("/_/begin", new SyntaxError(`Unexpected token 'g', ..."Ayse","x":gizli}" is not valid JSON`));
  f("/_/begin", new Error('ilk satır "gizli\n    at gizli söz\n    at ' + id));
  f("/_/begin", new Error("SQLITE_TOOBIG gizli"));
  dogru(yazilan[5].includes("SQLITE_TOOBIG"), yazilan[5]);
  dogru(yazilan.length === 6 && !yazilan.some((y) => y.includes(id) || y.includes(msg) || /gizli/.test(y)), yazilan.join("\n"));
  dogru(yazilan[0].includes("/_/file/…/…/3") && yazilan[0].includes("TypeError"), yazilan[0]);
  esit(src.split("console.").length - 1, 1, "günlüğe yalnızca logError yazar");
  const toml = fs.readFileSync(path.join(KAYNAK, "wrangler.toml"), "utf8");
  dogru(/\[observability\]\s+enabled = true/.test(toml) && /\[observability\.logs\]\s+invocation_logs = false/.test(toml), "wrangler.toml");
});
test("SU-46 güncellemeden önce kalan 1 MB parçalı kayıtlar okunuyor ve siliniyor", async (sv) => {
  const [a, b] = await cift(sv), id = yeniKimlik(), id2 = yeniKimlik(), M = 1048576;
  const eski = (id, chunks, ready) => ({ [`in:${id}`]: { from: a.id, msg: { type: "mascot", files: [{ name: "x", size: 2 * M + 3 }] }, chunks, at: Date.now(), sentAt: Date.now(), ready } });
  const d = ["a".repeat(M), "b".repeat(M), "son"];
  await koy(sv, a.id, { [`out:${id}`]: { to: b.id, at: Date.now() }, [`out:${id2}`]: { to: b.id, at: Date.now() } });
  await koy(sv, b.id, { ...eski(id, [3], true), ...Object.fromEntries(d.map((x, k) => [`c:${id}:0:${k}`, { $bayt: x }])) });
  esit((await b.istek("GET", `/file/${id}/0`)).veri.toString() === d.join(""), true, "içerik");
  await b.post("/ack", { msgId: id, ok: true });
  // yarısı yüklenmişken sunucu güncellendi: kalan yeniden yüklenince de 1 MB'lık yazılır, silinince iz kalmaz
  await koy(sv, b.id, { ...eski(id2, [null], false), [`c:${id2}:0:0`]: { $bayt: d[0] }, [`c:${id2}:0:1`]: { $bayt: d[1] } });
  esit((await a.istek("PUT", `/send/file/${id2}/0`, Buffer.from(d.join("")))).durum, 200);
  esit((await a.post("/send/commit", { msgId: id2 })).durum, 200);
  esit((await b.istek("GET", `/file/${id2}/0`)).veri.toString() === d.join(""), true, "içerik 2");
  await b.post("/ack", { msgId: id2, ok: true });
  esit(Object.keys((await bak(sv, b.id)).kayit).filter((k) => /^(c|in):/.test(k)), []);
}, { depo: true });
test("SU-47 arkadaş listesi ilk olay olarak geliyor (yalnızca isteyen istemciye)", async (sv) => {
  const [a, b] = await cift(sv);
  esit(a.say("friends"), 0, "eski istemciye gitmez");
  await gonder(a, b); b.ws.kopar(); b.olaylar = [];
  const ws = await b.baglan({ "X-Proto": "2" });
  esit(ws.basliklar["x-server"], "3", "X-Server başlığı");
  dogru(await b.bekle("mascot"), "kaçan maskot");
  esit(b.olaylar[0], { type: "friends", friends: { [a.id]: "Ali" } }, "ilk olay");
  const y = new Istemci(sv); await y.baglan({ "X-Proto": "bozuk" }); await uyu(100);
  esit(y.say("friends"), 0, "bozuk sürüm başlığı");
});
test("Onay: gönderene haber verilemezse kayıt silinmiyor, istemci yineleyebiliyor", async (sv) => {
  const [a, b] = await cift(sv), id = await gonder(a, b, [Buffer.from("abc")]);
  await fetch(`${sv.url}/_test/USER/${a.id}/boz`);
  esit((await b.post("/ack", { msgId: id, ok: true })).durum, 503);
  await fetch(`${sv.url}/_test/USER/${a.id}/duzelt`);
  esit((await b.post("/ack", { msgId: id, ok: true })).durum, 200);
  esit((await a.bekle("sent", (e) => e.msgId === id))?.ok, true);
  esit(Object.keys((await bak(sv, b.id)).kayit).filter((k) => /^(c|in):/.test(k)), []);
}, { depo: true });

test("SU-42 ortak depo sayacı: ağ başına ve toplam sınır, onayda ve silinince boşalma", async (sv) => {
  const bakQ = async () => (await bak(sv, "quota", "PAIRS")).kayit.quota || {}, topla = (q) => Object.values(q).flatMap((n) => Object.values(n)).reduce((x, y) => x + y, 0);
  const buyuk = (n) => Array(n).fill({ name: "x", size: 95 * 1048576 }), once = 0;
  await koy(sv, "quota", { quota: {} }, "PAIRS");             // önceki testlerin bekleyenleri sayılmasın
  const kotu = [];
  for (const ip of ["66.1.1.1", "66.1.1.1", "66.1.1.1", "66.2.2.2", "66.2.2.2", "66.3.3.3"]) {
    const [a, b] = await cift(sv, { ip }); const r = await basla(a, b, buyuk(9)); kotu.push([a, b, r]);
  }
  esit(kotu.map(([, , r]) => r.durum), [200, 200, 409, 200, 200, 409], "ağ başına 1800 MB, toplam 4096 MB");
  esit(kotu[2][2].j.error, "sunucuda şu an yer yok, biraz sonra dene");
  const [c, d] = await cift(sv);
  esit((await basla(c, d)).durum, 200, "dosyasız mesaj etkilenmez");
  const id = await gonder(c, d, [Buffer.alloc(3e6)]);
  esit(topla(await bakQ()) - once, 4 * 855 + 3, "3 MB'lık gönderim");
  await d.post("/ack", { msgId: id, ok: true });
  for (const i of [0, 1, 3, 4]) await kotu[i][0].post("/send/commit", { msgId: kotu[i][2].j.msgId });     // dosyalar eksik → silinir
  for (let i = 0; i < 40 && topla(await bakQ()) !== once; i++) await uyu(50);
  esit(topla(await bakQ()), once, "hepsi geri verildi");
  const h = Math.floor(Date.now() / 3600000);
  await koy(sv, "quota", { quota: { [h - 8]: { "1.1.1.1": 4000 }, [h - 1]: { "1.1.1.1": 5 } } }, "PAIRS");
  await gonder(c, d, [Buffer.alloc(10)]);
  esit(Object.keys(await bakQ()), [String(h - 1), String(h)], "eski saat atıldı");
}, { depo: true, tek: true });

test("SU-48 vazgeçme: yüklenirken, beklerken ve indirilirken dosyalar siliniyor", async (sv) => {
  const [a, b] = await cift(sv), iz = async () => [...Object.keys((await bak(sv, b.id)).kayit), ...Object.keys((await bak(sv, a.id)).kayit)].filter((k) => /^(c|in|out):/.test(k));
  const r = await basla(a, b, [{ name: "x", size: 5e6 }, { name: "y", size: 5 }]);
  await a.istek("PUT", `/send/file/${r.j.msgId}/0`, Buffer.alloc(5e6));
  esit((await a.post("/send/cancel", { msgId: r.j.msgId })).durum, 200, "yüklenirken");
  esit(await iz(), []);
  esit((await a.istek("PUT", `/send/file/${r.j.msgId}/1`, Buffer.alloc(5))).durum, 404, "sonradan yükleme");
  const id = await gonder(a, b, [Buffer.alloc(30e6)]);
  esit((await new Istemci(sv).post("/send/cancel", { msgId: id })).durum, 404, "yabancı");
  esit((await b.post("/send/cancel", { msgId: id })).durum, 404, "alıcı");
  let iptal;
  const son = await new Promise((coz) => http.get(`${sv.url}/file/${id}/0`, { headers: b.basliklar() }, (res) => {
    let n = 0, ilk = true;
    res.on("data", (d) => { n += d.length; if (ilk) { ilk = false; res.pause(); iptal = a.post("/send/cancel", { msgId: id }); iptal.then(() => res.resume()); } });
    const bitti = async (x) => coz([(await iptal).durum, x]);
    res.on("end", () => bitti(n)); res.on("error", () => bitti("koptu"));
  }));
  esit(son, [200, "koptu"], "indirilirken");
  esit((await b.istek("GET", `/file/${id}/0`)).durum, 404);
  esit((await b.post("/ack", { msgId: id, ok: false })).durum, 200, "eski istemcinin olumsuz onayı");
  await uyu(100); esit([await iz(), a.say("sent")], [[], 0]);
  esit((await a.post("/send/cancel", { msgId: id })).durum, 404, "ikinci kez");
}, { depo: true });
test("SU-48 vazgeçme: ulaşmış maskot geri alınamaz", async (sv) => {
  const [a, b] = await cift(sv);
  const id = await gonder(a, b), id2 = await gonder(a, b, [Buffer.from("abc"), Buffer.alloc(0)]);
  esit((await a.post("/send/cancel", { msgId: id })).durum, 409, "dosyasız");
  await b.istek("GET", `/file/${id2}/0`); await b.istek("GET", `/file/${id2}/1`);
  esit((await a.post("/send/cancel", { msgId: id2 })).durum, 409, "hepsi indi");
  await b.post("/ack", { msgId: id2, ok: true });
  esit((await a.post("/send/cancel", { msgId: id2 })).j, { error: "zaten ulaşmış", ok: true }, "onaylanmış");
  // onay ile vazgeçme aynı anda: ikisinden yalnızca biri olur
  for (let i = 0; i < 10; i++) {
    const m = await gonder(a, b, [Buffer.from("abc")]);
    const [v] = await Promise.all([a.post("/send/cancel", { msgId: m }), b.istek("GET", `/file/${m}/0`).then((g) => b.post("/ack", { msgId: m, ok: g.durum === 200 }))]);
    await uyu(30);
    esit(a.say("sent", (e) => e.msgId === m && e.ok), v.durum === 200 ? 0 : 1, `${i}. tur, vazgeçme ${v.durum}`);
  }
}, { depo: true });
test("SU-48 ilerleme: gönderen kaçının indiğini görüyor", async (sv) => {
  const [a, b] = await cift(sv), t = setInterval(() => { try { b.ws.ping(); } catch { /* bitti */ } }, 400);
  setTimeout(() => clearInterval(t), 20000).unref();
  const id = await gonder(a, b, [Buffer.alloc(10e6), Buffer.alloc(20e6)]);
  await b.istek("GET", `/file/${id}/0`); await b.istek("GET", `/file/${id}/1`); await uyu(100);
  const p = a.olaylar.filter((e) => e.type === "progress" && e.msgId === id);
  dogru(p.length >= 5 && p.length <= 10 && p.every((e, i) => e.total === 30e6 && e.done < 30e6 && (!i || e.done > p[i - 1].done)), JSON.stringify(p));
  const id2 = await gonder(a, b, [Buffer.alloc(3e6)]);
  await b.istek("GET", `/file/${id2}/0`); await uyu(100);
  esit(a.say("progress", (e) => e.msgId === id2), 0, "küçük dosyada gerek yok");
}, { kisa: true });

test("E-10 çevrimdışına bırakılan mesaj: bekler, bağlanınca gider, sonucu gönderene ulaşır", async (sv) => {
  const [a, b] = await cift(sv);
  const birak = (say, ek = {}, files = []) => a.post("/send/begin", { to: b.id, hold: true, msg: { type: "mascot", say, files, ...ek } });
  const c = await birak("çevrimiçiyken", { held: 5 });
  esit(c.j.held, undefined, "çevrimiçiyse beklemez");
  await a.post("/send/commit", { msgId: c.j.msgId });
  esit((await b.bekle("mascot")).msg.held, undefined, "istemci held yazamaz");
  await b.post("/ack", { msgId: c.j.msgId, ok: true });
  b.ws.kapat(); await a.bekle("presence", (e) => !e.online); b.olaylar = [];
  esit((await basla(a, b, [], { say: "x" })).j.error, "çevrimdışı", "hold istenmediyse (eski istemci)");
  esit((await birak("dosyalı", {}, [{ name: "x", size: 3 }])).j.error, "çevrimdışı", "dosya bekletilmez");
  esit((await birak("")).j.error, "çevrimdışı", "mesajsız maskot bekletilmez");
  const t = Date.now(), r = [];
  for (let i = 0; i < 6; i++) r.push(await birak("not " + i));
  esit(r.map((x) => x.durum), [200, 200, 200, 200, 200, 409]);
  esit([r[0].j.held, r[5].j.error], [true, "çevrimdışı, bekleyen 5 mesajın var"]);
  esit((await a.post("/send/cancel", { msgId: r[4].j.msgId })).durum, 200, "geri alma");
  a.ws.kopar(); a.olaylar = [];
  await b.baglan(); await uyu(200);
  const g = b.olaylar.filter((e) => e.type === "mascot");
  esit(g.map((e) => e.msg.say), ["not 0", "not 1", "not 2", "not 3"]);
  dogru(g.every((e) => Math.abs(e.msg.held - t) < 10000 && e.name === "Ali"), "bırakılma zamanı");
  b.ws.kopar(); b.olaylar = []; await b.baglan();
  dogru(await b.bekle("mascot", (e) => e.msgId === r[0].j.msgId), "onaylanmadan koptuysa yeniden gelir");
  await b.post("/ack", { msgId: r[0].j.msgId, ok: true });
  await a.baglan();
  esit((await a.bekle("sent", (e) => e.msgId === r[0].j.msgId))?.ok, true, "gönderen kopukken alındı, bağlanınca öğrendi");
  esit((await a.post("/send/cancel", { msgId: r[1].j.msgId })).durum, 409, "gösterilmiş olabilir: geri alınamaz");
  const gordu = async () => (await b.post("/send/begin", { to: a.id, hold: true, msg: { said: "k", seen: true, files: [] } })).durum;
  a.ws.kapat(); await b.bekle("presence", (e) => !e.online);
  const s = []; for (let i = 0; i < 5; i++) s.push(await gordu());
  esit([s, (await b.post("/send/begin", { to: a.id, hold: true, msg: { say: "gerçek", files: [] } })).durum], [[200, 200, 200, 200, 200], 200], "görüldü bilgisi mesaj hakkını yemez");
  await b.post("/unpair", { id: a.id });
  esit((await birak("silinmiş")).durum, 403);
});
test("E-10 alınmayan mesajın süresi doluyor, gönderen öğreniyor", async (sv) => {
  const [a, b] = await cift(sv);
  b.ws.kapat(); await a.bekle("presence", (e) => !e.online);
  const r = await a.post("/send/begin", { to: b.id, hold: true, msg: { say: "x" } });
  esit(r.j.held, true);
  await uyu(3500);
  dogru((await bak(sv, b.id)).kayit["in:" + r.j.msgId], "sıradan sürede (3 sn) silinmez");
  const p = setInterval(() => a.ws.ping(), 400);
  const e = await a.bekle("sent", (x) => x.msgId === r.j.msgId, 12000);
  clearInterval(p);
  esit(e?.ok, false);
  esit((await bak(sv, b.id)).kayit["in:" + r.j.msgId], undefined);
  // eski istemciye (X-Proto yok) onaylamasa da kısa süre yinelenir (RESEND_TTL 1 sn), süresi dolunca "ulaştı" sayılır
  const q = setInterval(() => { try { a.ws.ping(); } catch { /* bitti */ } }, 400);
  const r2 = await a.post("/send/begin", { to: b.id, hold: true, msg: { say: "y" } });
  await b.baglan(); dogru(await b.bekle("mascot"), "gelmedi");
  await uyu(1100); b.ws.kopar(); b.olaylar = []; await b.baglan(); await uyu(200);
  esit(b.say("mascot"), 0, "her bağlanışta yinelenmez");
  b.ws.kopar(); b.olaylar = []; await b.baglan({ "X-Proto": "2" });
  dogru(await b.bekle("mascot"), "yeni istemciye yinelenir");
  esit((await a.bekle("sent", (x) => x.msgId === r2.j.msgId, 12000))?.ok, true);
  clearInterval(q);
}, { kisa: true });

test("E-11 büyük dosya: 95 MB'ı aşan yalnızca bölmeyi bilen istemciden, kutuya sığdığı kadar", async (sv) => {
  const [a, b] = await cift(sv), M = 1048576;
  const dene = (parts, ...boylar) => a.post("/send/begin", { to: b.id, parts, msg: { type: "mascot", files: boylar.map((n) => ({ name: "x", size: n * M })) } });
  esit((await dene(undefined, 96)).j, { error: "bir dosya en çok 95 MB olabilir" }, "eski istemci");
  esit((await dene(true, 901)).j.error, "bir seferde en çok 900 MB gönderilebilir");
  const r = await dene(true, 500);
  esit([r.durum, r.j.part % (1920 * 1024), r.j.part < 95 * M], [200, 0, true]);
  esit((await dene(true, 401)).j.error, "arkadaşının kutusu dolu, biraz sonra dene", "yeri ayrılmış olan da sayılır");
  await a.post("/send/cancel", { msgId: r.j.msgId });
  const s = await dene(true, 900);
  esit(s.durum, 200, "vazgeçince yer açıldı");
  await a.post("/send/cancel", { msgId: s.j.msgId });
});
test("E-11 bölümlü yükleme: koparsa kaldığı yerden sürüyor, içerik aynı, iz kalmıyor", async (sv) => {
  const [a, b] = await cift(sv), CS = 1920 * 1024, d = crypto.randomBytes(5 * CS + 777);
  const ping = setInterval(() => { try { b.ws.ping(); } catch { /* bitti */ } }, 400); setTimeout(() => clearInterval(ping), 30000).unref();
  const r = await a.post("/send/begin", { to: b.id, parts: true, msg: { type: "mascot", files: [{ name: "x", size: d.length }, { name: "bos", size: 0 }] } });
  esit(r.j.part, 3 * CS);
  const id = r.j.msgId, yol = `/send/file/${id}/0`, var_ = async () => (await a.istek("GET", yol)).j.have;
  const koy_ = (at, n, y = yol) => a.istek("PUT", `${y}?at=${at}`, d.subarray(at, at + n));
  esit(await var_(), 0);
  // 1,5 parçada kopar
  await new Promise((coz) => {
    const q = http.request(sv.url + yol + "?at=0", { method: "PUT", headers: a.basliklar({ "Content-Length": 3 * CS }) });
    q.on("error", () => {}); q.on("close", coz); q.write(d.subarray(0, 1.5 * CS)); setTimeout(() => q.destroy(), 1500);
  });
  esit(await var_(), CS, "tam yazılan parça durur, yarım olan sayılmaz");
  esit((await koy_(0, 0)).j, { error: "yükleme kaldığı yerden sürmüyor", have: CS }, "yanlış yer");
  esit((await koy_(CS, 3 * CS + 1)).durum, 400, "bölüm sınırı");
  const h = await var_();
  dogru(h % CS === 0 && h >= CS && h <= 4 * CS, `have ${h}`);
  esit((await koy_(h, 1000)).j.have, h, "parça altı yazılmaz");
  esit((await a.post("/send/commit", { msgId: "f".repeat(32) })).durum, 404);
  for (let p = h; p < d.length;) { const x = await koy_(p, Math.min(3 * CS, d.length - p)); esit([p, x.durum, x.metin], [p, 200, x.metin]); dogru(x.j.have > p, "ilerlemedi"); p = x.j.have; }
  esit((await koy_(d.length, 0)).j.have, d.length, "bitmiş dosya");
  esit((await koy_(0, 0, `/send/file/${id}/1`)).j.have, 0, "boş dosya");
  esit((await new Istemci(sv).istek("GET", yol)).durum, 404, "yabancı soramaz");
  esit((await a.post("/send/commit", { msgId: id })).durum, 200);
  dogru(await b.bekle("mascot"), "gelmedi");
  dogru((await b.istek("GET", `/file/${id}/0`)).veri.equals(d), "içerik");
  for (const n of [1, CS - 1, CS, CS + 1, 5 * CS, d.length - 1]) {
    const x = await b.istek("GET", `/file/${id}/0`, undefined, { Range: `bytes=${n}-` });
    dogru(x.durum === 206 && x.veri.equals(d.subarray(n)), `${n} baytından: ${x.durum} ${x.veri.length}`);
  }
  esit((await b.istek("GET", `/file/${id}/0`, undefined, { Range: `bytes=${d.length}-` })).durum, 416);
  await b.post("/ack", { msgId: id, ok: true });
  esit(Object.keys((await bak(sv, b.id)).kayit).filter((k) => /^(in|c):/.test(k)), []);
}, { kisa: true });
test("E-11 yüklenirken vazgeçilen büyük dosyadan iz kalmıyor; yüklenen dosyanın süresi son hareketten sayılıyor", async (sv) => {
  const [a, b] = await cift(sv), CS = 1920 * 1024, p = setInterval(() => { for (const x of [a, b]) try { x.ws.ping(); } catch { /* bitti */ } }, 400);
  const basla_ = () => a.post("/send/begin", { to: b.id, parts: true, msg: { type: "mascot", files: [{ name: "x", size: 9 * CS }] } });
  const r = await basla_(), yol = `/send/file/${r.j.msgId}/0`;
  const q = http.request(sv.url + yol + "?at=0", { method: "PUT", headers: a.basliklar({ "Content-Length": 3 * CS }) });
  q.on("error", () => {}); q.on("response", (x) => x.resume()); q.write(Buffer.alloc(2 * CS)); await uyu(700);
  esit((await a.post("/send/cancel", { msgId: r.j.msgId })).durum, 200);
  q.end(Buffer.alloc(CS));
  const izler = async () => Object.keys((await bak(sv, b.id)).kayit).filter((k) => /^(in|c):/.test(k));
  for (let i = 0, bos = 0; i < 100 && bos < 5; i++) { bos = (await izler()).length ? 0 : bos + 1; await uyu(50); }
  esit(await izler(), [], "vazgeçilen");
  // süre 3 sn, ömür 9 sn: 2 sn'de bir parça yollanan yaşar, sonra ömrü dolunca gider
  const s = await basla_(), y2 = `/send/file/${s.j.msgId}/0`, t = Date.now();
  for (let i = 0; i < 4; i++) { esit((await a.istek("PUT", `${y2}?at=${i * CS}`, Buffer.alloc(CS))).durum, 200, `${i}. bölüm`); await uyu(1800); }
  while (Date.now() - t < 20000 && (await izler()).length) await uyu(100);
  clearInterval(p);
  dogru(Date.now() - t < 12500, "ömrü dolunca silinmedi");
}, { kisa: true });

test("SU-42 aynı anda gelen onaylar yeri bir kez boşaltıyor", async (sv) => {
  await koy(sv, "quota", { quota: {} }, "PAIRS");
  const toplam = async () => Object.values((await bak(sv, "quota", "PAIRS")).kayit.quota).flatMap(Object.values).reduce((x, y) => x + y, 0);
  const [a, b] = await cift(sv), id = await gonder(a, b, [Buffer.alloc(3e6)]);
  await gonder(a, b, [Buffer.alloc(3e6)]);
  const once = await toplam();
  await Promise.all([1, 2, 3, 4].map(() => b.post("/ack", { msgId: id, ok: true }))); await uyu(200);
  esit([once, await toplam()], [6, 3]);
  const r = await basla(a, b, [{ name: "x", size: 3e6 }]);
  await b.post("/ack", { msgId: r.j.msgId, ok: true }); await uyu(100);
  dogru((await bak(sv, b.id)).kayit["in:" + r.j.msgId], "yüklenmemiş gönderim onaylanamaz");
  await a.post("/send/cancel", { msgId: r.j.msgId });
}, { tek: true, depo: true });
test("E-10 begin'de açık, commit'te kapalı: mesaj bekletiliyor; sonuç kopan bağlantıda kaybolmuyor", async (sv) => {
  const [a, b] = await cift(sv);
  const r = await a.post("/send/begin", { to: b.id, hold: true, msg: { type: "mascot", say: "x", files: [] } });
  esit(r.j.held, undefined);
  b.ws.kapat(); await a.bekle("presence", (e) => !e.online); b.olaylar = [];
  esit((await a.post("/send/commit", { msgId: r.j.msgId })).j, { ok: true, held: true });
  await b.baglan(); dogru((await b.bekle("mascot"))?.msg.held, "gelmedi");
  a.ws.kopar(); a.olaylar = [];
  await b.post("/ack", { msgId: r.j.msgId, ok: true });
  for (let i = 0; i < 2; i++) {
    await a.baglan(); esit((await a.bekle("sent", (e) => e.msgId === r.j.msgId))?.ok, true, `${i + 1}. bağlanış`);
    a.ws.kopar(); a.olaylar = [];
  }
});

// ------------------------------------------------------------------ çalıştır
const t0 = performance.now();
let gecti = 0, kaldi = 0, atlandi = 0;
async function calistir(t, sv) {
  try {
    const ek = await t.fn(sv);
    gecti++;
    console.log(`GEÇTİ  ${t.ad}${ek ? `  [${ek}]` : ""}`);
  } catch (e) {
    kaldi++;
    console.log(`KALDI  ${t.ad}\n         ${e.message}`);
  }
}
for (const sinyal of ["SIGINT", "SIGTERM"]) process.on(sinyal, () => hepsiniKapat().then(() => process.exit(130)));
try {
  let ana, kisa = null;
  if (process.env.SUNUCU) {
    const u = new URL(process.env.SUNUCU);
    if (!["localhost", "127.0.0.1", "[::1]"].includes(u.hostname)) throw new Error(`${u.hostname} yerel değil: bu test canlı sunucuda çalıştırılmaz`);
    ana = { url: u.origin };
  } else {
    [ana, kisa] = await Promise.all([baslat(KAPI, {}),
      baslat(KAPI + 2, { MSG_TTL: 3000, RESEND_TTL: 1000, CODE_TTL: 1000, PING_DEAD: 1500, PHONE_DEAD: 60000, PROGRESS_GAP: 0, HOLD_TTL: 5000, NEWS_TTL: 5000, LIFE: 9000, IDLE_TTL: 3000, PART: "3 * CHUNK" })]);
    console.log(`Kaynak: ${KAYNAK}  (sunucular ${((performance.now() - t0) / 1000).toFixed(1)} sn'de açıldı)\n`);
  }
  const olur = testler.filter((t) => {
    if (process.argv[2] && !t.ad.includes(process.argv[2])) return false;
    if (t.buyuk && !process.env.BUYUK) return false;
    if (!kisa && (t.kisa || t.depo)) { atlandi++; return false; }
    return true;
  });
  const sirada = olur.filter((t) => !t.tek);
  await Promise.all(Array.from({ length: 6 }, async () => {       // altısı birden
    for (let t; (t = sirada.shift());) await calistir(t, t.kisa ? kisa : ana);
  }));
  for (const t of olur.filter((x) => x.tek)) await calistir(t, ana);
} catch (e) {
  kaldi++;
  console.error(e.message);
} finally {
  await hepsiniKapat();
}
console.log(`\n${gecti} geçti, ${kaldi} kaldı${atlandi ? `, ${atlandi} atlandı` : ""} (${((performance.now() - t0) / 1000).toFixed(1)} sn)`);
process.exit(kaldi ? 1 : 0);
