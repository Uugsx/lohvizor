package io.github.uugsx.lohvizor;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.util.Base64;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.JsResult;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.chaquo.python.PyObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/** Окно программы: поднимает сервер внутри приложения и показывает его страницу. */
public class MainActivity extends Activity {
    private static final String TAG = "lohvizor";
    private static final int PICK_FILE = 1;
    private static final int SAVE_FILE = 2;
    private static final int NOTES = 3;
    /** Скачивание таблицы: WebView сам blob не сохраняет, отдаём содержимое приложению. */
    private static final String DOWNLOADS = "if (!window.__save) { window.__save = async (url, name) => {"
            + " const r = new FileReader(); r.onload = () => Phone.save(name, r.result.split(',')[1] || '');"
            + " r.readAsDataURL(await (await fetch(url)).blob()); };"
            + " document.addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[download]');"
            + " if (a) { e.preventDefault(); window.__save(a.href, a.download || 'lohvizor'); } }, true); }";
    /** «Назад» сначала закрывает то, что открыто поверх страницы: окошко, настройки, список в шапке. */
    private static final String CLOSE_DIALOG = "(() => { const d = document.querySelector('dialog[open]');"
            + " if (d) { d.close(); return true; }"
            + " const s = document.querySelector('.drawer.open'); if (s) { s.classList.remove('open'); return true; }"
            + " const m = document.querySelector('.top details[open]'); if (m) { m.open = false; return true; }"
            + " return false; })()";

    private FrameLayout root;
    private TextView message;
    private WebView web;
    private WebView start;
    private String home;
    private ValueCallback<Uri[]> picked;
    private byte[] toSave;
    private File toKeep;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        root = new FrameLayout(this);
        root.setOnApplyWindowInsetsListener(this::fit);
        message = new TextView(this);
        message.setVisibility(View.GONE);
        message.setTextSize(16);
        message.setPadding(48, 48, 48, 48);
        message.setGravity(Gravity.CENTER);
        root.addView(message, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        greet();
        setContentView(root);
        new Thread(() -> launch(state), "lohvizor-start").start();
    }

    /** Пока программа запускается, идёт мамонт. Страница собирается из рисунка в web/index.html. */
    private void greet() {
        root.setBackgroundResource(R.color.tile);
        start = new WebView(this);
        start.setBackgroundColor(getColor(R.color.tile));
        start.setContentDescription(getString(R.string.starting));
        start.setVerticalScrollBarEnabled(false);
        start.getSettings().setTextZoom(100);
        start.loadUrl("file:///android_asset/start.html");
        root.addView(start, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void stopGreeting() {
        if (start == null) return;
        root.removeView(start);
        start.destroy();
        start = null;
        root.setBackground(null);
    }

    /** Android 15 рисует окно под строкой состояния и клавиатурой: отступаем от них сами. */
    private WindowInsets fit(View view, WindowInsets insets) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            Insets in = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            view.setPadding(in.left, in.top, in.right, in.bottom);
            return WindowInsets.CONSUMED;
        }
        view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
        return insets.consumeSystemWindowInsets();
    }

    private void launch(Bundle state) {
        try {
            List<PyObject> made = Watch.program(this)
                    .callAttr("start", getFilesDir().getAbsolutePath(), Locale.getDefault().toString(), TimeZone.getDefault().getID())
                    .asList();
            String address = made.get(0).toString();
            String key = made.get(1).toString();
            runOnUiThread(() -> show(address, key, state));
        } catch (Throwable error) {
            Log.e(TAG, "start", error);
            runOnUiThread(() -> {
                stopGreeting();
                message.setText(getString(R.string.failed, String.valueOf(error.getMessage())));
                message.setVisibility(View.VISIBLE);
            });
        }
    }

    @SuppressLint({"SetJavaScriptEnabled", "JavascriptInterface"})
    private void show(String address, String key, Bundle state) {
        if (isDestroyed()) return;
        home = address + "/";
        WebView.setWebContentsDebuggingEnabled((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0);
        web = new WebView(this);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setUserAgentString(settings.getUserAgentString() + " LohvizorPhone");
        forgetOldPages();
        web.addJavascriptInterface(new Phone(), "Phone");
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Files());
        web.setDownloadListener((url, agent, disposition, type, size) -> {
            if (own(Uri.parse(url))) web.evaluateJavascript("window.__save(" + quoted(url) + ", 'lohvizor.csv')", null);
        });
        root.addView(web, 0, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        CookieManager.getInstance().setCookie(home, "lohvizor-key=" + key + "; Path=/; HttpOnly; SameSite=Strict", ok -> {
            if (state == null || web.restoreState(state) == null) web.loadUrl(home);
        });
    }

    /** После обновления приложения WebView показывал бы прежние скрипты и стили из своего кэша. */
    private void forgetOldPages() {
        try {
            long updated = getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime;
            SharedPreferences saved = getPreferences(MODE_PRIVATE);
            if (saved.getLong("pages", 0) == updated) return;
            web.clearCache(true);
            UpdateFile.at(this).delete(); // поставленное обновление больше не нужно
            saved.edit().putLong("pages", updated).apply();
        } catch (PackageManager.NameNotFoundException error) {
            Log.w(TAG, "version", error);
        }
    }

    private static String quoted(String text) {
        return org.json.JSONObject.quote(text);
    }

    private boolean own(Uri url) {
        return home != null && url.toString().startsWith(home);
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        if (web != null) web.saveState(out);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web == null) {
            super.onBackPressed();
            return;
        }
        web.evaluateJavascript(CLOSE_DIALOG, closed -> {
            if ("true".equals(closed)) return;
            if (web.canGoBack()) web.goBack();
            else moveTaskToBack(true);
        });
    }

    /** Человек уходит из программы: дальше за выбранным следит фоновый обход. */
    @Override
    protected void onStop() {
        super.onStop();
        if (web != null) new Thread(() -> Watch.plan(getApplicationContext()), "lohvizor-plan").start();
    }

    @Override
    protected void onDestroy() {
        stopGreeting();
        if (web != null) {
            root.removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }

    private final class Pages extends WebViewClient {
        /** Чужие страницы открываем в обычном браузере: ключ и окно программы им не достаются. */
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (own(url)) return false;
            String scheme = String.valueOf(url.getScheme());
            if (scheme.equals("https") || scheme.equals("http") || scheme.equals("tg") || scheme.equals("mailto") || scheme.equals("tel")) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (ActivityNotFoundException error) {
                    Toast.makeText(MainActivity.this, R.string.no_app, Toast.LENGTH_LONG).show();
                }
            }
            return true;
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            view.evaluateJavascript(DOWNLOADS, null);
            if (start == null) return;
            // заставка лежит сверху, пока страница не нарисована: иначе мелькает пустой экран
            view.postVisualStateCallback(0, new WebView.VisualStateCallback() {
                @Override
                public void onComplete(long id) {
                    stopGreeting();
                }
            });
        }

        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            root.removeView(view);
            view.destroy();
            web = null;
            recreate();
            return true;
        }
    }

    private final class Files extends WebChromeClient {
        /** Своё окошко: обычное подписано «Страница на http://127.0.0.1 сообщает». */
        private boolean say(String text, JsResult result, boolean choice) {
            AlertDialog.Builder box = new AlertDialog.Builder(MainActivity.this).setMessage(text)
                    .setPositiveButton(android.R.string.ok, (d, which) -> result.confirm())
                    .setOnCancelListener(d -> result.cancel());
            if (choice) box.setNegativeButton(android.R.string.cancel, (d, which) -> result.cancel());
            box.show();
            return true;
        }

        @Override
        public boolean onJsAlert(WebView view, String url, String text, JsResult result) {
            return say(text, result, false);
        }

        @Override
        public boolean onJsConfirm(WebView view, String url, String text, JsResult result) {
            return say(text, result, true);
        }

        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> result, FileChooserParams params) {
            if (picked != null) picked.onReceiveValue(null);
            picked = result;
            try {
                startActivityForResult(params.createIntent(), PICK_FILE);
            } catch (ActivityNotFoundException error) {
                picked = null;
                return false;
            }
            return true;
        }
    }

    /** Всё, что странице доступно от телефона: сохранить файл, поставить обновление, спросить про уведомления. */
    private final class Phone {
        @JavascriptInterface
        public void save(String name, String content) {
            byte[] bytes = Base64.decode(content, Base64.DEFAULT);
            runOnUiThread(() -> {
                toSave = bytes;
                ask(name, name.endsWith(".csv") ? "text/csv" : "application/octet-stream");
            });
        }

        /** Копия данных: программа собрала её во внутренней папке, а человеку туда не попасть. */
        @JavascriptInterface
        public void keep(String path) {
            try {
                File copy = new File(path).getCanonicalFile();
                if (!copy.isFile() || !new File(getFilesDir(), "lohvizor/data/backups").getCanonicalFile().equals(copy.getParentFile())) return;
                runOnUiThread(() -> {
                    toKeep = copy;
                    ask(copy.getName(), "application/zip");
                });
            } catch (IOException error) {
                Log.e(TAG, "keep", error);
            }
        }

        /** Новую версию программа уже скачала и сверила. Подпись проверяет сама система, согласие спрашивает она же. */
        @JavascriptInterface
        public void install() {
            if (!UpdateFile.at(MainActivity.this).isFile()) return;
            runOnUiThread(() -> {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW)
                            .setDataAndType(UpdateFile.uri(MainActivity.this), UpdateFile.TYPE)
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK));
                } catch (ActivityNotFoundException error) {
                    Toast.makeText(MainActivity.this, R.string.no_app, Toast.LENGTH_LONG).show();
                }
            });
        }

        @JavascriptInterface
        public boolean notes() {
            return Watch.allowed(MainActivity.this);
        }

        /** Разрешить уведомления: сначала вопрос системы, а если она его больше не задаёт, её настройки. */
        @JavascriptInterface
        public void askNotes() {
            runOnUiThread(() -> {
                SharedPreferences saved = getPreferences(MODE_PRIVATE);
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU
                        && (!saved.getBoolean("asked", false) || shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS))) {
                    saved.edit().putBoolean("asked", true).apply();
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, NOTES);
                    return;
                }
                Intent settings = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                        ? new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName())
                        : new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", getPackageName(), null));
                startActivity(settings);
            });
        }

        /** Не гасить экран, пока качается обновление. */
        @JavascriptInterface
        public void awake(boolean on) {
            runOnUiThread(() -> root.setKeepScreenOn(on));
        }

        private void ask(String name, String type) {
            Intent where = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType(type).putExtra(Intent.EXTRA_TITLE, name);
            try {
                startActivityForResult(where, SAVE_FILE);
            } catch (ActivityNotFoundException error) {
                Toast.makeText(MainActivity.this, R.string.no_app, Toast.LENGTH_LONG).show();
            }
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_FILE && picked != null) {
            picked.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            picked = null;
        } else if (request == SAVE_FILE && result == RESULT_OK && data != null && data.getData() != null && (toSave != null || toKeep != null)) {
            byte[] bytes = toSave;
            File copy = toKeep;
            Uri target = data.getData();
            new Thread(() -> {
                int note = R.string.saved;
                try (InputStream in = copy != null ? new FileInputStream(copy) : new ByteArrayInputStream(bytes);
                     OutputStream out = getContentResolver().openOutputStream(target, "wt")) {
                    byte[] part = new byte[1 << 16];
                    for (int n; (n = in.read(part)) > 0; ) out.write(part, 0, n);
                } catch (Exception error) {
                    Log.e(TAG, "save", error);
                    note = R.string.not_saved;
                }
                if (copy != null) copy.delete();
                int shown = note;
                runOnUiThread(() -> Toast.makeText(this, shown, Toast.LENGTH_LONG).show());
            }, "lohvizor-save").start();
        }
        if (request == SAVE_FILE) {
            if (toKeep != null && result != RESULT_OK) toKeep.delete();
            toSave = null;
            toKeep = null;
        }
    }
}
