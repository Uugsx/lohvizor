package io.github.uugsx.lohvizor;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Base64;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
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
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.OutputStream;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/** Окно программы: поднимает сервер внутри приложения и показывает его страницу. */
public class MainActivity extends Activity {
    private static final String TAG = "lohvizor";
    private static final int PICK_FILE = 1;
    private static final int SAVE_FILE = 2;
    /** Скачивание таблицы: WebView сам blob не сохраняет, отдаём содержимое приложению. */
    private static final String DOWNLOADS = "if (!window.__save) { window.__save = async (url, name) => {"
            + " const r = new FileReader(); r.onload = () => Phone.save(name, r.result.split(',')[1] || '');"
            + " r.readAsDataURL(await (await fetch(url)).blob()); };"
            + " document.addEventListener('click', (e) => { const a = e.target.closest && e.target.closest('a[download]');"
            + " if (a) { e.preventDefault(); window.__save(a.href, a.download || 'lohvizor'); } }, true); }";
    /** «Назад» сначала закрывает открытое окошко страницы. */
    private static final String CLOSE_DIALOG = "(() => { const d = document.querySelector('dialog[open]');"
            + " if (d) d.close(); return !!d; })()";

    private FrameLayout root;
    private TextView message;
    private WebView web;
    private String home;
    private ValueCallback<Uri[]> picked;
    private byte[] toSave;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        root = new FrameLayout(this);
        root.setOnApplyWindowInsetsListener(this::fit);
        message = new TextView(this);
        message.setText(R.string.starting);
        message.setTextSize(16);
        message.setPadding(48, 48, 48, 48);
        message.setGravity(Gravity.CENTER);
        root.addView(message, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(root);
        new Thread(() -> launch(state), "lohvizor-start").start();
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
            synchronized (MainActivity.class) {
                if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
            }
            List<PyObject> made = Python.getInstance().getModule("phone")
                    .callAttr("start", getFilesDir().getAbsolutePath(), Locale.getDefault().toString(), TimeZone.getDefault().getID())
                    .asList();
            String address = made.get(0).toString();
            String key = made.get(1).toString();
            runOnUiThread(() -> show(address, key, state));
        } catch (Throwable error) {
            Log.e(TAG, "start", error);
            runOnUiThread(() -> message.setText(getString(R.string.failed, String.valueOf(error.getMessage()))));
        }
    }

    @SuppressLint({"SetJavaScriptEnabled", "JavascriptInterface"})
    private void show(String address, String key, Bundle state) {
        if (isDestroyed()) return;
        home = address + "/";
        WebView.setWebContentsDebuggingEnabled((getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0);
        web = new WebView(this);
        web.setVisibility(View.INVISIBLE);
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
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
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

    @Override
    protected void onDestroy() {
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
            view.setVisibility(View.VISIBLE);
            message.setVisibility(View.GONE);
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

    /** Единственное, что странице доступно от телефона: предложить сохранить файл. */
    private final class Phone {
        @JavascriptInterface
        public void save(String name, String content) {
            byte[] bytes = Base64.decode(content, Base64.DEFAULT);
            runOnUiThread(() -> {
                toSave = bytes;
                Intent where = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType(name.endsWith(".csv") ? "text/csv" : "application/octet-stream").putExtra(Intent.EXTRA_TITLE, name);
                try {
                    startActivityForResult(where, SAVE_FILE);
                } catch (ActivityNotFoundException error) {
                    Toast.makeText(MainActivity.this, R.string.no_app, Toast.LENGTH_LONG).show();
                }
            });
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_FILE && picked != null) {
            picked.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            picked = null;
        } else if (request == SAVE_FILE && result == RESULT_OK && data != null && data.getData() != null && toSave != null) {
            byte[] bytes = toSave;
            Uri target = data.getData();
            new Thread(() -> {
                int note = R.string.saved;
                try (OutputStream out = getContentResolver().openOutputStream(target)) {
                    out.write(bytes);
                } catch (Exception error) {
                    Log.e(TAG, "save", error);
                    note = R.string.not_saved;
                }
                int shown = note;
                runOnUiThread(() -> Toast.makeText(this, shown, Toast.LENGTH_LONG).show());
            }, "lohvizor-save").start();
        }
        if (request == SAVE_FILE) toSave = null;
    }
}
