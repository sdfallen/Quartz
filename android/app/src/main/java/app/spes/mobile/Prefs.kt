package app.spes.mobile

import android.content.Context

/** App-private settings. The device key never leaves this file (backups are off). */
object Prefs {
    private fun sp(c: Context) = c.getSharedPreferences("spes", Context.MODE_PRIVATE)

    fun url(c: Context): String = sp(c).getString("url", "") ?: ""
    fun token(c: Context): String = sp(c).getString("token", "") ?: ""
    fun paired(c: Context) = url(c).isNotBlank() && token(c).isNotBlank()

    fun savePairing(c: Context, url: String, token: String) =
        sp(c).edit().putString("url", url).putString("token", token).putInt("last_seq", 0)
            .putString("security_stream", "").putInt("security_seq", -1).putString("conversation", "").apply()

    fun forget(c: Context) = sp(c).edit().clear().apply()

    fun watching(c: Context) = sp(c).getBoolean("watching", true)
    fun setWatching(c: Context, on: Boolean) = sp(c).edit().putBoolean("watching", on).apply()

    fun alarms(c: Context) = sp(c).getBoolean("alarms", true)
    fun setAlarms(c: Context, on: Boolean) = sp(c).edit().putBoolean("alarms", on).apply()

    fun lastSeq(c: Context) = sp(c).getInt("last_seq", 0)
    fun conversation(c: Context) = sp(c).getString("conversation", "") ?: ""
    fun saveCursor(c: Context, conversation: String, seq: Int) =
        sp(c).edit().putString("conversation", conversation).putInt("last_seq", seq).apply()

    fun securityStream(c: Context) = sp(c).getString("security_stream", "") ?: ""
    fun securitySeq(c: Context) = sp(c).getInt("security_seq", -1)
    fun saveSecurityCursor(c: Context, stream: String, seq: Int) =
        sp(c).edit().putString("security_stream", stream).putInt("security_seq", seq).apply()

    /** Stable random install id (not secret, not tied to the device); lets the desktop tell phones apart. */
    fun clientId(c: Context): String {
        val saved = sp(c).getString("client_id", "") ?: ""
        if (saved.isNotEmpty()) return saved
        val fresh = java.util.UUID.randomUUID().toString()
        sp(c).edit().putString("client_id", fresh).apply()
        return fresh
    }

    fun api(c: Context) = SpesApi(url(c), token(c), clientId(c))
}
