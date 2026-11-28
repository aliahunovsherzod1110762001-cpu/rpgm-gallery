package uz.rpgm.player;

import android.app.Activity;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.util.List;
import java.util.Locale;

public class MainActivity extends Activity {
    static final String HOST = "app.local";
    static final int REQ_FILES = 1, REQ_TREE = 2, REQ_ARCHIVE = 3;

    WebView web;
    ValueCallback<Uri[]> fileCb;
    volatile String pending = "{}";
    OutputStream saveOut;
    String saveWhere;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        setContentView(web);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(true);
        web.addJavascriptInterface(new Bridge(), "Android");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return serve(r.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (HOST.equals(u.getHost())) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) {}
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*");
                i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                try {
                    startActivityForResult(i, REQ_FILES);
                } catch (Exception e) {
                    fileCb = null;
                    return false;
                }
                return true;
            }
        });
        web.loadUrl("https://" + HOST + "/home.html");
    }

    WebResourceResponse serve(Uri u) {
        if (!HOST.equals(u.getHost())) return null;
        try {
            List<String> seg = u.getPathSegments();
            if (seg.size() >= 3 && "g".equals(seg.get(0))) {
                String id = seg.get(1);
                StringBuilder p = new StringBuilder();
                for (int i = 2; i < seg.size(); i++) {
                    if (i > 2) p.append('/');
                    p.append(seg.get(i));
                }
                String path = p.toString();
                Object f = Games.index(this, id).files.get(path.toLowerCase(Locale.ROOT));
                if (f == null) return Games.notFound();
                String qs = u.getQueryParameter("s"), qe = u.getQueryParameter("e");
                long st = qs == null ? -1 : Long.parseLong(qs);
                long en = qe == null ? -1 : Long.parseLong(qe);
                return Games.serve(this, f, path, st, en);
            }
            String path = u.getPath();
            if (path == null || path.equals("/")) path = "/home.html";
            String name = path.substring(1);
            String m = Games.mime(name);
            return new WebResourceResponse(m, Games.isText(m) ? "utf-8" : null, 200, "OK", Games.headers(), getAssets().open(name));
        } catch (Exception e) {
            return Games.notFound();
        }
    }

    void js(final String code) {
        runOnUiThread(new Runnable() {
            @Override public void run() { web.evaluateJavascript(code, null); }
        });
    }

    void toast(final String t) {
        runOnUiThread(new Runnable() {
            @Override public void run() { Toast.makeText(MainActivity.this, t, Toast.LENGTH_LONG).show(); }
        });
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req == REQ_FILES) {
            Uri[] r = null;
            if (res == RESULT_OK && data != null) {
                ClipData c = data.getClipData();
                if (c != null) {
                    r = new Uri[c.getItemCount()];
                    for (int k = 0; k < r.length; k++) r[k] = c.getItemAt(k).getUri();
                } else if (data.getData() != null) {
                    r = new Uri[]{data.getData()};
                }
            }
            if (fileCb != null) fileCb.onReceiveValue(r);
            fileCb = null;
            return;
        }
        if (req == REQ_TREE) {
            if (res == RESULT_OK && data != null && data.getData() != null) {
                final Uri tree = data.getData();
                try {
                    getContentResolver().takePersistableUriPermission(tree, Intent.FLAG_GRANT_READ_URI_PERMISSION);
                } catch (Exception ignored) {}
                js("window.onNativeStatus&&onNativeStatus('Сканирую папку…')");
                new Thread(new Runnable() {
                    @Override public void run() {
                        try {
                            JSONObject g = Games.add(MainActivity.this, tree, null, Games.treeName(tree), null);
                            js("window.onGamesChanged&&onGamesChanged(" + JSONObject.quote(g.optString("id")) + ")");
                        } catch (Exception e) {
                            js("window.onNativeStatus&&onNativeStatus(" + JSONObject.quote("Ошибка: " + e.getMessage()) + ",true)");
                        }
                    }
                }).start();
            } else {
                js("window.onNativeStatus&&onNativeStatus('')");
            }
            return;
        }
        if (req == REQ_ARCHIVE) {
            if (res == RESULT_OK && data != null && data.getData() != null) importArchive(data.getData());
            else js("window.onNativeStatus&&onNativeStatus('')");
            return;
        }
        super.onActivityResult(req, res, data);
    }

    void launchRgss(String id) {
        try {
            if (!Games.hasRgssEngine(this)) {
                status("Движок XP / VX / VX Ace не встроен в эту версию приложения.");
                return;
            }
            JSONObject g = Games.find(this, id);
            File base = g.optString("dir", "").length() > 0 ? new File(g.getString("dir")) : null;
            if (base == null && g.has("uri")) base = Games.treePath(this, Uri.parse(g.getString("uri")));
            if (base == null) {
                Games.copyToInternal(this, id, new Archive.Progress() {
                    @Override public void update(String text) { status(text); }
                });
                g = Games.find(this, id);
                base = new File(g.getString("dir"));
            }
            Games.Index ix = Games.index(this, id);
            File root = new File(base, ix.webRoot);
            // Stop a previous RGSS game: its Ruby VM cannot be restarted in place.
            android.app.ActivityManager am = (android.app.ActivityManager) getSystemService(ACTIVITY_SERVICE);
            List<android.app.ActivityManager.RunningAppProcessInfo> procs = am.getRunningAppProcesses();
            if (procs != null) {
                for (android.app.ActivityManager.RunningAppProcessInfo p : procs) {
                    if (p.processName != null && p.processName.endsWith(":rgss")) android.os.Process.killProcess(p.pid);
                }
            }
            Intent i = new Intent();
            i.setClassName(this, "com.mkxpz.MainActivity");
            i.putExtra("game_path", root.getAbsolutePath());
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            status("");
            startActivity(i);
        } catch (Throwable e) {
            js("window.onNativeStatus&&onNativeStatus(" + JSONObject.quote("Ошибка запуска: " + e.getMessage()) + ",true)");
        }
    }

    static String shortPath(File f) {
        String p = f.getAbsolutePath();
        int i = p.indexOf("/Download/");
        return i >= 0 ? "Загрузки/" + p.substring(i + 10) : "память приложения";
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.evaluateJavascript("window.onAppResume&&onAppResume()", null);
    }

    @Override
    public void onRequestPermissionsResult(int req, String[] perms, int[] res) {
        super.onRequestPermissionsResult(req, perms, res);
        if (web != null) web.evaluateJavascript("window.onAppResume&&onAppResume()", null);
    }

    void status(String t) {
        js("window.onNativeStatus&&onNativeStatus(" + JSONObject.quote(t) + ")");
    }

    void importArchive(final Uri src) {
        new Thread(new Runnable() {
            @Override public void run() {
                String id = String.valueOf(System.currentTimeMillis());
                String name = Archive.baseName(Archive.displayName(MainActivity.this, src));
                File dest = Games.downloadsTarget(MainActivity.this, name);
                if (dest == null) dest = new File(Games.gamesDir(MainActivity.this), id);
                try {
                    status("Распаковка в " + shortPath(dest) + "…");
                    Archive.extract(MainActivity.this, src, dest, new Archive.Progress() {
                        @Override public void update(String text) { status(text); }
                    });
                    status("Ищу игру в архиве…");
                    JSONObject g = Games.add(MainActivity.this, null, dest, name, id);
                    js("window.onGamesChanged&&onGamesChanged(" + JSONObject.quote(g.optString("id")) + ")");
                } catch (Throwable e) {
                    Games.deleteTree(dest);
                    js("window.onNativeStatus&&onNativeStatus(" + JSONObject.quote("Ошибка импорта: " + e.getMessage()) + ",true)");
                }
            }
        }).start();
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("(window.onBack&&onBack())?'1':'0'", new ValueCallback<String>() {
            @Override public void onReceiveValue(String v) {
                if (v != null && v.contains("1")) return;
                if (web.canGoBack()) web.goBack();
                else finish();
            }
        });
    }

    void closeSave() {
        try { if (saveOut != null) saveOut.close(); } catch (Exception ignored) {}
        saveOut = null;
    }

    final class Bridge {
        @JavascriptInterface
        public void addGame() {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
                    i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                    try {
                        startActivityForResult(i, REQ_TREE);
                    } catch (Exception e) {
                        toast("Выбор папки не поддерживается");
                    }
                }
            });
        }

        @JavascriptInterface
        public void importArchive() {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    i.addCategory(Intent.CATEGORY_OPENABLE);
                    i.setType("*/*");
                    try {
                        startActivityForResult(i, REQ_ARCHIVE);
                    } catch (Exception e) {
                        toast("Не удалось открыть выбор файла");
                    }
                }
            });
        }

        @JavascriptInterface
        public String listGames() { return Games.list(MainActivity.this).toString(); }

        @JavascriptInterface
        public void removeGame(String id) { Games.remove(MainActivity.this, id); }

        // ---------- Translator ----------
        @JavascriptInterface
        public String listData(String id) {
            try { return Games.dataJson(MainActivity.this, id); } catch (Exception e) { return "[]"; }
        }

        @JavascriptInterface
        public void translate(final int req, final String textsJson, final String src, final String tgt, final String engine, final String key) {
            new Thread(new Runnable() {
                @Override public void run() {
                    try {
                        org.json.JSONArray in = new org.json.JSONArray(textsJson);
                        String[] t = new String[in.length()];
                        for (int i = 0; i < t.length; i++) t[i] = in.getString(i);
                        String[] r = Translator.translate(t, src, tgt, engine, key);
                        org.json.JSONArray out = new org.json.JSONArray();
                        for (String x : r) out.put(x == null ? "" : x);
                        js("window.onTr&&onTr(" + req + "," + JSONObject.quote(out.toString()) + ",null)");
                    } catch (Throwable e) {
                        String m = e.getMessage() != null ? e.getMessage() : e.toString();
                        js("window.onTr&&onTr(" + req + ",null," + JSONObject.quote(m) + ")");
                    }
                }
            }).start();
        }

        File memFile(String id, String pair) {
            return new File(Games.trDir(MainActivity.this, id), "memory-" + pair.replaceAll("[^a-z-]", "") + ".json");
        }

        @JavascriptInterface
        public String loadMemory(String id, String pair) {
            String s = Games.readFile(memFile(id, pair));
            return s == null ? "{}" : s;
        }

        @JavascriptInterface
        public void saveMemory(String id, String pair, String json) {
            try { Games.writeText(memFile(id, pair), json); } catch (Exception ignored) {}
        }

        @JavascriptInterface
        public void clearTranslatedFiles(String id) {
            Games.deleteTree(new File(Games.trDir(MainActivity.this, id), "files"));
        }

        @JavascriptInterface
        public boolean saveTranslated(String id, String rel, String content) {
            try {
                File root = new File(Games.trDir(MainActivity.this, id), "files");
                Games.writeText(Archive.safe(root, rel.toLowerCase(Locale.ROOT)), content);
                return true;
            } catch (Exception e) {
                return false;
            }
        }

        @JavascriptInterface
        public void setTrOn(String id, boolean on) {
            getSharedPreferences("translations", MODE_PRIVATE).edit().putBoolean("on_" + id, on).apply();
        }

        @JavascriptInterface
        public void setTrMeta(String id, String meta) {
            getSharedPreferences("translations", MODE_PRIVATE).edit().putString("meta_" + id, meta).apply();
        }

        @JavascriptInterface
        public String trState(String id) {
            try {
                String[] l = new File(Games.trDir(MainActivity.this, id), "files").list();
                JSONObject o = new JSONObject();
                o.put("has", l != null && l.length > 0);
                o.put("on", Games.trOn(MainActivity.this, id));
                o.put("meta", new JSONObject(getSharedPreferences("translations", MODE_PRIVATE).getString("meta_" + id, "{}")));
                return o.toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public void clearTranslation(String id) {
            Games.deleteTree(new File(Games.trDir(MainActivity.this, id), "files"));
            getSharedPreferences("translations", MODE_PRIVATE).edit().remove("on_" + id).remove("meta_" + id).apply();
        }

        @JavascriptInterface
        public boolean hasStorage() { return Games.hasStorage(MainActivity.this); }

        @JavascriptInterface
        public void requestStorage() {
            runOnUiThread(new Runnable() {
                @Override public void run() {
                    try {
                        if (Build.VERSION.SDK_INT >= 30) {
                            Intent i = new Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                                    Uri.parse("package:" + getPackageName()));
                            startActivity(i);
                        } else {
                            requestPermissions(new String[]{android.Manifest.permission.WRITE_EXTERNAL_STORAGE,
                                    android.Manifest.permission.READ_EXTERNAL_STORAGE}, 7);
                        }
                    } catch (Exception e) {
                        try {
                            startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                        } catch (Exception e2) {
                            toast("Откройте настройки приложения и разрешите доступ к файлам");
                        }
                    }
                }
            });
        }

        @JavascriptInterface
        public boolean hasRgss() { return Games.hasRgssEngine(MainActivity.this); }

        @JavascriptInterface
        public void play(final String id) {
            JSONObject g = Games.find(MainActivity.this, id);
            if (g != null && Games.isRgss(g.optString("engine"))) {
                new Thread(new Runnable() {
                    @Override public void run() { launchRgss(id); }
                }).start();
                return;
            }
            Intent i = new Intent(MainActivity.this, GameActivity.class);
            i.putExtra("id", id);
            startActivity(i);
        }

        @JavascriptInterface
        public void requestFiles(final String id) {
            new Thread(new Runnable() {
                @Override public void run() {
                    try {
                        pending = Games.mediaJson(MainActivity.this, id);
                        js("window.onNativeFiles&&onNativeFiles()");
                    } catch (Exception e) {
                        js("window.onNativeStatus&&onNativeStatus(" + JSONObject.quote("Ошибка: " + e.getMessage()) + ",true)");
                    }
                }
            }).start();
        }

        @JavascriptInterface
        public String takeFiles() {
            String s = pending;
            pending = "{}";
            return s;
        }

        @JavascriptInterface
        public boolean saveStart(String name, String mime) {
            closeSave();
            try {
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues cv = new ContentValues();
                    cv.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
                    if (mime != null && mime.length() > 0) cv.put(MediaStore.MediaColumns.MIME_TYPE, mime);
                    cv.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/RPGM");
                    Uri u = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                    if (u == null) return false;
                    saveOut = getContentResolver().openOutputStream(u);
                    saveWhere = "Загрузки/RPGM/" + name;
                } else {
                    File d = new File(getExternalFilesDir(null), "RPGM");
                    d.mkdirs();
                    File f = new File(d, name);
                    saveOut = new FileOutputStream(f);
                    saveWhere = f.getAbsolutePath();
                }
                return saveOut != null;
            } catch (Exception e) {
                return false;
            }
        }

        @JavascriptInterface
        public boolean saveChunk(String b64) {
            try {
                saveOut.write(Base64.decode(b64, Base64.DEFAULT));
                return true;
            } catch (Exception e) {
                return false;
            }
        }

        @JavascriptInterface
        public String saveEnd() {
            closeSave();
            toast("Сохранено: " + saveWhere);
            return saveWhere;
        }
    }
}
