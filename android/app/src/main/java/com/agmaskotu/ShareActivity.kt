package com.agmaskotu

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.widget.Toast
import java.io.File
import kotlin.concurrent.thread

/** Başka bir uygulamada Paylaş > "Maskota yedir": dosyaları kopyalar, maskota yedirir. */
class ShareActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val uris = urisFrom(intent)
        // link ya da yazı (biçimli yazı String değil CharSequence gelir)
        val text = if (uris.isEmpty()) intent.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString() else null
        if (uris.isEmpty() && text.isNullOrBlank()) {
            Toast.makeText(this, "Paylaşılan dosya yok", Toast.LENGTH_SHORT).show()
            finish(); return
        }
        if (!Settings.canDrawOverlays(this)) {
            Toast.makeText(this, "Önce Ağ Maskotu'nu açıp izin ver", Toast.LENGTH_LONG).show()
            startActivity(Intent(this, MainActivity::class.java))
            finish(); return
        }
        val app = applicationContext
        val slow = Runnable { Toast.makeText(app, "Dosya hazırlanıyor…", Toast.LENGTH_SHORT).show() }
        window.decorView.postDelayed(slow, 800)            // büyük dosya: ekran donmuş sanılmasın
        // dosya okuma izni bu ekran açıkken geçerli: kopyalama bitince kapan
        thread {
            val files = if (text != null) listOfNotNull(FileUtil.textToFile(app, text)) else FileUtil.copyUris(app, uris)
            runOnUiThread { window.decorView.removeCallbacks(slow); Feeder.feed(app, files); finish() }
        }
    }

    @Suppress("DEPRECATION")
    private fun urisFrom(i: Intent): List<Uri> {
        val out = mutableListOf<Uri>()
        when (i.action) {
            Intent.ACTION_SEND -> (i.getParcelableExtra<Uri>(Intent.EXTRA_STREAM))?.let { out.add(it) }
            Intent.ACTION_SEND_MULTIPLE -> i.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)?.let { out.addAll(it) }
        }
        if (out.isEmpty()) i.clipData?.let { c -> for (n in 0 until c.itemCount) c.getItemAt(n).uri?.let { out.add(it) } }
        return out
    }
}

object Feeder {
    /** Servis çalışıyorsa maskota ver; çalışmıyorsa başlatıp az sonra ver. */
    fun feed(ctx: Context, files: List<Pair<File, String>>) {
        val svc = AppState.service
        if (svc != null) { svc.feed(files); return }
        ctx.startForegroundService(Intent(ctx, MascotService::class.java))
        val main = Handler(Looper.getMainLooper())
        fun attempt(left: Int) {                           // yavaş telefonda servis 1 saniyeden geç açılabilir
            val s = AppState.service
            if (s != null) s.feed(files)
            else if (left > 0) main.postDelayed({ attempt(left - 1) }, 500)
            else {
                FileUtil.deleteAll(files)
                Toast.makeText(ctx, "Maskot başlatılamadı", Toast.LENGTH_SHORT).show()
            }
        }
        main.postDelayed({ attempt(12) }, 700)
    }
}
