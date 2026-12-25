package io.github.uugsx.lohvizor;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.util.Log;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Locale;
import java.util.TimeZone;

/** Слежение в фоне: Android сам будит программу примерно раз в 15 минут, постоянного уведомления и службы нет. */
public final class Watch extends JobService {
    private static final String TAG = "lohvizor";
    private static final String CHANNEL = "watch";
    private static final int JOB = 1;
    private static final long EVERY = 15 * 60 * 1000L; // чаще Android не разрешает

    static PyObject program(Context context) {
        synchronized (MainActivity.class) {
            if (!Python.isStarted()) Python.start(new AndroidPlatform(context.getApplicationContext()));
        }
        return Python.getInstance().getModule("phone");
    }

    static boolean allowed(Context context) {
        return context.getSystemService(NotificationManager.class).areNotificationsEnabled();
    }

    /** Есть за чем следить: ставим задание. Не за чем: убираем, чтобы не будить телефон зря. */
    static void plan(Context context) {
        try {
            boolean need = allowed(context) && program(context).callAttr("wanted", where(context), language(), zone()).toBoolean();
            JobScheduler jobs = context.getSystemService(JobScheduler.class);
            if (!need) jobs.cancel(JOB);
            else if (jobs.getPendingJob(JOB) == null) {
                jobs.schedule(new JobInfo.Builder(JOB, new ComponentName(context, Watch.class))
                        .setPeriodic(EVERY).setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPersisted(true).build());
            }
        } catch (RuntimeException error) {
            Log.e(TAG, "plan", error);
        }
    }

    private static String where(Context context) {
        return context.getFilesDir().getAbsolutePath();
    }

    private static String language() {
        return Locale.getDefault().toString();
    }

    private static String zone() {
        return TimeZone.getDefault().getID();
    }

    @Override
    public boolean onStartJob(JobParameters job) {
        if (!allowed(this)) return false; // показать находку негде: не помечаем её увиденной
        new Thread(() -> {
            try {
                JSONArray notes = new JSONArray(program(this).callAttr("look", where(this), language(), zone()).toString());
                Log.i(TAG, "look: " + notes.length());
                for (int i = 0; i < notes.length(); i++) show(notes.getJSONObject(i));
            } catch (Exception error) {
                Log.e(TAG, "look", error);
            }
            jobFinished(job, false);
        }, "lohvizor-look").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters job) {
        return false; // следующий обход и так назначен
    }

    private void show(JSONObject note) {
        NotificationManager manager = getSystemService(NotificationManager.class);
        Notification.Builder card;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(new NotificationChannel(CHANNEL, getString(R.string.watch), NotificationManager.IMPORTANCE_DEFAULT));
            card = new Notification.Builder(this, CHANNEL);
        } else {
            card = new Notification.Builder(this);
        }
        String title = note.optString("title"), text = note.optString("text"), url = note.optString("url");
        int id = (url.isEmpty() ? title : url).hashCode();
        Intent open = url.startsWith("https://") || url.startsWith("http://")
                ? new Intent(Intent.ACTION_VIEW, Uri.parse(url)) : new Intent(this, MainActivity.class);
        manager.notify(id, card.setSmallIcon(R.drawable.note).setColor(getColor(R.color.tile))
                .setContentTitle(title).setContentText(text.split("\n", 2)[0])
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(PendingIntent.getActivity(this, id, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE))
                .setAutoCancel(true).build());
    }
}
