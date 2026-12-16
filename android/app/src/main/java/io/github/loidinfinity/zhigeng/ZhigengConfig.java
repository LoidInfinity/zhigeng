package io.github.loidinfinity.zhigeng;

import android.content.Context;

import java.io.File;

final class ZhigengConfig {
    static final int SERVER_PORT = 8765;
    static final String BASE_URL = "http://127.0.0.1:" + SERVER_PORT;
    static final String STARTUP_ERROR_FILE = "android-startup-error.txt";

    static File dataDir(Context context) {
        return new File(context.getFilesDir(), "data");
    }

    static File backendDir(Context context) {
        return new File(context.getFilesDir(), "backend");
    }

    static File webDir(Context context) {
        return new File(backendDir(context), "web");
    }

    static File templatesDir(Context context) {
        return new File(backendDir(context), "templates");
    }

    static File startupErrorFile(Context context) {
        return new File(context.getFilesDir(), STARTUP_ERROR_FILE);
    }

    private ZhigengConfig() {
    }
}
