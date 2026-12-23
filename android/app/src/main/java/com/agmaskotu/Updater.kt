package com.agmaskotu

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.widget.Toast
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/**
 * Otomatik güncelleme: GitHub'daki son sürüm (Releases) denetlenir, .apk eki indirilip
 * Android'in kendi yükleyicisiyle kurulur (kullanıcı onaylar). Aynı imza anahtarıyla imzalı
 * olduğu için eski sürümün üstüne kurulur, ayarlar silinmez.
 */
object Updater {
    const val REPO = "DeenizAcar/Maskot"
    private const val NOTIF_ID = 2
    private val main = Handler(Looper.getMainLooper())

    class Info(val version: String, val notes: String, val url: String, val size: Long)

    @Volatile var installing = false
    val declined = mutableSetOf<String>()      // bu oturumda "Sonra" denen sürümler

    /** "v0.10" → [0, 10]; "0.8.8-1", 0.8.8 sayılır (PC ile aynı) */
    private fun parts(v: String) = (Regex("^\\s*[vV]?(\\d+(?:\\.\\d+)*)").find(v)?.groupValues?.get(1) ?: "0").split('.')
        .map { it.toIntOrNull() ?: 0 }

    fun isNewer(v: String, than: String = Ver.APP): Boolean {
        val a = parts(v); val b = parts(than)
        for (i in 0 until maxOf(a.size, b.size)) {
            val x = a.getOrElse(i) { 0 }; val y = b.getOrElse(i) { 0 }
            if (x != y) return x > y
        }
        return false
    }

    private fun open(url: String): HttpURLConnection =
        (URL(url).openConnection() as HttpURLConnection).apply {
            connectTimeout = 15000; readTimeout = 30000
            instanceFollowRedirects = true
            setRequestProperty("User-Agent", "AgMaskotu-Updater")
        }

    /** Yeni sürüm varsa info, yoksa null; hata olursa (null, hata metni). Sonuç ana iş parçacığında. */
    fun check(ctx: Context, done: (Info?, String?) -> Unit) {
        thread {
            try {
                val c = open("https://api.github.com/repos/$REPO/releases/latest")
                c.setRequestProperty("Accept", "application/vnd.github+json")
                if (c.responseCode == 404)            // repo gizliyken sürümler dışarıdan görünmez
                    throw java.io.IOException("sürüm sayfası şu an gizli, güncellemeler otomatik gelmez")
                val o = JSONObject(c.inputStream.bufferedReader().use { it.readText() })
                val ver = o.optString("tag_name").trimStart('v', 'V')
                val assets = o.optJSONArray("assets")
                var apk: JSONObject? = null
                if (assets != null) for (i in 0 until assets.length()) {
                    val a = assets.optJSONObject(i) ?: continue
                    if (a.optString("name").lowercase().endsWith(".apk")) { apk = a; break }
                }
                val info = if (apk != null && isNewer(ver))
                    Info(ver, o.optString("body").trim(), apk.optString("browser_download_url"), apk.optLong("size"))
                else null
                main.post { done(info, null) }
            } catch (e: Exception) {
                main.post { done(null, e.message ?: e.toString()) }
            }
        }
    }

    /** Arka planda bulunan yeni sürüm için bildirim; dokununca ayarlar ekranı güncellemeyi sorar. */
    fun notify(ctx: Context, info: Info) {
        if (info.version in declined) return
        val nm = ctx.getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("update", "Güncellemeler", NotificationManager.IMPORTANCE_DEFAULT))
        val pi = PendingIntent.getActivity(ctx, 3,
            Intent(ctx, MainActivity::class.java).putExtra("check_update", true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val n = Notification.Builder(ctx, "update")
            .setSmallIcon(com.agmaskotu.R.drawable.ic_stat)
            .setContentTitle("Ağ Maskotu ${info.version} çıktı")
            .setContentText("Güncellemek için dokun")
            .setContentIntent(pi)
            .setAutoCancel(true)
            .build()
        try { nm.notify(NOTIF_ID, n) } catch (_: SecurityException) {}   // bildirim izni yoksa sessiz geç
    }

    fun cancelNotification(ctx: Context) =
        ctx.getSystemService(NotificationManager::class.java).cancel(NOTIF_ID)

    fun canInstall(ctx: Context) = ctx.packageManager.canRequestPackageInstalls()

    fun installPermissionIntent(ctx: Context) =
        Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, android.net.Uri.parse("package:${ctx.packageName}"))

    /** APK'yı indirip kurulumu başlatır. Kurulum ekranını sistem gösterir (UpdateReceiver). */
    fun downloadAndInstall(ctx: Context, info: Info, onError: (String) -> Unit) {
        if (installing) return
        installing = true
        val app = ctx.applicationContext
        Toast.makeText(app, "${info.version} indiriliyor…", Toast.LENGTH_SHORT).show()
        thread {
            val dir = File(app.cacheDir, "update").apply { deleteRecursively(); mkdirs() }
            val apk = File(dir, "AgMaskotu-${info.version}.apk")
            try {
                open(info.url).inputStream.use { inp -> apk.outputStream().use { inp.copyTo(it) } }
                if (info.size > 0 && apk.length() != info.size) throw Exception("indirilen dosya eksik")
                val pi = app.packageManager.packageInstaller
                val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
                params.setAppPackageName(app.packageName)
                val id = pi.createSession(params)
                pi.openSession(id).use { s ->
                    s.openWrite("app.apk", 0, apk.length()).use { out ->
                        apk.inputStream().use { it.copyTo(out) }
                        s.fsync(out)
                    }
                    val result = PendingIntent.getBroadcast(app, id,
                        Intent(app, UpdateReceiver::class.java).setPackage(app.packageName),
                        PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
                    s.commit(result.intentSender)
                }
            } catch (e: Exception) {
                installing = false
                main.post { onError(e.message ?: e.toString()) }
            } finally {
                apk.delete()
            }
        }
    }
}

/** Yükleyicinin sonucu: kullanıcı onayı gerekiyorsa sistemin kurulum ekranını açar. */
class UpdateReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirm = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT) ?: return
                ctx.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
            PackageInstaller.STATUS_SUCCESS -> Updater.installing = false
            else -> {
                Updater.installing = false
                val why = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "iptal edildi"
                Toast.makeText(ctx, "Güncelleme kurulamadı: $why", Toast.LENGTH_LONG).show()
            }
        }
    }
}

/** Telefon açılınca (ayar açıksa ve ekran üstü izni verilmişse) maskot kendiliğinden gelir. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        if (!AppState.config(ctx).autostart || !Settings.canDrawOverlays(ctx)) return
        try { ctx.startForegroundService(Intent(ctx, MascotService::class.java)) } catch (_: Exception) {}
    }
}

/** Güncelleme kurulunca uygulama kapanır: maskotu yeniden başlat. */
class PackageReplacedReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        if (!Settings.canDrawOverlays(ctx)) return
        try {
            ctx.startForegroundService(Intent(ctx, MascotService::class.java))
            Toast.makeText(ctx, "Ağ Maskotu ${Ver.APP} sürümüne güncellendi", Toast.LENGTH_LONG).show()
        } catch (_: Exception) {}
    }
}
