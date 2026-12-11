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
        val text = intent?.getStringExtra(EXTRA_TEXT) ?: "Birbal"
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1, Intent(this, ListeningService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE)
        NotificationManagerCompat.from(this).createNotificationChannel(
            NotificationChannelCompat.Builder(CHANNEL, NotificationManagerCompat.IMPORTANCE_LOW).setName("Listening").build())
        val notification = NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now)
            .setContentTitle(text)
            .setContentIntent(open)
            .addAction(0, intent?.getStringExtra(EXTRA_STOP) ?: "Stop", stop)
            .setOngoing(true)
            .setSilent(true)
            .build()
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
        ServiceCompat.startForeground(this, NOTIFICATION_ID, notification, type)
        return START_NOT_STICKY
    }

    companion object {
        private const val CHANNEL = "listening"
        private const val NOTIFICATION_ID = 1
        private const val ACTION_STOP = "app.birbal.STOP_LISTENING"
        private const val EXTRA_TEXT = "text"
        private const val EXTRA_STOP = "stop"

        /** Set by the view model: the notification's Stop ends listening. */
        var onStopTapped: (() -> Unit)? = null

        /** Starts the service, or updates its notification when it is running. False if Android refused. */
        fun show(context: Context, text: String, stopLabel: String): Boolean = runCatching {
            ContextCompat.startForegroundService(context, Intent(context, ListeningService::class.java)
                .putExtra(EXTRA_TEXT, text).putExtra(EXTRA_STOP, stopLabel))
        }.isSuccess

        fun stop(context: Context) {
            context.stopService(Intent(context, ListeningService::class.java))
        }
    }
}
