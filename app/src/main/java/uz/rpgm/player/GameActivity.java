package uz.rpgm.player;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.util.Locale;

/** Runs an RPG Maker MV / MZ game from its folder in a fullscreen WebView. */
public class GameActivity extends Activity {
    WebView web;
    String id, host, padJs = "";
    static final String INJECT = "<script src=\"/__rpgm/pad.js\"></script>";

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_FULLSCREEN);
        id = getIntent().getStringExtra("id");
        if (id == null) { finish(); return; }
        host = "g" + id + ".game.local";
        try { padJs = readAsset("pad.js"); } catch (Exception ignored) {}

        web = new WebView(this);
        web.setBackgroundColor(0xFF000000);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        web.setWebChromeClient(new WebChromeClient());
        web.addJavascriptInterface(new PadStore(), "PadStore");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (!host.equals(u.getHost())) return null;
                try {
                    Games.Index ix = Games.index(GameActivity.this, id);
                    String p = u.getPath();
                    if (p == null || p.equals("/")) p = "/index.html";
                    if (p.equals("/__rpgm/pad.js")) return Games.bytes("application/javascript", padJs.getBytes("UTF-8"));
                    String rel = ix.webRoot + p.substring(1);
                    Object f = ix.files.get(rel.toLowerCase(Locale.ROOT));
                    if (f == null) {
                        if (!p.startsWith("/icon/")) report("Нет файла: " + p.substring(1));
                        return Games.notFound();
                    }
                    File tf = Games.translatedFile(GameActivity.this, id, rel);
                    if (tf != null) return Games.serve(GameActivity.this, tf, rel, -1, -1);
                    if (r.isForMainFrame() || p.equalsIgnoreCase("/index.html")) {
                        String html = Games.readText(GameActivity.this, f);
                        int h = html.toLowerCase(Locale.ROOT).indexOf("<head");
                        int at = h < 0 ? 0 : html.indexOf('>', h) + 1;
                        html = html.substring(0, at) + INJECT + html.substring(at);
                        return Games.bytes("text/html", html.getBytes("UTF-8"));
                    }
                    return Games.serve(GameActivity.this, f, rel, -1, -1);
                } catch (Exception e) {
                    report("Ошибка чтения: " + e.getMessage());
                    return Games.notFound();
                }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return !host.equals(r.getUrl().getHost());
            }

        });
        web.loadUrl("https://" + host + "/index.html");
    }

    void report(final String msg) {
        runOnUiThread(new Runnable() {
            @Override public void run() {
                if (web != null) web.evaluateJavascript("window.__rpgmLog&&__rpgmLog(" + JSONObject.quote(msg) + ")", null);
            }
        });
    }

    final class PadStore {
        @JavascriptInterface
        public String load() { return getSharedPreferences("pad", MODE_PRIVATE).getString("layout", ""); }

        @JavascriptInterface
        public void save(String s) { getSharedPreferences("pad", MODE_PRIVATE).edit().putString("layout", s).apply(); }
    }

    String readAsset(String name) throws Exception {
        InputStream in = getAssets().open(name);
        try {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] b = new byte[8192];
            int n;
            while ((n = in.read(b)) > 0) bo.write(b, 0, n);
            return new String(bo.toByteArray(), "UTF-8");
        } finally {
            in.close();
        }
    }

    @Override
    public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (web != null) {
            web.evaluateJavascript("try{WebAudio._context&&WebAudio._context.suspend()}catch(e){}", null);
            web.onPause();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) {
            web.onResume();
            web.evaluateJavascript("try{WebAudio._context&&WebAudio._context.resume()}catch(e){}", null);
        }
    }

    @Override
    public void onBackPressed() {
        new AlertDialog.Builder(this)
                .setMessage("Выйти из игры? Несохранённый прогресс пропадёт.")
                .setPositiveButton("Выйти", new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int w) { finish(); }
                })
                .setNegativeButton("Остаться", null)
                .show();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
