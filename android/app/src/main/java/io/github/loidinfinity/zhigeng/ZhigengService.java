package io.github.loidinfinity.zhigeng;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.content.res.AssetManager;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

import com.chaquo.python.Python;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.util.concurrent.atomic.AtomicBoolean;

public class ZhigengService extends Service {
    private static final String TAG = "ZhigengService";
    private static final String CHANNEL_ID = "zhigeng-background";
    private static final int NOTIFICATION_ID = 1;

    private static final AtomicBoolean pythonStarted = new AtomicBoolean(false);
    private static final AtomicBoolean starting = new AtomicBoolean(false);

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        startForegroundNow();
        startPythonIfNeeded();
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onDestroy() {
        if (pythonStarted.compareAndSet(true, false)) {
            new Thread(() -> {
                try {
                    if (Python.isStarted()) {
                        Python.getInstance().getModule("android_bootstrap").callAttr("stop");
                    }
                } catch (Throwable error) {
                    Log.w(TAG, "Failed to stop Python backend", error);
                }
            }, "zhigeng-python-stop").start();
        }
        super.onDestroy();
    }

    private void startForegroundNow() {
        Notification notification = buildNotification();
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(
                    NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            );
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
    }

    private void startPythonIfNeeded() {
        if (pythonStarted.get() || !starting.compareAndSet(false, true)) {
            return;
        }
        new Thread(() -> {
            try {
                File errorFile = ZhigengConfig.startupErrorFile(this);
                //noinspection ResultOfMethodCallIgnored
                errorFile.delete();

                File backendDir = ZhigengConfig.backendDir(this);
                deleteRecursively(backendDir);
                backendDir.mkdirs();
                copyAssetTree("zhigeng", new File(backendDir, "zhigeng"));
                copyAssetTree("web", ZhigengConfig.webDir(this));
                copyAssetTree("templates", ZhigengConfig.templatesDir(this));

                Python python = Python.getInstance();
                python.getModule("android_bootstrap").callAttr(
                        "start",
                        backendDir.getAbsolutePath(),
                        ZhigengConfig.dataDir(this).getAbsolutePath(),
                        ZhigengConfig.webDir(this).getAbsolutePath(),
                        ZhigengConfig.templatesDir(this).getAbsolutePath(),
                        ZhigengConfig.SERVER_PORT
                );
                pythonStarted.set(true);
            } catch (Throwable error) {
                Log.e(TAG, "Failed to start Python backend", error);
                writeStartupError(error);
                if (Build.VERSION.SDK_INT >= 24) {
                    stopForeground(STOP_FOREGROUND_REMOVE);
                } else {
                    stopForeground(true);
                }
                stopSelf();
            } finally {
                starting.set(false);
            }
        }, "zhigeng-python-start").start();
    }

    private Notification buildNotification() {
        Intent launchIntent = new Intent(this, MainActivity.class);
        launchIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent contentIntent = PendingIntent.getActivity(
                this,
                0,
                launchIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE
        );
        return new Notification.Builder(this, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_stat_zhigeng)
                .setContentTitle(getString(R.string.service_notification_title))
                .setContentText(getString(R.string.service_notification_text))
                .setContentIntent(contentIntent)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setCategory(Notification.CATEGORY_SERVICE)
                .build();
    }

    private void createNotificationChannel() {
        NotificationChannel channel = new NotificationChannel(
                CHANNEL_ID,
                getString(R.string.service_channel_name),
                NotificationManager.IMPORTANCE_LOW
        );
        channel.setDescription(getString(R.string.service_channel_description));
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager != null) {
            manager.createNotificationChannel(channel);
        }
    }

    private void copyAssetTree(String assetPath, File destination) throws IOException {
        AssetManager assets = getAssets();
        String[] children = assets.list(assetPath);
        if (children != null && children.length > 0) {
            if (!destination.mkdirs() && !destination.isDirectory()) {
                throw new IOException("Unable to create directory: " + destination);
            }
            for (String child : children) {
                copyAssetTree(assetPath + "/" + child, new File(destination, child));
            }
            return;
        }
        File parent = destination.getParentFile();
        if (parent != null && !parent.mkdirs() && !parent.isDirectory()) {
            throw new IOException("Unable to create directory: " + parent);
        }
        try (InputStream input = assets.open(assetPath);
             OutputStream output = new FileOutputStream(destination)) {
            byte[] buffer = new byte[16 * 1024];
            int read;
            while ((read = input.read(buffer)) > 0) {
                output.write(buffer, 0, read);
            }
        }
    }

    private static void deleteRecursively(File target) {
        if (target == null || !target.exists()) {
            return;
        }
        File[] children = target.listFiles();
        if (children != null) {
            for (File child : children) {
                deleteRecursively(child);
            }
        }
        //noinspection ResultOfMethodCallIgnored
        target.delete();
    }

    private void writeStartupError(Throwable error) {
        StringWriter stack = new StringWriter();
        error.printStackTrace(new PrintWriter(stack));
        try (FileOutputStream output = new FileOutputStream(ZhigengConfig.startupErrorFile(this))) {
            output.write(stack.toString().getBytes("UTF-8"));
        } catch (IOException ignored) {
        }
    }
}
