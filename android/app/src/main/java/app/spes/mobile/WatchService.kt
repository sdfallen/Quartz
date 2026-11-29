package app.spes.mobile

import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import kotlin.concurrent.thread

/**
 * Keeps one long poll open to the desktop (over Tailscale) and turns team events into
 * notifications. No Google/Firebase service is involved: the phone talks to your PC only.
 */
class WatchService : Service() {
    @Volatile private var running = false
    private var worker: Thread? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!Prefs.paired(this) || !Prefs.watching(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        Notifier.ensureChannels(this)
        val n = Notifier.service(this, "Ekip dinleniyor")
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(Notifier.ID_SERVICE, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_REMOTE_MESSAGING)
        } else {
            startForeground(Notifier.ID_SERVICE, n)
        }
        if (!running) {
            running = true
            worker = thread(name = "spes-watch") { loop() }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        running = false
        worker?.interrupt()
        super.onDestroy()
    }

    private fun status(text: String) =
        getSystemService(NotificationManager::class.java).notify(Notifier.ID_SERVICE, Notifier.service(this, text))

    private fun loop() {
        var wasBusy = false
        var failures = 0
        while (running) {
            try {
                val api = Prefs.api(this)
                val conversation = Prefs.conversation(this)
                val after = Prefs.lastSeq(this)
                val secAfter = Prefs.securitySeq(this)
                // First contact: establish independent security cursor + conversation cursor silently.
                if (conversation.isEmpty() || secAfter < 0) {
                    val now = api.state(0, 0)
                    Prefs.saveCursor(this, now.conversationId, now.lastSeq)
                    if (secAfter < 0) Prefs.saveSecuritySeq(this, now.securityLastSeq)
                    wasBusy = now.busy
                    status(if (now.busy) "Ekip çalışıyor" else "Ekip dinleniyor")
                    continue
                }
                val s = api.state(after, 25, secAfter)
                failures = 0
                // High security alerts have a conversation-independent cursor: deliver even during
                // empty chats or A->B switches, and advance security_seq ONLY after delivery.
                val freshSec = s.securityAlerts.filter { it.seq > secAfter && it.severity == "high" }
                if (freshSec.isNotEmpty()) {
                    val latest = freshSec.last()
                    if (Prefs.alarms(this)) {
                        Notifier.alarm(this, "Güvenlik uyarısı", latest.title.ifBlank { latest.text.take(200) })
                    } else {
                        Notifier.update(this, "Güvenlik uyarısı", latest.text.take(400))
                    }
                    Prefs.saveSecuritySeq(this, maxOf(secAfter, latest.seq))
                } else if (s.securityLastSeq < secAfter) {
                    Prefs.saveSecuritySeq(this, s.securityLastSeq)
                }
                if (s.conversationId != conversation || s.lastSeq < after) {
                    Prefs.saveCursor(this, s.conversationId, s.lastSeq)
                    wasBusy = s.busy
                    continue
                }
                val fresh = s.messages.filter { it.seq > after && !it.fromUser }
                val failed = fresh.lastOrNull { it.failed }
                // "Bitince haber ver": SpeS's finish report rings like a call and is read aloud on Konuş.
                val report = fresh.lastOrNull { it.report }
                // Eos's medium alerts when viewing Eos · Güvenlik directly (high alerts already handled above).
                val warning = fresh.lastOrNull { it.alert?.severity == "medium" }
                when {
                    freshSec.isNotEmpty() -> { /* already delivered via independent security cursor */ }
                    warning != null -> Notifier.update(this, "Güvenlik: " + (warning.alert?.title ?: ""), warning.text.take(400))
                    report != null && Prefs.alarms(this) ->
                        Notifier.alarm(this, if ("başarısız" in report.text) "Görev bitti: başarısız" else "Görev bitti",
                            report.text.removePrefix("Görev raporu: ").take(600))
                    report != null -> Notifier.update(this, "Görev bitti", report.text.take(400))
                    failed != null && Prefs.alarms(this) ->
                        Notifier.alarm(this, "${failed.persona.ifBlank { "SpeS" }}: iş başarısız", failed.text.take(240))
                    fresh.isNotEmpty() -> {
                        val last = fresh.last()
                        Notifier.update(this, last.persona.ifBlank { "SpeS" } + " · " + s.title, last.text.take(400))
                    }
                    wasBusy && !s.busy -> Notifier.update(this, "Ekip işi bitirdi", s.title)
                }
                if (wasBusy != s.busy) status(if (s.busy) "Ekip çalışıyor" else "Ekip dinleniyor")
                wasBusy = s.busy
                Prefs.saveCursor(this, s.conversationId, maxOf(after, s.lastSeq))
            } catch (e: SpesApi.AuthException) {
                status("Eşleştirme geçersiz; uygulamayı açın")
                running = false
                stopSelf()
            } catch (e: InterruptedException) {
                return
            } catch (e: Exception) {
                failures += 1
                status("Bilgisayara ulaşılamıyor (Tailscale açık mı?)")
                try {
                    Thread.sleep((5_000L * failures).coerceAtMost(60_000L))
                } catch (_: InterruptedException) {
                    return
                }
            }
        }
    }

    companion object {
        fun start(c: Context) {
            if (Prefs.paired(c) && Prefs.watching(c)) c.startForegroundService(Intent(c, WatchService::class.java))
        }

        fun stop(c: Context) = c.stopService(Intent(c, WatchService::class.java))
    }
}
