package com.agmaskotu

import android.os.Handler
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.EOFException
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.Socket
import java.net.URL
import java.net.URLEncoder
import java.security.SecureRandom
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory
import kotlin.concurrent.thread

/** Dosyalı gönderimin gidişi: add çıkan baytlar, got karşının indirdiği (yalnızca yeni sunucu söyler). */
interface Track {
    var stopped: Boolean                      // kullanıcı vazgeçti: add hata atar, yükleme yarıda kesilir
    fun add(n: Long)
    fun got(done: Long, total: Long)
}

/**
 * İnternet üzerinden eşleşme ve gönderim (PC'deki Cloud sınıfının aynısı; sunucu: server/ klasörü).
 * Sunucuya WebSocket ile bağlı kalır (olaylar oradan gelir); istekler ve dosyalar HTTP ile gider.
 * Arkadaş aynı ağdaysa maskot yine eski yoldan, doğrudan gider.
 */
class Cloud(
    private val cfg: Config,
    private val name: String,
    private val lanAddr: () -> String,
    private val cacheDir: File,
    private val main: Handler,
    private val onEvent: (JSONObject) -> Unit,                       // ana iş parçacığında
    private val onMascot: (ev: JSONObject, files: List<File>) -> Unit, // ana iş parçacığında
) {
    private val base = Ver.CLOUD_URL
    @Volatile var connected = false
        private set
    @Volatile private var version = 1              // sunucunun X-Server'ı
    val online = ConcurrentHashMap<String, Boolean>()
    val lan = ConcurrentHashMap<String, Pair<String, Int>>()          // aynı ağdaki arkadaşın yerel adresi
    /** Karşı tarafın teslim almasını bekleyen gönderim. */
    private class Waiting(val track: Track?, @Volatile var until: Long, val done: (Boolean) -> Unit)
    private val waiting = ConcurrentHashMap<String, Waiting>()        // msgId →
    @Volatile private var running = true
    @Volatile private var sock: Socket? = null
    private val writeLock = Any()
    private val retryNow = Semaphore(0)
    @Volatile var lastError = ""                                     // son gönderim neden olmadı
        private set

    fun start() { thread(isDaemon = true, name = "maskot-bulut") { loop() } }

    fun stop() {
        running = false
        try { sock?.close() } catch (_: Exception) {}
        retryNow.release()
    }

    /** İnternet geldi ya da ağ değişti: bekleme süresini atla; eski ağdaki bağlantı ölüdür, onu da bırak. */
    fun networkChanged(reconnect: Boolean) {
        if (reconnect) thread(isDaemon = true) { try { sock?.close() } catch (_: Exception) {} }
        retryNow.release()
    }

    // ---------------------------------------------------- HTTP
    class Reply(val status: Int, val json: JSONObject) {
        val ok get() = status == 200
        val error get() = json.optString("error").ifEmpty { "sunucuya ulaşılamadı" }
    }

    private fun HttpURLConnection.auth() {
        instanceFollowRedirects = false           // gizli anahtar başka adrese gitmesin
        setRequestProperty("X-Id", cfg.cloudId)
        setRequestProperty("X-Token", cfg.token)
        setRequestProperty("User-Agent", "AgMaskotu/${Ver.APP} (Android)")
        connectTimeout = 15000
        readTimeout = 60000
    }

    /** Engelleyen çağrı: ana iş parçacığında kullanma. file: from'dan başlayan count baytı yollanır. */
    fun request(method: String, path: String, body: JSONObject? = null, file: File? = null, from: Long = 0,
                count: Long = file?.length() ?: 0, progress: ((Long) -> Unit)? = null): Reply {
        return try {
            val c = URL(base + path).openConnection() as HttpURLConnection
            c.requestMethod = method
            c.auth()
            when {
                body != null -> {
                    val b = body.toString().toByteArray()
                    c.doOutput = true
                    c.setRequestProperty("Content-Type", "application/json")
                    c.setFixedLengthStreamingMode(b.size)
                    c.outputStream.use { it.write(b) }
                }
                file != null -> {
                    c.doOutput = true
                    c.readTimeout = 300000
                    c.setRequestProperty("Content-Type", "application/octet-stream")
                    c.setFixedLengthStreamingMode(count)
                    c.outputStream.use { out -> file.inputStream().use {
                        it.channel.position(from)
                        Net.copyCounted(it, out, progress, count)
                    } }
                }
            }
            val code = c.responseCode
            val text = (if (code < 400) c.inputStream else c.errorStream)?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            c.disconnect()
            Reply(code, try { JSONObject(text.ifEmpty { "{}" }) } catch (_: Exception) { JSONObject() })
        } catch (e: Exception) {
            Reply(0, JSONObject().put("error", "sunucuya ulaşılamadı (${e.message})"))
        }
    }

    fun async(method: String, path: String, body: JSONObject?, done: ((Reply) -> Unit)? = null) {
        thread(isDaemon = true) {
            val r = request(method, path, body)
            if (done != null) main.post { done(r) }
        }
    }

    // ---------------------------------------------------- olay bağlantısı (WebSocket, RFC 6455)
    private fun loop() {
        var delay = 2000L
        while (running) {
            val started = System.currentTimeMillis()
            try {
                session()
            } catch (_: Throwable) {                 // Throwable: bozuk (aşırı iç içe) bir JSON uygulamayı kapatmasın
            } finally {
                try { sock?.close() } catch (_: Exception) {}
                sock = null
                val was = connected
                connected = false
                online.clear(); lan.clear()
                if (was) main.post { onEvent(JSONObject().put("type", "disconnected")) }
            }
            if (!running) break
            if (System.currentTimeMillis() - started > 60000) delay = 2000
            try {
                delay = if (retryNow.tryAcquire(delay, TimeUnit.MILLISECONDS)) 2000 else minOf(delay * 2, 60000)
                retryNow.drainPermits()
            } catch (_: InterruptedException) { break }
        }
    }

    private fun session() {
        val asked = System.currentTimeMillis()    // arkadaş listesi en erken bu anın hâli (sonra eklenen silinmesin)
        val url = URL(base)
        val port = if (url.port > 0) url.port else 443
        val s = if (url.protocol == "http") Socket(url.host, port)      // yalnızca testte: adres derlemeye gömülü ve https
                else SSLSocketFactory.getDefault().createSocket(url.host, port)
        sock = s
        s.soTimeout = 15000
        // düz SSLSocket sertifikanın BU sunucuya ait olduğuna bakmaz: araya giren biri gizli anahtarı alabilirdi
        (s as? SSLSocket)?.let { it.sslParameters = it.sslParameters.apply { endpointIdentificationAlgorithm = "HTTPS" } }
        val out = s.getOutputStream()
        val inp = BufferedInputStream(s.getInputStream())
        val key = Base64.encodeToString(ByteArray(16).also { SecureRandom().nextBytes(it) }, Base64.NO_WRAP)
        val req = "GET /ws HTTP/1.1\r\nHost: ${url.host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n" +
            "Sec-WebSocket-Key: $key\r\nSec-WebSocket-Version: 13\r\n" +
            "X-Id: ${cfg.cloudId}\r\nX-Token: ${cfg.token}\r\nUser-Agent: AgMaskotu/${Ver.APP} (Android)\r\n" +
            "X-Name: ${URLEncoder.encode(name, "UTF-8").replace("+", "%20")}\r\nX-Lan: ${lanAddr()}\r\nX-Proto: 2\r\n\r\n"
        out.write(req.toByteArray()); out.flush()
        val status = Net.readLine(inp)?.trim() ?: throw EOFException()
        if (status.contains(" 403")) main.post { onEvent(JSONObject().put("type", "denied")) }     // bu kimlik sunucuda başkasının
        if (!status.contains(" 101")) throw IOException("el sıkışma reddedildi: $status")
        var server = 1                             // 3: kopan indirme kaldığı yerden sürer
        while (true) {
            val l = Net.readLine(inp)?.trim() ?: throw EOFException()
            if (l.isEmpty()) break
            if (l.startsWith("x-server:", ignoreCase = true)) server = l.substringAfter(':').trim().toIntOrNull() ?: 1
        }
        version = server
        if (server < 2) {                         // 2'den beri liste ilk olay olarak gelir
            val fr = request("GET", "/friends")
            if (fr.ok) handle(JSONObject().put("type", "friends").put("friends", fr.json.optJSONObject("friends")), asked)
        }
        connected = true
        main.post { onEvent(JSONObject().put("type", "connected")) }
        settle()

        s.soTimeout = 75000                       // 30 sn'de bir ping atıyoruz; 75 sn ses yoksa bağlantı ölü
        val pinger = thread(isDaemon = true) {
            try {
                while (running && sock === s) {
                    Thread.sleep(30000)
                    send(out, 1, "ping".toByteArray())
                    settle()
                }
            } catch (_: Exception) {
                try { s.close() } catch (_: Exception) {}
            }
        }
        val msg = ByteArrayOutputStream()
        try {
            while (running) {
                val b0 = readByte(inp)
                val b1 = readByte(inp)
                val op = b0 and 0x0F
                var len = (b1 and 0x7F).toLong()
                if (len == 126L) len = ((readByte(inp) shl 8) or readByte(inp)).toLong()
                else if (len == 127L) { len = 0; repeat(8) { len = (len shl 8) or readByte(inp).toLong() } }
                if (len > 8_000_000) throw IOException("çerçeve çok büyük")
                val mask = if (b1 and 0x80 != 0) ByteArray(4).also { readFully(inp, it) } else null
                val data = ByteArray(len.toInt()).also { readFully(inp, it) }
                if (mask != null) for (i in data.indices) data[i] = (data[i].toInt() xor mask[i % 4].toInt()).toByte()
                when (op) {
                    0, 1 -> {                       // metin (ya da devamı)
                        msg.write(data)
                        if (b0 and 0x80 != 0) {
                            val text = msg.toString("UTF-8"); msg.reset()
                            if (text != "pong") try { handle(JSONObject(text), asked) }
                            catch (_: Throwable) {}         // bozuk tek bir olay bağlantıyı koparmasın
                        }
                    }
                    8 -> { try { send(out, 8, ByteArray(0)) } catch (_: Exception) {}; return }
                    9 -> send(out, 10, data)        // sunucu ping'i → pong
                }
            }
        } finally {
            pinger.interrupt()
        }
    }

    private fun readByte(inp: InputStream): Int { val b = inp.read(); if (b < 0) throw EOFException(); return b }

    private fun readFully(inp: InputStream, buf: ByteArray) {
        var off = 0
        while (off < buf.size) { val n = inp.read(buf, off, buf.size - off); if (n < 0) throw EOFException(); off += n }
    }

    /** İstemciden giden çerçeve maskelenmek zorunda. */
    private fun send(out: OutputStream, op: Int, data: ByteArray) {
        val f = ByteArrayOutputStream()
        f.write(0x80 or op)
        when {
            data.size < 126 -> f.write(0x80 or data.size)
            data.size < 65536 -> { f.write(0x80 or 126); f.write(data.size shr 8); f.write(data.size and 0xFF) }
            else -> { f.write(0x80 or 127); for (i in 7 downTo 0) f.write(((data.size.toLong() shr (8 * i)) and 0xFF).toInt()) }
        }
        val mask = ByteArray(4).also { SecureRandom().nextBytes(it) }
        f.write(mask)
        for (i in data.indices) f.write(data[i].toInt() xor mask[i % 4].toInt())
        synchronized(writeLock) { out.write(f.toByteArray()); out.flush() }
    }

    private fun handle(ev: JSONObject, asked: Long) {
        when (ev.optString("type")) {
            "presence" -> {
                val id = ev.optString("id")
                online[id] = ev.optBoolean("online")
                val addr = if (ev.optBoolean("same_net")) parseAddr(ev.optString("lan")) else null
                if (addr != null) lan[id] = addr else lan.remove(id)
                main.post { onEvent(ev) }
            }
            "sent" -> finish(ev.optString("msgId"), ev.optBoolean("ok"))
            "progress" -> waiting[ev.optString("msgId")]?.let { w ->      // karşı taraf indiriyor: yüzdesi görünsün, bekleme uzasın
                val total = ev.optLong("total"); val done = ev.optLong("done")
                w.until = maxOf(w.until, now() + patience(total - done))
                w.track?.got(done, total)
            }
            "mascot" -> thread(isDaemon = true) { download(ev) }
            "friends" -> if (ev.optJSONObject("friends") != null) {      // bozuk yanıt "hiç arkadaşın yok" sayılmasın
                ev.put("at", asked); main.post { onEvent(ev) }
            }
            "paired", "unpaired" -> main.post { onEvent(ev) }
        }
    }

    // ---------------------------------------------------- alma
    private fun download(ev: JSONObject) {
        val msgId = ev.optString("msgId")
        val known = synchronized(taken) { if (msgId in taken) true to taken[msgId] else { taken[msgId] = null; false to null } }
        if (known.first) {                         // sunucu yeniden yolladı: hâlâ iniyorsa bekle, bittiyse yalnızca yanıtla
            known.second?.let { ack(msgId, it) }
            return
        }
        val arr = ev.optJSONObject("msg")?.optJSONArray("files") ?: JSONArray()
        val dir = File(cacheDir, "in_" + UUID.randomUUID().toString().take(8))
        val files = mutableListOf<File>()
        val folders = mutableListOf<String>()
        try {
            if (arr.length() > 0) dir.mkdirs()
            val total = (0 until arr.length()).sumOf { arr.optJSONObject(it)?.optLong("size", 0)?.coerceAtLeast(0) ?: 0L }
            if (total > 0 && total > cacheDir.usableSpace / 2) throw IOException("yer yok")   // kopyalanırken iki katı yer ister
            val pace = Pace(ev.optJSONObject("msg"), total)
            for (i in 0 until arr.length()) {
                val info = arr.optJSONObject(i) ?: JSONObject()
                val f = uniqueFile(dir, safeName(info.optString("name", "dosya")))
                if (info.optBoolean("folder")) folders.add(f.name)
                fetch("/file/$msgId/$i", f, info.optLong("size", -1), pace)
                files.add(f)
            }
            if (files.isNotEmpty()) Net.received(dir, files, folders)
        } catch (_: Exception) {
            dir.deleteRecursively()
            ack(msgId, false)
            return
        }
        main.post { onMascot(ev, files) }
    }

    /** Kopan iniş yeniden denensin mi? Gönderenin beklediği süreyi aşacaksa hayır: vazgeçerdi, maskot ikiye çıkardı (PC ile aynı). */
    private inner class Pace(msg: JSONObject?, private val total: Long) {
        private val start = android.os.SystemClock.elapsedRealtime()      // telefon uyusa da işler
        var got = 0L                               // inen bütün baytlar
        var kept = 0L                              // elimizde kalanlar (baştan inecekler sayılmaz)
        private val limit = patience(if (msg?.has("sid") == true) total else 0) - 20_000      // 0.8.9 öncesi ("sid" yok) dosya boyuna bakmaz
        fun canRetry(wait: Long): Boolean {
            val spent = android.os.SystemClock.elapsedRealtime() - start
            return spent < 30_000 || spent + wait + (total - kept).toDouble() * spent / maxOf(got, 1) < limit
        }
    }

    /** Dosyayı indirir. Koparsa yeni sunucuda kaldığı yerden sürer, eskisinde iki kez daha baştan dener.
     *  Boyutu tutmayan dosya sağlam sayılmaz (PC ile aynı). */
    private fun fetch(path: String, dest: File, size: Long, pace: Pace) {
        val before = pace.kept
        var pos = 0L                               // dosyanın elimizdeki baytı
        var waits = longArrayOf(2000, 5000).iterator()
        while (true) {
            var status = 0
            var was = pos
            try {
                val c = URL(base + path).openConnection() as HttpURLConnection
                try {
                    c.auth()
                    if (pos > 0) c.setRequestProperty("Range", "bytes=$pos-")
                    status = c.responseCode
                    if (status != 200 && status != 206) throw IOException("indirilemedi ($status)")
                    if (status == 200) { pos = 0; was = 0 }      // baştan geliyor
                    c.inputStream.use { inp -> java.io.FileOutputStream(dest, pos > 0).use {
                        Net.copyCounted(inp, it, { n -> pos += n; pace.got += n; pace.kept = before + pos })
                    } }
                } finally { c.disconnect() }
                if (size >= 0 && dest.length() != size) throw IOException("yarım indi")
                return
            } catch (e: IOException) {
                pos = minOf(pos, dest.length())
                if (pos == size && pos > 0) return                // son bayttan sonra koptu
                if (version < 3 || size < 0 || pos > size) { pos = 0; pace.kept = before }
                else if (pos > was) waits = RESUME_WAITS.iterator()
                val wait = if (waits.hasNext()) waits.next() else throw e
                if (status in 300..499 || !pace.canRetry(wait)) throw e      // 404: sunucuda artık yok
                Thread.sleep(wait)
            }
        }
    }

    /** Teslim aldığımızı bildirir; ulaşmazsa gönderenin maskotu boşuna geri döner, o yüzden yeniden dener (PC ile aynı). */
    fun ack(msgId: String, ok: Boolean) {
        synchronized(taken) { taken[msgId] = ok; if (taken.size > 100) taken.remove(taken.keys.first()) }
        thread(isDaemon = true) {
            for (wait in longArrayOf(2000, 5000, 15000, 30000, 0)) {
                if (request("POST", "/ack", JSONObject().put("msgId", msgId).put("ok", ok)).status in intArrayOf(200, 401, 403, 413)) break   // ötekiler geçici olabilir
                Thread.sleep(wait)
                if (wait == 0L) owed[msgId] = ok
            }
        }
    }
    /** Ulaştırılamamış onayları yeniden yolla (bağlanınca ve her pingde). */
    private fun settle() { for (mid in owed.keys.toList()) owed.remove(mid)?.let { ack(mid, it) } }
    private val owed = ConcurrentHashMap<String, Boolean>()    // sunucuya ulaştırılamayan onaylar: bağlanınca yeniden yollanır
    private val taken = LinkedHashMap<String, Boolean?>()      // gelişler → sonuç (null: iniyor); aynısı yeniden gelirse ikizi olmasın

    // ---------------------------------------------------- gönderme
    /** Teslim alınmayan gönderim ne kadar beklenir (ms); büyük dosyada karşı tarafın indirmesine de zaman tanı (PC ile aynı). */
    private fun patience(bytes: Long) = 300_000 + maxOf(0L, bytes) / 100

    /** Yüzdeyi düzeltir; tam o an vazgeçildiyse hata atmasın. */
    private fun Track.fix(n: Long) { try { add(n) } catch (_: IOException) {} }

    private fun finish(mid: String, ok: Boolean, why: String = "") {
        val w = waiting.remove(mid) ?: run {           // daha önce bırakılmış mesajın sonucu olabilir
            main.post { onEvent(JSONObject().put("type", "held_done").put("msgId", mid).put("ok", ok)) }
            return
        }
        if (why.isNotEmpty()) lastError = why
        main.post { w.done(ok) }
    }

    /** Gönderimi sunucudan geri çeker ve sonucunu bildirir. Olduysa null; "ulaştı": karşı taraf almış; "indi": bütün dosyaları da inmiş,
     *  onayı bekleniyor; "olmadı": sunucuya ulaşılamadı ya da eski sunucu (PC ile aynı). */
    private fun withdraw(mid: String, why: String): String? {
        val r = request("POST", "/send/cancel", JSONObject().put("msgId", mid))
        if (r.ok) finish(mid, false, why)
        else if (r.status == 409 && r.json.has("ok")) finish(mid, r.json.optBoolean("ok"))   // "sent" olayı bize ulaşmamış
        else return if (r.status != 409) "olmadı" else if (r.json.optBoolean("got")) "indi" else "ulaştı"
        return null
    }

    /** Kullanıcı vazgeçti: yükleniyorsa yarıda kesilir, yüklendiyse sunucudan silinir.
     *  failed(true): karşı taraf çoktan almış, failed(false): şu an durdurulamadı. */
    fun stop(track: Track, failed: (Boolean) -> Unit) {
        track.stopped = true
        thread(isDaemon = true) {
            val mid = waiting.entries.firstOrNull { it.value.track === track }?.key ?: return@thread
            val r = withdraw(mid, STOP_WHY) ?: return@thread
            if (!waiting.containsKey(mid)) return@thread      // sonucu bu arada belli oldu
            track.stopped = false
            main.post { failed(r != "olmadı") }
        }
    }

    /** Hiç teslim alınmazsa maskot geri gelsin (indirdikçe süre uzar). */
    private fun watch(mid: String) {
        val w = waiting[mid] ?: return
        val left = w.until - now()
        if (left > 0) { main.postDelayed({ watch(mid) }, minOf(left, 30_000)); return }
        thread(isDaemon = true) { withdraw(mid, "teslim alınmadı")?.let { finish(mid, it == "indi", "teslim alınmadı") } }
    }

    /** Posta kutusunda bekleyen mesajı geri al; then(olduysa null, artık beklemiyorsa "", olmadıysa neden). */
    fun takeBack(mid: String, then: (String?) -> Unit) = async("POST", "/send/cancel", JSONObject().put("msgId", mid)) { r ->
        then(if (r.ok) null else if (r.status == 404) "" else if (r.status == 409) "arkadaşın mesajı almış" else r.error)
    }

    /** onHeld verilirse: karşı taraf çevrimdışıysa (dosyasız) mesaj 24 saat sunucuda bekler; done yerine onHeld(msgId) çağrılır. */
    fun send(to: String, msg: JSONObject, files: List<Pair<File, String>>, track: Track?, onHeld: ((String) -> Unit)?,
             done: (Boolean) -> Unit) {
        lastError = ""
        thread(isDaemon = true) {
            val addr = lan[to]                     // aynı ağdaysak önce doğrudan (hızlı, sunucusuz)
            var sent = 0L
            val count = track?.let { t -> { n: Long -> sent += n; t.add(n) } }
            if (addr != null && Net.sendDirect(addr, JSONObject(msg.toString()), files, 1500, count)) {
                main.post { done(true) }
                return@thread
            }
            if (track?.stopped != true) {
                if (sent > 0) track?.fix(-sent)    // doğrudan yol yarıda kaldıysa yüzde baştan saysın
                if (sendCloud(to, msg, files, track, onHeld, done)) return@thread
            }
            if (track?.stopped == true) lastError = STOP_WHY
            main.post { done(false) }
        }
    }

    /** Dosyayı yükler. part: yeni sunucunun kabul ettiği bölüm boyu (0: eski sunucu); koparsa kaldığı yerden sürer (PC ile aynı). */
    private fun upload(url: String, f: File, part: Long, track: Track?): Reply {
        if (part <= 0) return request("PUT", url, file = f, progress = track?.let { it::add })
        val size = f.length()
        val stamp = f.lastModified()
        var pos = 0L
        var waits = RESUME_WAITS.iterator()
        while (true) {
            var sent = 0L
            val r = request("PUT", "$url?at=$pos", file = f, from = pos, count = minOf(part, size - pos)) { n -> sent += n; track?.add(n) }
            var have = if (r.status == 200 || r.status == 409) r.json.optLong("have", -1) else -1
            if (have < 0 || (have <= pos && pos < size)) {        // ilerlemedi
                if (track?.stopped == true || !waits.hasNext() || (r.status in 1..499 && r.status !in intArrayOf(200, 409, 429)))
                    return if (r.ok) Reply(0, r.json) else r
                Thread.sleep(waits.next())
                val q = request("GET", url)
                if (q.status in 1..499 && !q.ok && q.status != 429) return q      // gönderim sunucuda artık yok
                have = if (q.ok) q.json.optLong("have", pos) else pos
                if (f.lastModified() != stamp || f.length() != size) return Reply(0, JSONObject().put("error", "dosya gönderilirken değişti"))
            }
            have = minOf(have, size)
            track?.fix(have - pos - sent)         // ulaşmayanlar sayılmasın
            if (have > pos) waits = RESUME_WAITS.iterator()
            pos = have
            if (pos >= size) return Reply(200, JSONObject())
        }
    }

    private fun sendCloud(to: String, msg: JSONObject, files: List<Pair<File, String>>, track: Track?,
                          onHeld: ((String) -> Unit)?, done: (Boolean) -> Unit): Boolean {
        if (!connected) { lastError = "internet bağlantısı yok"; return false }
        val arr = JSONArray()
        files.forEach { (f, n) -> arr.put(JSONObject().put("name", n).put("size", f.length())) }
        val m = JSONObject(msg.toString()).put("files", arr)
        val begin = { request("POST", "/send/begin", JSONObject().put("to", to).put("msg", m).put("hold", onHeld != null).put("parts", true)) }
        var b = begin()
        if (onHeld != null) for (wait in longArrayOf(2000, 5000)) {     // bırakıldıysa mesaj gidecek: yanıtı kaybolursa yinele (aynı "sid" bir kez bekler)
            if (b.status in 1..499) break
            Thread.sleep(wait); b = begin()
        }
        if (!b.ok) { lastError = b.error; return false }
        val mid = b.json.optString("msgId")
        if (onHeld != null && b.json.optBoolean("held")) { main.post { onHeld(mid) }; return true }
        for ((i, p) in files.withIndex()) {
            val r = upload("/send/file/$mid/$i", p.first, b.json.optLong("part"), track)
            if (!r.ok || track?.stopped == true) {
                async("POST", "/send/cancel", JSONObject().put("msgId", mid))      // yüklenenler sunucuda beklemesin
                lastError = r.error
                return false
            }
        }
        waiting[mid] = Waiting(track, now() + patience(files.sumOf { it.first.length() }), done)
        val commit = { request("POST", "/send/commit", JSONObject().put("msgId", mid)) }
        var r = commit()
        // yanıt yolda kaybolduysa maskot gitmiştir: ikiye çıkmasın diye uzunca yeniden sor (iki kez commit zararsız)
        for (wait in longArrayOf(2000, 5000, 15_000, 30_000, 60_000)) {
            if (r.status in 1..499 || !waiting.containsKey(mid)) break
            Thread.sleep(wait); r = commit()
        }
        if (onHeld != null && r.ok && r.json.optBoolean("held")) {      // tam arada çevrimdışı oldu, mesaj bırakıldı
            waiting.remove(mid)
            main.post { onHeld(mid) }
            return true
        }
        if (!r.ok) {
            if (waiting.remove(mid) == null) return true      // sonucu "sent" olayıyla zaten geldi
            lastError = r.error
            return false
        }
        waiting[mid]?.until = now() + patience(files.sumOf { it.first.length() })       // commit geciktiyse karşı taraf daha yeni öğrendi
        main.post { watch(mid) }
        if (track?.stopped == true) stop(track) { track.stopped = true }      // tam gönderilirken vazgeçti; ulaşırsa sonucu gelince söylenir
        return true
    }

    companion object {
        const val STOP_WHY = "vazgeçtin"
        /** Kaldığı yerden süren aktarımın bekleme aralıkları (ms); ilerleme oldukça baştan sayılır (PC ile aynı). */
        private val RESUME_WAITS = longArrayOf(2000, 5000, 15_000, 30_000, 60_000, 60_000, 60_000, 60_000)
    }
}
