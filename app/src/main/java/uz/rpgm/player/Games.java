package uz.rpgm.player;

import android.content.ContentResolver;
import android.content.Context;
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

    /** Index of one game folder: lowercase relative path -> document uri. */
    static final class Index {
        final HashMap<String, Uri> files = new HashMap<String, Uri>();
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

    static synchronized void remove(Context c, String id) {
        JSONArray a = list(c), b = new JSONArray();
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i);
            if (o == null) continue;
            if (id.equals(o.optString("id"))) {
                try {
                    c.getContentResolver().releasePersistableUriPermission(Uri.parse(o.optString("uri")),
                            android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION);
                } catch (Exception ignored) {}
            } else b.put(o);
        }
        saveList(c, b);
        synchronized (CACHE) { CACHE.remove(id); }
    }

    /** Scan a newly picked folder, detect engine and title, store it. */
    static JSONObject add(Context c, Uri tree) throws Exception {
        String id = String.valueOf(System.currentTimeMillis());
        Index ix = scan(c, tree);
        JSONObject o = new JSONObject();
        o.put("id", id);
        o.put("uri", tree.toString());
        o.put("engine", ix.engine);
        o.put("root", ix.webRoot);
        o.put("name", title(c, tree, ix));
        o.put("count", ix.paths.size());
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
        Index ix = scan(c, Uri.parse(g.getString("uri")));
        synchronized (CACHE) { CACHE.put(id, ix); }
        return ix;
    }

    static Index scan(Context c, Uri tree) {
        Index ix = new Index();
        walk(c.getContentResolver(), tree, DocumentsContract.getTreeDocumentId(tree), "", ix, 0);
        String best = null;
        for (String p : ix.files.keySet()) {
            String root = null, eng = null;
            if (p.endsWith("js/rmmz_core.js")) { root = p.substring(0, p.length() - 15); eng = "MZ"; }
            else if (p.endsWith("js/rpg_core.js")) { root = p.substring(0, p.length() - 14); eng = "MV"; }
            if (root != null && ix.files.containsKey(root + "index.html") && (best == null || root.length() < best.length())) {
                best = root; ix.engine = eng;
            }
        }
        if (best != null) { ix.webRoot = best; return ix; }
        for (String p : ix.files.keySet()) {
            if (p.endsWith(".rgss3a")) { ix.engine = "VX Ace"; ix.webRoot = dir(p); return ix; }
            if (p.endsWith(".rgss2a")) { ix.engine = "VX"; ix.webRoot = dir(p); }
            if (p.endsWith(".rgssad") && !"VX".equals(ix.engine)) { ix.engine = "XP"; ix.webRoot = dir(p); }
        }
        return ix;
    }

    private static String dir(String p) {
        int i = p.lastIndexOf('/');
        return i < 0 ? "" : p.substring(0, i + 1);
    }

    private static void walk(ContentResolver cr, Uri tree, String docId, String prefix, Index ix, int depth) {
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
                    walk(cr, tree, id, prefix + name + "/", ix, depth + 1);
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

    private static String title(Context c, Uri tree, Index ix) {
        try {
            if ("MV".equals(ix.engine) || "MZ".equals(ix.engine)) {
                Uri sys = ix.files.get(ix.webRoot + "data/system.json");
                if (sys != null) {
                    String t = new JSONObject(readText(c, sys).replace("﻿", "")).optString("gameTitle", "").trim();
                    if (t.length() > 0) return t;
                }
            } else {
                Uri ini = ix.files.get(ix.webRoot + "game.ini");
                if (ini != null) {
                    for (String line : readText(c, ini).split("\\r?\\n")) {
                        if (line.toLowerCase(Locale.ROOT).startsWith("title=")) {
                            String t = line.substring(6).trim();
                            if (t.length() > 0) return t;
                        }
                    }
                }
            }
        } catch (Exception ignored) {}
        String d = DocumentsContract.getTreeDocumentId(tree);
        int i = Math.max(d.lastIndexOf('/'), d.lastIndexOf(':'));
        String n = i >= 0 ? d.substring(i + 1) : d;
        return n.length() > 0 ? n : "Игра";
    }

    static String readText(Context c, Uri u) throws IOException {
        InputStream in = c.getContentResolver().openInputStream(u);
        if (in == null) throw new IOException("read");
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
        if (e.equals("js")) return "application/javascript";
        if (e.equals("json")) return "application/json";
        if (e.equals("css")) return "text/css";
        if (e.equals("png")) return "image/png";
        if (e.equals("jpg") || e.equals("jpeg")) return "image/jpeg";
        if (e.equals("webp")) return "image/webp";
        if (e.equals("gif")) return "image/gif";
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

    /** Serve a whole file, or bytes [s, e) when s >= 0. */
    static WebResourceResponse serve(Context c, Uri u, String path, long s, long e) throws IOException {
        String m = mime(path);
        String enc = isText(m) ? "utf-8" : null;
        if (s < 0) {
            InputStream in = c.getContentResolver().openInputStream(u);
            if (in == null) return notFound();
            return new WebResourceResponse(m, enc, 200, "OK", headers(), in);
        }
        ParcelFileDescriptor pfd = c.getContentResolver().openFileDescriptor(u, "r");
        if (pfd == null) return notFound();
        FileInputStream in = new ParcelFileDescriptor.AutoCloseInputStream(pfd);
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
