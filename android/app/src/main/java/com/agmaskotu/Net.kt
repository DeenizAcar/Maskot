package com.agmaskotu

import android.os.Handler
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.UUID
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Semaphore
import java.util.concurrent.TimeUnit
import kotlin.concurrent.thread
import kotlin.math.min

/**
 * PC sürümüyle aynı protokol (TCP, her gönderim yeni bağlantı):
 *   {"type":"ping"}\n                       → {"type":"pong","v":3,"app":"0.3"}\n
 *   {"type":"mascot", owner, port, y, vx, vy, color, v, app, files:[{name,size}]}\n + dosya baytları
 *                                           → "ok\n" (her şey alındıysa)
 */
class Net(
    private val port: Int,
    private val cacheDir: File,
    private val main: Handler,
    private val accept: (ip: String, port: Int?) -> String?,
    private val onMascot: (msg: JSONObject, ip: String, sender: String, files: List<File>) -> Unit,
    private val onError: (String) -> Unit,
    private val onOnline: () -> Unit,                              // ana iş parçacığında: biri çevrimiçi oldu ya da koptu
) {
    val peers = ConcurrentHashMap<String, Pair<String, Int>>()     // "left"/"right" → adres
    val online = ConcurrentHashMap<String, Boolean>()
    val peerVersion = ConcurrentHashMap<Pair<String, Int>, String>()
    @Volatile private var running = true
    @Volatile private var server: ServerSocket? = null
    @Volatile private var paused = false
    private val pingNow = Semaphore(0)
    private val slots = Semaphore(MAX_CONNECTIONS)

    fun start() {
        thread(isDaemon = true, name = "maskot-sunucu") { serve() }
        thread(isDaemon = true, name = "maskot-ping") { pingLoop() }
    }

    fun stop() {
        running = false
        try { server?.close() } catch (_: Exception) {}
        pingNow.release()
    }

    /** Ekran kapalıyken kenar şeridi görünmez: arkadaşları 2 saniyede bir yoklamak boşuna pil. */
    fun setPaused(p: Boolean) {
        paused = p
        if (!p) pingNow.release()
    }

    private fun setOnline(side: String, v: Boolean) {
        if (online.put(side, v) != v) main.post(onOnline)
    }

    fun isOnline(side: String) = peers[side] != null && online[side] == true

    fun setPeer(side: String, addr: Pair<String, Int>?) {
        if (addr == null) {
            peers.remove(side)
            setOnline(side, false)
        } else {
            peers[side] = addr
        }
    }

    // ---------------------------------------------------- alma
    private fun serve() {
        val s = try {
            ServerSocket().apply { reuseAddress = true; bind(InetSocketAddress(port)) }
        } catch (e: IOException) {
            main.post { onError("Port $port açılamadı: ${e.message}") }
            return
        }
        server = s
        if (!running) try { s.close() } catch (_: Exception) {}      // açılırken kapatıldı: port tutulu kalmasın
        while (running) {
            val c = try { s.accept() } catch (_: IOException) {
                if (!running || s.isClosed) break
                Thread.sleep(200)                    // bağlantı kurulurken koptu: dinlemeye devam
                continue
            }
            // aynı anda çok bağlantı: her biri bir iş parçacığı, telefonu boğmasın
            if (!slots.tryAcquire()) { try { c.close() } catch (_: Exception) {}; continue }
            thread(isDaemon = true) { try { handle(c) } finally { slots.release() } }
        }
    }

    private fun handle(sock: Socket) {
        var tmp: File? = null
        try {
            sock.use { s ->
                s.soTimeout = 30000
                val inp = BufferedInputStream(s.getInputStream())
                val line = readLine(inp, 30_000) ?: return
                // Throwable: iç içe binlerce "[" JSON okuyucuyu taşırır (StackOverflowError) ve uygulamayı kapatırdı
                val msg = try { JSONObject(line) } catch (_: Throwable) { return }
                when (msg.optString("type")) {
                    "ping" -> {
                        val pong = JSONObject().put("type", "pong").put("v", Ver.PROTOCOL).put("app", Ver.APP)
                        s.getOutputStream().write((pong.toString() + "\n").toByteArray())
                        return
                    }
                    "mascot" -> {}
                    else -> return                        // bilmediğimiz tür: yok say
                }
                val ip = cleanIp(s.inetAddress?.hostAddress ?: "")
                val senderPort = if (msg.has("port")) msg.optInt("port", -1).takeIf { it > 0 } else null
                val sender = accept(ip, senderPort) ?: return   // tanımadığımız biri: kabul etme
                val files = mutableListOf<File>()
                val arr = msg.optJSONArray("files")
                if (arr != null && arr.length() > 0) {
                    val total = (0 until arr.length()).sumOf { arr.optJSONObject(it)?.optLong("size", 0)?.coerceAtLeast(0) ?: 0L }
                    if (total < 0 || total > cacheDir.usableSpace / 2) return    // sığmaz (kopyalanırken iki katı yer ister)
                    val dir = File(cacheDir, "in_" + UUID.randomUUID().toString().take(8))
                    dir.mkdirs()
                    tmp = dir
                    val folders = mutableListOf<String>()
                    val buf = ByteArray(65536)
                    for (i in 0 until arr.length()) {
                        val info = arr.optJSONObject(i) ?: JSONObject()
                        val f = uniqueFile(dir, safeName(info.optString("name", "dosya")))
                        var left = info.optLong("size", 0)
                        FileOutputStream(f).use { out ->
                            while (left > 0) {
                                val n = inp.read(buf, 0, min(buf.size.toLong(), left).toInt())
                                if (n < 0) throw IOException("bağlantı yarıda kesildi")
                                out.write(buf, 0, n)
                                left -= n
                            }
                        }
                        files.add(f)
                        if (info.optBoolean("folder")) folders.add(f.name)
                    }
                    tmp = received(dir, files, folders)
                }
                s.getOutputStream().apply { write("ok\n".toByteArray()); flush() }
                tmp = null
                main.post { onMascot(msg, ip, sender, files) }
            }
        } catch (_: Throwable) {
            tmp?.deleteRecursively()                 // yarıda kalan aktarım önbellekte kalmasın
        }
    }

    // ---------------------------------------------------- gönderme
    fun send(addr: Pair<String, Int>, msg: JSONObject, files: List<Pair<File, String>>, progress: ((Long) -> Unit)?, done: (Boolean) -> Unit) {
        thread(isDaemon = true) {
            val ok = sendDirect(addr, msg, files, 3000, progress)
            main.post { done(ok) }
        }
    }

    private fun pingLoop() {
        while (running) {
            for (side in listOf("left", "right")) {
                val a = peers[side]
                if (a == null) {
                    setOnline(side, false)
                    continue
                }
                try {
                    Socket().use { s ->
                        s.connect(InetSocketAddress(a.first, a.second), 1000)
                        s.soTimeout = 1000
                        s.getOutputStream().write("{\"type\": \"ping\"}\n".toByteArray())
                        setOnline(side, true)
                        // yeni sürümler pong döner, eskiler (≤0.2) bağlantıyı kapatır
                        val reply = try { readLine(s.getInputStream(), 3000) } catch (_: Exception) { null }
                        peerVersion[a] = try {
                            JSONObject(reply ?: "{}").optString("app").ifEmpty { "≤0.2" }
                        } catch (_: Throwable) {
                            "≤0.2"
                        }
                    }
                } catch (_: Exception) {
                    setOnline(side, false)
                }
            }
            try {
                if (paused) pingNow.acquire() else pingNow.tryAcquire(2, TimeUnit.SECONDS)
                pingNow.drainPermits()
            } catch (_: InterruptedException) { return }
        }
    }

    companion object {
        const val GOT = "got_"                     // tam alınmış, daha İndirilenler'e konmamış dosyaların klasörü
        private const val MAX_CONNECTIONS = 32

        fun isReceived(f: File) = f.parentFile?.name?.startsWith(GOT) == true

        /** Dosyaların hepsi geldi: "in_" klasörü "got_" olur, uygulama ölse bile açılışta kaydedilir. `files` güncellenir. */
        fun received(dir: File, files: MutableList<File>, folders: List<String>): File {
            val to = File(dir.parentFile, GOT + dir.name.removePrefix("in_"))
            if (!dir.renameTo(to)) throw IOException("klasör adı değişmedi")
            for (i in files.indices) files[i] = File(to, files[i].name)
            folders.forEach { AppState.folderZips.add(File(to, it).path) }
            return to
        }

        /** Aynı ağdaki maskota doğrudan TCP ile gönder (engelleyen çağrı). Alındıysa true. */
        fun sendDirect(addr: Pair<String, Int>, msg: JSONObject, files: List<Pair<File, String>>, connectMs: Int,
                       progress: ((Long) -> Unit)? = null): Boolean =
            try {
                val arr = JSONArray()
                files.forEach { (f, n) -> arr.put(JSONObject().put("name", n).put("size", f.length())) }
                msg.put("files", arr)
                Socket().use { s ->
                    s.connect(InetSocketAddress(addr.first, addr.second), connectMs)
                    s.soTimeout = 30000
                    val out = BufferedOutputStream(s.getOutputStream(), 65536)
                    out.write((msg.toString() + "\n").toByteArray())
                    files.forEach { (f, _) -> f.inputStream().use { copyCounted(it, out, progress) } }
                    out.flush()
                    readLine(s.getInputStream(), 30_000)?.trim() == "ok"
                }
            } catch (_: Exception) {
                false
            }

        /** Kopyalarken giden baytları bildirir (gönderim yüzdesi için). */
        fun copyCounted(inp: InputStream, out: java.io.OutputStream, progress: ((Long) -> Unit)?, limit: Long = Long.MAX_VALUE) {
            val buf = ByteArray(65536)
            var left = limit
            while (left > 0) {
                val n = inp.read(buf, 0, minOf(left, buf.size.toLong()).toInt())
                if (n < 0) return
                left -= n
                progress?.invoke(n.toLong())       // vazgeçildiyse son parça gitmeden dursun
                out.write(buf, 0, n)
            }
        }

        /** ms: satırın tamamı için süre (0: sınırsız). Damla damla yollayan karşı taraf bizi saatlerce bekletmesin. */
        fun readLine(inp: InputStream, ms: Long = 0): String? {
            val buf = ByteArrayOutputStream()
            val start = System.nanoTime()
            while (true) {
                if (ms > 0 && System.nanoTime() - start > ms * 1_000_000) throw IOException("satır çok yavaş geliyor")
                val b = inp.read()
                if (b < 0) return if (buf.size() == 0) null else buf.toString("UTF-8")
                if (b == '\n'.code) return buf.toString("UTF-8")
                buf.write(b)
                if (buf.size() > 1_000_000) return null
            }
        }

        fun cleanIp(ip: String) = ip.removePrefix("::ffff:").substringBefore('%')
    }
}
