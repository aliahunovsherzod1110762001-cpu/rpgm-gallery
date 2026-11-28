package uz.rpgm.player;

import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.webkit.WebResourceResponse;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/** Game library storage, folder indexing and file serving. */
public final class Games {
    private Games() {}

    static final String[] MEDIA = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".rpgmvp", ".png_",
            ".ogg", ".m4a", ".mp3", ".wav", ".mid", ".midi", ".rpgmvo", ".ogg_", ".rpgmvm", ".m4a_",
            ".webm", ".mp4", ".ogv", ".rgssad", ".rgss2a", ".rgss3a", "system.json"};

    /** Index of one game folder: lowercase relative path -> Uri (linked folder) or File (imported). */
    static final class Index {
        final HashMap<String, Object> files = new HashMap<String, Object>();
        final ArrayList<String> paths = new ArrayList<String>();
        final ArrayList<Long> sizes = new ArrayList<Long>();
        String webRoot = "";
        String engine = "?";
    }

    private static final HashMap<String, Index> CACHE = new HashMap<String, Index>();

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("games", Context.MODE_PRIVATE);
    }

    static synchronized JSONArray list(Context c) {
        try { return new JSONArray(prefs(c).getString("list", "[]")); } catch (Exception e) { return new JSONArray(); }
    }

    static synchronized void saveList(Context c, JSONArray a) {
        prefs(c).edit().putString("list", a.toString()).apply();
    }

    static JSONObject find(Context c, String id) {
        JSONArray a = list(c);
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            if (o != null && id.equals(o.optString("id"))) return o;
        }
        return null;
    }

    static File gamesDir(Context c) {
        File d = new File(c.getFilesDir(), "games");
        d.mkdirs();
        return d;
    }

    static void deleteTree(File f) {
        if (f == null || !f.exists()) return;
        File[] ch = f.listFiles();
        if (ch != null) for (File x : ch) deleteTree(x);
        f.delete();
    }

    static synchronized void remove(Context c, String id) {
        JSONArray a = list(c), b = new JSONArray();
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            if (o == null) continue;
            if (id.equals(o.optString("id"))) {
                String dir = o.optString("dir", "");
                if (dir.length() > 0 && !o.optBoolean("external")) {
                    deleteTree(new File(dir));
                } else if (o.has("uri")) {
                    try {
                        c.getContentResolver().releasePersistableUriPermission(Uri.parse(o.optString("uri")),
                                Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    } catch (Exception ignored) {}
                }
            } else b.put(o);
        }
        saveList(c, b);
        synchronized (CACHE) { CACHE.remove(id); }
        deleteTree(trDir(c, id));
        c.getSharedPreferences("translations", Context.MODE_PRIVATE).edit().remove("on_" + id).remove("meta_" + id).apply();
    }

    /** Register a linked folder (Uri tree) or an imported folder (File). */
    // ---------- Translations: stored apart from the game, served instead of the originals ----------

    static File trDir(Context c, String id) {
        return new File(new File(c.getFilesDir(), "translations"), id);
    }

    static boolean trOn(Context c, String id) {
        return c.getSharedPreferences("translations", Context.MODE_PRIVATE).getBoolean("on_" + id, false);
    }

    /** The translated copy of a game file, if translation is on and the file was translated. */
    static File translatedFile(Context c, String id, String rel) {
        if (!trOn(c, id)) return null;
        File f = new File(new File(trDir(c, id), "files"), rel.toLowerCase(Locale.ROOT));
        return f.isFile() ? f : null;
    }

    static String dataJson(Context c, String id) throws Exception {
        Index ix = index(c, id);
        String pre = (ix.webRoot + "data/").toLowerCase(Locale.ROOT);
        JSONArray a = new JSONArray();
        for (String p : ix.paths) {
            String l = p.toLowerCase(Locale.ROOT);
            if (l.startsWith(pre) && l.endsWith(".json") && l.indexOf('/', pre.length()) < 0) a.put(p);
        }
        return a.toString();
    }

    static void writeText(File f, String text) throws IOException {
        f.getParentFile().mkdirs();
        java.io.OutputStream o = new java.io.FileOutputStream(f);
        try { o.write(text.getBytes("UTF-8")); } finally { o.close(); }
    }

    static String readFile(File f) {
        try {
            if (!f.isFile()) return null;
            InputStream in = new FileInputStream(f);
            try {
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                byte[] b = new byte[65536];
                int n;
                while ((n = in.read(b)) > 0) bo.write(b, 0, n);
                return new String(bo.toByteArray(), "UTF-8");
            } finally { in.close(); }
        } catch (Exception e) {
            return null;
        }
    }

    /** "All files access" (Android 11+) or legacy storage permission (Android 8-10). */
    static boolean hasStorage(Context c) {
        if (android.os.Build.VERSION.SDK_INT >= 30) return android.os.Environment.isExternalStorageManager();
        return c.checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE) == android.content.pm.PackageManager.PERMISSION_GRANTED;
    }

    /** Real path of a SAF tree on primary storage or an SD card, if it can be read directly. */
    static File treePath(Context c, Uri tree) {
        try {
            if (!hasStorage(c)) return null;
            String d = DocumentsContract.getTreeDocumentId(tree);
            int i = d.indexOf(':');
            if (i < 0) return null;
            String vol = d.substring(0, i), rel = d.substring(i + 1);
            File base = "primary".equalsIgnoreCase(vol) ? android.os.Environment.getExternalStorageDirectory() : new File("/storage/" + vol);
            File f = rel.length() > 0 ? new File(base, rel) : base;
            return f.isDirectory() && f.canRead() ? f : null;
        } catch (Exception e) {
            return null;
        }
    }

    /** Download/RPGM Player/<name> (unique), when the app may write there. */
    static File downloadsTarget(Context c, String name) {
        if (!hasStorage(c)) return null;
        File root = new File(android.os.Environment.getExternalStoragePublicDirectory(android.os.Environment.DIRECTORY_DOWNLOADS), "RPGM Player");
        String clean = name.replaceAll("[\\\\/:*?\"<>|]", "_").trim();
        if (clean.length() == 0) clean = "Игра";
        File f = new File(root, clean);
        for (int n = 2; f.exists(); n++) f = new File(root, clean + " (" + n + ")");
        return f.mkdirs() ? f : null;
    }

    static JSONObject add(Context c, Uri tree, File dir, String fallbackName, String id) throws Exception {
        if (id == null) id = String.valueOf(System.currentTimeMillis());
        Index ix = tree != null ? scanTree(c, tree) : scanDir(dir);
        JSONObject o = new JSONObject();
        o.put("id", id);
        if (tree != null) o.put("uri", tree.toString());
        if (dir != null) o.put("dir", dir.getAbsolutePath());
        o.put("engine", ix.engine);
        o.put("root", ix.webRoot);
        o.put("name", title(c, ix, fallbackName));
        o.put("count", ix.paths.size());
        o.put("imported", dir != null);
        o.put("external", dir != null && !dir.getAbsolutePath().startsWith(c.getFilesDir().getAbsolutePath()));
        synchronized (Games.class) {
            JSONArray a = list(c);
            a.put(o);
            saveList(c, a);
        }
        synchronized (CACHE) { CACHE.put(id, ix); }
        return o;
    }

    static Index index(Context c, String id) throws Exception {
        synchronized (CACHE) {
            Index ix = CACHE.get(id);
            if (ix != null) return ix;
        }
        JSONObject g = find(c, id);
        if (g == null) throw new IOException("Игра не найдена");
        String dir = g.optString("dir", "");
        Index ix = dir.length() > 0 ? scanDir(new File(dir)) : scanTree(c, Uri.parse(g.getString("uri")));
        synchronized (CACHE) { CACHE.put(id, ix); }
        return ix;
    }

    static Index scanTree(Context c, Uri tree) {
        Index ix = new Index();
        walkTree(c.getContentResolver(), tree, DocumentsContract.getTreeDocumentId(tree), "", ix, 0);
        detect(ix);
        return ix;
    }

    static Index scanDir(File dir) {
        Index ix = new Index();
        walkDir(dir, "", ix, 0);
        detect(ix);
        return ix;
    }

    static void detect(Index ix) {
        String best = null;
        for (String p : ix.files.keySet()) {
            String root = null, eng = null;
            if (p.endsWith("js/rmmz_core.js")) { root = p.substring(0, p.length() - 15); eng = "MZ"; }
            else if (p.endsWith("js/rpg_core.js")) { root = p.substring(0, p.length() - 14); eng = "MV"; }
            if (root != null && ix.files.containsKey(root + "index.html") && (best == null || root.length() < best.length())) {
                best = root; ix.engine = eng;
            }
        }
        if (best != null) { ix.webRoot = best; return; }
        String[][] rgss = {
                {".rgss3a", "VX Ace"}, {"data/scripts.rvdata2", "VX Ace"},
                {".rgss2a", "VX"}, {"data/scripts.rvdata", "VX"},
                {".rgssad", "XP"}, {"data/scripts.rxdata", "XP"}};
        for (String[] r : rgss) {
            String found = null;
            for (String p : ix.files.keySet()) {
                if (!p.endsWith(r[0])) continue;
                String root = r[0].startsWith(".") ? dir(p) : p.substring(0, p.length() - r[0].length());
                if (found == null || root.length() < found.length()) found = root;
            }
            if (found != null) { ix.engine = r[1]; ix.webRoot = found; return; }
        }
        if (!"?".equals(ix.engine)) return;
        for (String p : ix.files.keySet()) {
            if (p.endsWith("rpg_rt.ldb")) { ix.engine = "2000/2003"; ix.webRoot = dir(p); return; }
        }
        // Any other HTML5 game: the shortest index.html
        for (String p : ix.files.keySet()) {
            if (p.equals("index.html") || p.endsWith("/index.html")) {
                String r = dir(p);
                if (best == null || r.length() < best.length()) best = r;
            }
        }
        if (best != null) { ix.engine = "HTML5"; ix.webRoot = best; }
    }

    static boolean isRgss(String engine) {
        return "XP".equals(engine) || "VX".equals(engine) || "VX Ace".equals(engine);
    }

    /** True when the RGSS engine module (mkxp-z) is packaged in this build. */
    static boolean hasRgssEngine(Context c) {
        try {
            Class.forName("com.mkxpz.MainActivity", false, c.getClassLoader());
            return true;
        } catch (Throwable t) {
            return false;
        }
    }

    /** Copies a linked (SAF) game folder into the app so native engines can read it. */
    static void copyToInternal(Context c, String id, Archive.Progress p) throws Exception {
        JSONObject g = find(c, id);
        if (g == null) throw new IOException("Игра не найдена");
        if (g.optString("dir", "").length() > 0) return;
        Index ix = index(c, id);
        File dest = new File(gamesDir(c), id);
        byte[] buf = new byte[1 << 16];
        try {
            for (int i = 0; i < ix.paths.size(); i++) {
                String rel = ix.paths.get(i);
                Object src = ix.files.get(rel.toLowerCase(Locale.ROOT));
                File f = Archive.safe(dest, rel);
                f.getParentFile().mkdirs();
                InputStream in = open(c, src);
                java.io.OutputStream out = new java.io.FileOutputStream(f);
                try {
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                } finally {
                    in.close();
                    out.close();
                }
                if (i % 25 == 0) p.update("Копирую игру: " + (i + 1) + " / " + ix.paths.size());
            }
        } catch (Exception e) {
            deleteTree(dest);
            throw e;
        }
        synchronized (Games.class) {
            JSONArray a = list(c);
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.optJSONObject(i);
                if (o != null && id.equals(o.optString("id"))) {
                    try {
                        c.getContentResolver().releasePersistableUriPermission(Uri.parse(o.optString("uri")), Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    } catch (Exception ignored) {}
                    o.remove("uri");
                    o.put("dir", dest.getAbsolutePath());
                    o.put("imported", true);
                }
            }
            saveList(c, a);
        }
        synchronized (CACHE) { CACHE.remove(id); }
    }

    private static String dir(String p) {
        int i = p.lastIndexOf('/');
        return i < 0 ? "" : p.substring(0, i + 1);
    }

    private static void walkTree(ContentResolver cr, Uri tree, String docId, String prefix, Index ix, int depth) {
        if (depth > 14) return;
        Uri ch = DocumentsContract.buildChildDocumentsUriUsingTree(tree, docId);
        Cursor cur = null;
        try {
            cur = cr.query(ch, new String[]{
                    DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                    DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                    DocumentsContract.Document.COLUMN_MIME_TYPE,
                    DocumentsContract.Document.COLUMN_SIZE}, null, null, null);
            if (cur == null) return;
            while (cur.moveToNext()) {
                String id = cur.getString(0), name = cur.getString(1), mime = cur.getString(2);
                long size = cur.isNull(3) ? 0 : cur.getLong(3);
                if (id == null || name == null) continue;
                if (DocumentsContract.Document.MIME_TYPE_DIR.equals(mime)) {
                    walkTree(cr, tree, id, prefix + name + "/", ix, depth + 1);
                } else {
                    String rel = prefix + name;
                    ix.files.put(rel.toLowerCase(Locale.ROOT), DocumentsContract.buildDocumentUriUsingTree(tree, id));
                    ix.paths.add(rel);
                    ix.sizes.add(size);
                }
            }
        } catch (Exception ignored) {
        } finally {
            if (cur != null) cur.close();
        }
    }

    private static void walkDir(File d, String prefix, Index ix, int depth) {
        if (depth > 14) return;
        File[] ch = d.listFiles();
        if (ch == null) return;
        for (File f : ch) {
            if (f.isDirectory()) walkDir(f, prefix + f.getName() + "/", ix, depth + 1);
            else {
                String rel = prefix + f.getName();
                ix.files.put(rel.toLowerCase(Locale.ROOT), f);
                ix.paths.add(rel);
                ix.sizes.add(f.length());
            }
        }
    }

    private static String title(Context c, Index ix, String fallback) {
        try {
            if ("MV".equals(ix.engine) || "MZ".equals(ix.engine)) {
                Object sys = ix.files.get(ix.webRoot + "data/system.json");
                if (sys != null) {
                    String t = new JSONObject(readText(c, sys).replace("﻿", "")).optString("gameTitle", "").trim();
                    if (t.length() > 0) return t;
                }
            } else {
                Object ini = ix.files.get(ix.webRoot + "game.ini");
                if (ini == null) ini = ix.files.get(ix.webRoot + "rpg_rt.ini");
                if (ini != null) {
                    for (String line : readText(c, ini).split("\\r?\\n")) {
                        String l = line.trim();
                        if (l.toLowerCase(Locale.ROOT).startsWith("title=") || l.toLowerCase(Locale.ROOT).startsWith("gametitle=")) {
                            String t = l.substring(l.indexOf('=') + 1).trim();
                            if (t.length() > 0) return t;
                        }
                    }
                }
            }
        } catch (Exception ignored) {}
        return fallback != null && fallback.length() > 0 ? fallback : "Игра";
    }

    static String treeName(Uri tree) {
        String d = DocumentsContract.getTreeDocumentId(tree);
        int i = Math.max(d.lastIndexOf('/'), d.lastIndexOf(':'));
        return i >= 0 ? d.substring(i + 1) : d;
    }

    static InputStream open(Context c, Object f) throws IOException {
        if (f instanceof File) return new FileInputStream((File) f);
        InputStream in = c.getContentResolver().openInputStream((Uri) f);
        if (in == null) throw new IOException("read");
        return in;
    }

    static String readText(Context c, Object f) throws IOException {
        InputStream in = open(c, f);
        try {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] b = new byte[16384];
            int n;
            while ((n = in.read(b)) > 0) bo.write(b, 0, n);
            return new String(bo.toByteArray(), "UTF-8");
        } finally {
            in.close();
        }
    }

    /** JSON list of media files of a game, for the gallery. */
    static String mediaJson(Context c, String id) throws Exception {
        Index ix = index(c, id);
        JSONArray a = new JSONArray();
        for (int i = 0; i < ix.paths.size(); i++) {
            String p = ix.paths.get(i), l = p.toLowerCase(Locale.ROOT);
            boolean ok = false;
            for (String e : MEDIA) if (l.endsWith(e)) { ok = true; break; }
            if (!ok) continue;
            JSONObject o = new JSONObject();
            o.put("n", p);
            o.put("s", ix.sizes.get(i));
            a.put(o);
        }
        JSONObject r = new JSONObject();
        r.put("id", id);
        r.put("files", a);
        return r.toString();
    }

    static String mime(String path) {
        String p = path.toLowerCase(Locale.ROOT);
        int i = p.lastIndexOf('.');
        String e = i < 0 ? "" : p.substring(i + 1);
        if (e.equals("html") || e.equals("htm")) return "text/html";
        if (e.equals("js") || e.equals("mjs")) return "application/javascript";
        if (e.equals("json")) return "application/json";
        if (e.equals("css")) return "text/css";
        if (e.equals("wasm")) return "application/wasm";
        if (e.equals("png")) return "image/png";
        if (e.equals("jpg") || e.equals("jpeg")) return "image/jpeg";
        if (e.equals("webp")) return "image/webp";
        if (e.equals("gif")) return "image/gif";
        if (e.equals("bmp")) return "image/bmp";
        if (e.equals("ogg")) return "audio/ogg";
        if (e.equals("m4a")) return "audio/mp4";
        if (e.equals("mp3")) return "audio/mpeg";
        if (e.equals("wav")) return "audio/wav";
        if (e.equals("webm")) return "video/webm";
        if (e.equals("mp4")) return "video/mp4";
        if (e.equals("ttf")) return "font/ttf";
        if (e.equals("otf")) return "font/otf";
        if (e.equals("woff")) return "font/woff";
        if (e.equals("woff2")) return "font/woff2";
        if (e.equals("svg")) return "image/svg+xml";
        if (e.equals("txt") || e.equals("csv")) return "text/plain";
        return "application/octet-stream";
    }

    static boolean isText(String mime) {
        return mime.startsWith("text/") || mime.equals("application/javascript") || mime.equals("application/json") || mime.equals("image/svg+xml");
    }

    static WebResourceResponse notFound() {
        return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", headers(), new ByteArrayInputStream(new byte[0]));
    }

    static Map<String, String> headers() {
        HashMap<String, String> h = new HashMap<String, String>();
        h.put("Access-Control-Allow-Origin", "*");
        h.put("Cache-Control", "no-cache");
        return h;
    }

    static WebResourceResponse bytes(String mime, byte[] data) {
        return new WebResourceResponse(mime, isText(mime) ? "utf-8" : null, 200, "OK", headers(), new ByteArrayInputStream(data));
    }

    /** Serve a whole file, or bytes [s, e) when s >= 0. */
    static WebResourceResponse serve(Context c, Object f, String path, long s, long e) throws IOException {
        String m = mime(path);
        if (s < 0) {
            return new WebResourceResponse(m, isText(m) ? "utf-8" : null, 200, "OK", headers(), open(c, f));
        }
        FileInputStream in;
        if (f instanceof File) {
            in = new FileInputStream((File) f);
        } else {
            ParcelFileDescriptor pfd = c.getContentResolver().openFileDescriptor((Uri) f, "r");
            if (pfd == null) return notFound();
            in = new ParcelFileDescriptor.AutoCloseInputStream(pfd);
        }
        try {
            in.getChannel().position(s);
        } catch (Exception ex) {
            long left = s;
            while (left > 0) {
                long k = in.skip(left);
                if (k <= 0) break;
                left -= k;
            }
        }
        return new WebResourceResponse("application/octet-stream", null, 200, "OK", headers(), new Limited(in, Math.max(0, e - s)));
    }

    static final class Limited extends FilterInputStream {
        long left;
        Limited(InputStream in, long n) { super(in); left = n; }
        @Override public int read() throws IOException {
            if (left <= 0) return -1;
            int b = super.read();
            if (b >= 0) left--;
            return b;
        }
        @Override public int read(byte[] b, int off, int len) throws IOException {
            if (left <= 0) return -1;
            int n = super.read(b, off, (int) Math.min(len, left));
            if (n > 0) left -= n;
            return n;
        }
        @Override public int available() throws IOException {
            return (int) Math.min(super.available(), left);
        }
    }
}
