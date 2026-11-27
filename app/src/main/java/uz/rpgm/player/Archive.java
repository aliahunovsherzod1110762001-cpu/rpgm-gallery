package uz.rpgm.player;

import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;

import com.github.junrar.Junrar;

import org.apache.commons.compress.archivers.sevenz.SevenZArchiveEntry;
import org.apache.commons.compress.archivers.sevenz.SevenZFile;
import org.apache.commons.compress.archivers.zip.ZipArchiveEntry;
import org.apache.commons.compress.archivers.zip.ZipArchiveInputStream;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.Charset;
import java.nio.charset.CodingErrorAction;

/** Unpacks ZIP / 7z / RAR (RAR4) archives into the app's private storage. */
final class Archive {
    private Archive() {}

    interface Progress { void update(String text); }

    static String displayName(Context c, Uri u) {
        Cursor cur = null;
        try {
            cur = c.getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null);
            if (cur != null && cur.moveToFirst()) return cur.getString(0);
        } catch (Exception ignored) {
        } finally {
            if (cur != null) cur.close();
        }
        return "game";
    }

    /** Returns the name without extension. */
    static String baseName(String n) {
        int i = n.lastIndexOf('.');
        return i > 0 ? n.substring(0, i) : n;
    }

    static void extract(Context c, Uri src, File dest, Progress p) throws Exception {
        File tmp = new File(c.getCacheDir(), "import.tmp");
        p.update("Копирую архив…");
        InputStream in = c.getContentResolver().openInputStream(src);
        if (in == null) throw new IOException("Не удалось открыть архив");
        long total = copy(in, new FileOutputStream(tmp), p);
        try {
            byte[] head = new byte[8];
            FileInputStream hf = new FileInputStream(tmp);
            int hn = hf.read(head);
            hf.close();
            if (hn < 4) throw new IOException("Пустой файл");
            dest.mkdirs();
            if (head[0] == 'P' && head[1] == 'K') unzip(tmp, dest, p);
            else if (head[0] == '7' && head[1] == 'z' && (head[2] & 0xff) == 0xBC && (head[3] & 0xff) == 0xAF) un7z(tmp, dest, p);
            else if (head[0] == 'R' && head[1] == 'a' && head[2] == 'r' && head[3] == '!') unrar(tmp, dest, p, hn >= 7 && head[6] == 1);
            else throw new IOException("Формат не поддерживается. Нужен ZIP, 7z или RAR.");
        } finally {
            tmp.delete();
        }
        if (total < 0) throw new IOException("copy");
    }

    static long copy(InputStream in, OutputStream out, Progress p) throws IOException {
        byte[] b = new byte[1 << 16];
        long t = 0, last = 0;
        int n;
        try {
            while ((n = in.read(b)) > 0) {
                out.write(b, 0, n);
                t += n;
                if (p != null && t - last > (8 << 20)) { last = t; p.update("Копирую архив… " + (t >> 20) + " МБ"); }
            }
        } finally {
            in.close();
            out.close();
        }
        return t;
    }

    static File safe(File dest, String name) throws IOException {
        name = name.replace('\\', '/');
        while (name.startsWith("/")) name = name.substring(1);
        File f = new File(dest, name);
        String root = dest.getCanonicalPath() + File.separator;
        if (!f.getCanonicalPath().startsWith(root)) throw new IOException("Небезопасный путь в архиве: " + name);
        return f;
    }

    static String decodeName(byte[] raw) {
        try {
            return Charset.forName("UTF-8").newDecoder()
                    .onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(raw)).toString();
        } catch (CharacterCodingException e) {
            try { return new String(raw, "Shift_JIS"); } catch (Exception e2) { return new String(raw); }
        }
    }

    static void unzip(File zip, File dest, Progress p) throws Exception {
        ZipArchiveInputStream z = new ZipArchiveInputStream(new BufferedInputStream(new FileInputStream(zip), 1 << 16), "UTF-8", true, true);
        int n = 0;
        try {
            ZipArchiveEntry e;
            byte[] buf = new byte[1 << 16];
            while ((e = z.getNextZipEntry()) != null) {
                String name = decodeName(e.getRawName());
                File f = safe(dest, name);
                if (e.isDirectory() || name.endsWith("/")) { f.mkdirs(); continue; }
                if (!z.canReadEntryData(e)) throw new IOException("Архив зашифрован или использует неподдерживаемое сжатие: " + name);
                f.getParentFile().mkdirs();
                OutputStream out = new FileOutputStream(f);
                try {
                    int r;
                    while ((r = z.read(buf)) > 0) out.write(buf, 0, r);
                } finally {
                    out.close();
                }
                if (++n % 50 == 0) p.update("Распаковка: " + n + " файлов");
            }
        } finally {
            z.close();
        }
    }

    @SuppressWarnings("deprecation")
    static void un7z(File file, File dest, Progress p) throws Exception {
        SevenZFile z = new SevenZFile(file);
        int n = 0;
        try {
            SevenZArchiveEntry e;
            byte[] buf = new byte[1 << 16];
            while ((e = z.getNextEntry()) != null) {
                File f = safe(dest, e.getName());
                if (e.isDirectory()) { f.mkdirs(); continue; }
                f.getParentFile().mkdirs();
                OutputStream out = new FileOutputStream(f);
                try {
                    int r;
                    while ((r = z.read(buf)) > 0) out.write(buf, 0, r);
                } finally {
                    out.close();
                }
                if (++n % 50 == 0) p.update("Распаковка: " + n + " файлов");
            }
        } finally {
            z.close();
        }
    }

    static void unrar(File file, File dest, Progress p, boolean rar5) throws Exception {
        if (rar5) throw new IOException("Архивы RAR5 пока не поддерживаются. Перепакуйте игру в ZIP или 7z (например, в ZArchiver).");
        p.update("Распаковка RAR…");
        Junrar.extract(file, dest);
    }
}
