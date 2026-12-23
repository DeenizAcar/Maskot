package com.agmaskotu

import android.content.Intent
import android.net.Uri
import android.view.View
import android.webkit.MimeTypeMap
import android.widget.LinearLayout
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject

/** Son gelen dosyalar listesi (Y-09): kimden ne geldi, dokun ve aç. Dosyanın kendisi İndirilenler'dedir. */
class InboxLog {
    val items = mutableListOf<JSONObject>()              // {"who", "name", "uri", "size", "t"}; klasörde "dir": true
    private val sentBy = HashMap<String, String>()       // gelen dosyanın yolu → kimden

    fun load(raw: JSONObject) {
        items.clear()
        raw.optJSONArray("inbox_log")?.let { a ->
            for (i in 0 until a.length()) a.optJSONObject(i)?.takeIf { it.optString("uri").isNotEmpty() }?.let { items.add(it) }
        }
    }

    fun save(raw: JSONObject) { raw.put("inbox_log", JSONArray(items)) }

    fun came(paths: List<String>, who: String) = synchronized(sentBy) { paths.forEach { sentBy[it] = who } }

    fun whoSent(path: String): String = synchronized(sentBy) { sentBy.remove(path) } ?: ""

    /** Ana iş parçacığında. */
    fun add(cfg: Config, who: String, name: String, uri: String, size: Long, dir: Boolean) {
        items.add(JSONObject().put("who", who).put("name", name).put("uri", uri).put("size", size)
            .put("t", System.currentTimeMillis() / 1000).apply { if (dir) put("dir", true) })
        while (items.size > INBOX_LOG_MAX) items.removeAt(0)
        cfg.save()
        AppState.ui?.inboxChanged()
    }
}

const val INBOX_LOG_MAX = 30             // PC ile aynı

/** Ayarlardaki "Son gelenler" kartı. */
class InboxCard(private val a: MainActivity, private val cfg: Config) {
    private val log get() = cfg.extra.inbox
    private lateinit var box: LinearLayout

    private fun hint(text: String) = a.tv(text, 12f).apply { setTextColor(0xFF8A8178.toInt()); setPadding(0, 0, 0, 0) }

    fun build(): View {
        val c = a.card("Son gelenler", "Adına dokun: açılır. Dosyalar İndirilenler'dedir.")
        box = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL }
        c.addView(box)
        refresh()
        return c
    }

    fun refresh() {
        if (!::box.isInitialized) return
        box.removeAllViews()
        if (log.items.isEmpty()) { box.addView(hint("Henüz dosya gelmedi.")); return }
        val fmt = java.text.SimpleDateFormat("dd.MM HH:mm", java.util.Locale.getDefault())
        for (e in log.items.takeLast(10).asReversed()) {
            box.addView(a.tv(e.optString("name"), 14f, true).apply {
                setTextColor(0xFF3D7FD9.toInt()); setPadding(0, paddingTop, 0, 0); maxLines = 1
                ellipsize = android.text.TextUtils.TruncateAt.MIDDLE
                setOnClickListener { open(e) }
            })
            val size = if (e.optBoolean("dir")) "klasör" else e.optLong("size").takeIf { it > 0 }?.let { humanSize(it) } ?: ""
            box.addView(hint(listOf(e.optString("who").ifEmpty { "?" }, fmt.format(java.util.Date(e.optLong("t") * 1000)), size)
                .filter { it.isNotEmpty() }.joinToString("  ·  ")))
        }
        box.addView(a.btn("Listeyi temizle") { clear() }.apply { setBackgroundColor(0); setTextColor(0xFF3D7FD9.toInt()) })
    }

    private fun clear() = a.confirm("${log.items.size} satırlık liste silinsin mi?\nDosyaların kendisi İndirilenler'de kalır.",
        "Sil", "Vazgeç") { log.items.clear(); cfg.save(); refresh() }

    /** Bağlantı tarayıcıda, dosya kendi uygulamasında açılır; kurulabilen (.apk) ve klasörler İndirilenler'de gösterilir. */
    private fun open(e: JSONObject) {
        val uri = Uri.parse(e.optString("uri"))
        val ext = e.optString("name").substringAfterLast('.', "").lowercase()
        try {
            when {
                uri.scheme == "http" || uri.scheme == "https" -> a.startActivity(Intent(Intent.ACTION_VIEW, uri))
                uri.scheme != "content" -> return
                e.optBoolean("dir") || ext in setOf("apk", "apks", "xapk") -> downloads()
                else -> {
                    a.contentResolver.openFileDescriptor(uri, "r")!!.close()        // silinmişse burada hata verir
                    val mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext) ?: "*/*"
                    try {
                        a.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime)
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                    } catch (_: android.content.ActivityNotFoundException) { downloads() }
                }
            }
        } catch (_: Exception) {
            Toast.makeText(a, "${e.optString("name")} artık yerinde değil", Toast.LENGTH_SHORT).show()
        }
    }

    private fun downloads() = a.startActivity(Intent(android.app.DownloadManager.ACTION_VIEW_DOWNLOADS))
}
