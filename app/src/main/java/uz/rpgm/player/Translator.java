package uz.rpgm.player;

import com.google.android.gms.tasks.Tasks;
import com.google.mlkit.common.model.DownloadConditions;
import com.google.mlkit.nl.translate.TranslateLanguage;
import com.google.mlkit.nl.translate.Translation;
import com.google.mlkit.nl.translate.TranslatorOptions;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.Locale;
import java.util.concurrent.TimeUnit;

/** Translation engines: Google ML Kit (on-device) and DeepL (API key). */
final class Translator {
    private Translator() {}

    private static com.google.mlkit.nl.translate.Translator mk;
    private static String mkPair;

    static synchronized String[] mlkit(String[] texts, String src, String tgt) throws Exception {
        String a = TranslateLanguage.fromLanguageTag(src), b = TranslateLanguage.fromLanguageTag(tgt);
        if (a == null || b == null) throw new Exception("Этот язык не поддерживается ML Kit");
        String pair = a + ">" + b;
        if (mk == null || !pair.equals(mkPair)) {
            if (mk != null) mk.close();
            mk = Translation.getClient(new TranslatorOptions.Builder().setSourceLanguage(a).setTargetLanguage(b).build());
            mkPair = pair;
            try {
                Tasks.await(mk.downloadModelIfNeeded(new DownloadConditions.Builder().build()), 15, TimeUnit.MINUTES);
            } catch (Exception e) {
                mk.close();
                mk = null;
                throw new Exception("Не удалось скачать языковую модель. Проверьте интернет. (" + e.getMessage() + ")");
            }
        }
        String[] out = new String[texts.length];
        for (int i = 0; i < texts.length; i++) {
            out[i] = Tasks.await(mk.translate(texts[i]), 2, TimeUnit.MINUTES);
        }
        return out;
    }

    static String deeplTarget(String t) {
        String u = t.toUpperCase(Locale.ROOT);
        if (u.equals("EN")) return "EN-US";
        if (u.equals("PT")) return "PT-BR";
        return u;
    }

    static String[] deepl(String[] texts, String src, String tgt, String key) throws Exception {
        key = key.trim();
        String host = key.endsWith(":fx") ? "api-free.deepl.com" : "api.deepl.com";
        HttpURLConnection c = (HttpURLConnection) new URL("https://" + host + "/v2/translate").openConnection();
        c.setRequestMethod("POST");
        c.setDoOutput(true);
        c.setConnectTimeout(20000);
        c.setReadTimeout(90000);
        c.setRequestProperty("Authorization", "DeepL-Auth-Key " + key);
        c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
        StringBuilder b = new StringBuilder();
        b.append("source_lang=").append(src.toUpperCase(Locale.ROOT));
        b.append("&target_lang=").append(deeplTarget(tgt));
        b.append("&preserve_formatting=1");
        for (String s : texts) b.append("&text=").append(URLEncoder.encode(s, "UTF-8"));
        OutputStream os = c.getOutputStream();
        os.write(b.toString().getBytes("UTF-8"));
        os.close();
        int code = c.getResponseCode();
        if (code != 200) {
            String why = code == 403 ? " — неверный ключ" : code == 456 ? " — лимит символов исчерпан" : code == 429 ? " — слишком много запросов, повтор" : "";
            throw new Exception("DeepL ответил " + code + why);
        }
        InputStream in = c.getInputStream();
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
        in.close();
        JSONArray arr = new JSONObject(new String(bo.toByteArray(), "UTF-8")).getJSONArray("translations");
        String[] out = new String[texts.length];
        for (int i = 0; i < out.length && i < arr.length(); i++) out[i] = arr.getJSONObject(i).getString("text");
        return out;
    }

    static String[] translate(String[] texts, String src, String tgt, String engine, String key) throws Exception {
        if ("deepl".equals(engine)) return deepl(texts, src, tgt, key);
        return mlkit(texts, src, tgt);
    }
}
