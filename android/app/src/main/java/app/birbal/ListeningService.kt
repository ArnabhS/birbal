package app.birbal

import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat

/**
 * Keeps listening (and the deal's recording) running with the screen off: Android lets a background
 * app use the microphone only from a foreground service of type microphone, with a notification on
 * screen. It holds no audio itself: the view model's mic keeps doing the work. Started only from the
 * person's own tap on listen (Android needs the app in front for that); its Stop ends listening.
 */
class ListeningService : Service() {
    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            onStopTapped?.invoke()
            return START_NOT_STICKY
        }
        val notification = notification(this, intent?.getStringExtra(EXTRA_TEXT) ?: "Birbal",
            intent?.getStringExtra(EXTRA_STOP) ?: "Stop")
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
        val ok = runCatching { ServiceCompat.startForeground(this, NOTIFICATION_ID, notification, type) }.isSuccess
        if (!ok) stopSelf() else running = true
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        running = false
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL = "listening"
        private const val NOTIFICATION_ID = 1
        private const val ACTION_STOP = "app.birbal.STOP_LISTENING"
        private const val EXTRA_TEXT = "text"
        private const val EXTRA_STOP = "stop"

        /** Set by the view model: the notification's Stop ends listening. */
        var onStopTapped: (() -> Unit)? = null

        /** The service is in the foreground now (main thread only). */
        private var running = false

        private fun notification(context: Context, text: String, stopLabel: String): android.app.Notification {
            val open = PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)
            val stop = PendingIntent.getService(context, 1, Intent(context, ListeningService::class.java).setAction(ACTION_STOP),
                PendingIntent.FLAG_IMMUTABLE)
            NotificationManagerCompat.from(context).createNotificationChannel(
                NotificationChannelCompat.Builder(CHANNEL, NotificationManagerCompat.IMPORTANCE_LOW).setName("Listening").build())
            return NotificationCompat.Builder(context, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setContentTitle(text)
                .setContentIntent(open)
                .addAction(0, stopLabel, stop)
                .setOngoing(true)
                .setSilent(true)
                .build()
        }

        /**
         * Starts the service (only from the person's tap, with the app in front), or, when it is
         * already running, just updates its notification: starting it again from the background
         * (the hour cap with the screen off) is something Android may refuse. False if refused.
         */
        @android.annotation.SuppressLint("MissingPermission") // without the permission it just doesn't show
        fun show(context: Context, text: String, stopLabel: String): Boolean = runCatching {
            if (running) NotificationManagerCompat.from(context).notify(NOTIFICATION_ID, notification(context, text, stopLabel))
            else ContextCompat.startForegroundService(context, Intent(context, ListeningService::class.java)
                .putExtra(EXTRA_TEXT, text).putExtra(EXTRA_STOP, stopLabel))
        }.isSuccess

        fun stop(context: Context) {
            context.stopService(Intent(context, ListeningService::class.java))
        }
    }
}
