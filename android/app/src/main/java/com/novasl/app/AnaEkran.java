package com.novasl.app;

import android.annotation.SuppressLint;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Message;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.activity.OnBackPressedCallback;
import androidx.activity.result.ActivityResultLauncher;
import androidx.appcompat.app.AppCompatActivity;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

import com.journeyapps.barcodescanner.ScanContract;
import com.journeyapps.barcodescanner.ScanOptions;

/** Nova Sl: bilgisayardaki Nova Sl motoruna bağlanan Android kabuğu.
 *  Uzaktan erişim: motor tünel adresini kullanıcıya özel buluşma kanalına İMZALI bırakır; uygulama adres
 *  değişince imzayı doğrulayıp yeni adrese geçer. İmzası tutmayan adrese asla gitmez. */
public class AnaEkran extends AppCompatActivity {
    private static final String BASLANGIC = "file:///android_asset/baslangic.html";
    private static final String VARSAYILAN_BULUSMA = "https://ntfy.sh";
    private volatile boolean kesifte = false;
    private WebView web;
    private SharedPreferences ayar;

    private final ActivityResultLauncher<ScanOptions> qrOkuyucu =
            registerForActivityResult(new ScanContract(), sonuc -> {
                if (sonuc.getContents() != null) adresiKullan(sonuc.getContents().trim());
            });

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle kayit) {
        super.onCreate(kayit);
        ayar = getSharedPreferences("nova", MODE_PRIVATE);
        web = new WebView(this);
        web.setBackgroundColor(Color.BLACK);
        setContentView(web);

        WebSettings w = web.getSettings();
        w.setJavaScriptEnabled(true);
        w.setDomStorageEnabled(true);
        w.setSupportMultipleWindows(true);
        w.setJavaScriptCanOpenWindowsAutomatically(true);
        w.setMediaPlaybackRequiresUserGesture(true);
        w.setAllowFileAccess(false);
        w.setUserAgentString(w.getUserAgentString() + " NovaSlApp/1");

        web.addJavascriptInterface(new Kopru(), "NovaApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest istek) {
                Uri u = istek.getUrl();
                if (bizim(u)) return false;
                disariAc(u);
                return true;
            }
            @Override
            public void onReceivedError(WebView v, WebResourceRequest istek, WebResourceError hata) {
                if (istek.isForMainFrame() && !istek.getUrl().toString().startsWith("file:")) kesfet(false);
            }
            @Override
            public void onReceivedHttpError(WebView v, WebResourceRequest istek, WebResourceResponse yanit) {
                // eski tünel adresi Cloudflare'de 502/530 döner: yeni adresi bul
                if (istek.isForMainFrame() && yanit.getStatusCode() >= 500) kesfet(false);
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onCreateWindow(WebView v, boolean dialog, boolean kullanici, Message sonuc) {
                WebView gecici = new WebView(AnaEkran.this);
                gecici.setWebViewClient(new WebViewClient() {
                    @Override
                    public boolean shouldOverrideUrlLoading(WebView g, WebResourceRequest istek) {
                        disariAc(istek.getUrl());
                        g.destroy();
                        return true;
                    }
                });
                ((WebView.WebViewTransport) sonuc.obj).setWebView(gecici);
                sonuc.sendToTarget();
                return true;
            }
        });
        web.setDownloadListener((url, ua, cd, tip, boy) -> disariAc(Uri.parse(url)));

        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override public void handleOnBackPressed() {
                if (web.canGoBack()) web.goBack(); else finish();
            }
        });

        String adres = ayar.getString("adres", "");
        if (kayit != null) web.restoreState(kayit);
        else web.loadUrl(adres.isEmpty() ? BASLANGIC : adres);
    }

    @Override
    protected void onSaveInstanceState(Bundle d) { super.onSaveInstanceState(d); web.saveState(d); }

    private boolean bizim(Uri u) {
        if (u.toString().startsWith(BASLANGIC)) return true;
        Uri a = Uri.parse(ayar.getString("adres", ""));
        return a.getHost() != null && a.getHost().equals(u.getHost()) && a.getPort() == u.getPort();
    }

    private void disariAc(Uri u) {
        try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (Exception ignored) { }
    }

    /** QR içeriği ya da elle girilen adres:
     *  https://xxx.trycloudflare.com/m/#e=KOD&n=AG&k=SIR  (her yerden)  ya da  http://IP:8766/m/#e=KOD  (ev ağı) */
    private void adresiKullan(String metin) {
        String s = metin;
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://" + s;
        Uri u = Uri.parse(s);
        if (u.getHost() == null || u.getHost().isEmpty()) {
            web.loadUrl(BASLANGIC + "?hata=2");
            return;
        }
        String taban = u.getScheme() + "://" + u.getHost();
        if (u.getPort() > 0) taban += ":" + u.getPort();
        else if ("http".equals(u.getScheme())) taban += ":8766";
        taban += "/m/";
        SharedPreferences.Editor e = ayar.edit().putString("adres", taban);
        String parca = u.getFragment();
        if (parca != null) {
            Uri p = Uri.parse("x://y/?" + parca);
            String n = p.getQueryParameter("n"), k = p.getQueryParameter("k"), b = p.getQueryParameter("b");
            if (n != null && k != null) e.putString("ag", n).putString("sir", k)
                    .putString("bulusma", b != null && b.startsWith("https://") ? b : VARSAYILAN_BULUSMA);
        }
        e.apply();
        web.loadUrl(parca != null && parca.startsWith("e=") ? taban + "#" + parca : taban);
    }

    /** Bağlantı koptu: buluşma kanalındaki en yeni geçerli imzalı adrese geç; yoksa hata sayfası. */
    private void kesfet(boolean sayfadan) {
        String ag = ayar.getString("ag", ""), sir = ayar.getString("sir", "");
        if (ag.isEmpty() || sir.isEmpty()) { runOnUiThread(() -> web.loadUrl(BASLANGIC + "?hata=1")); return; }
        if (kesifte) return;
        kesifte = true;
        String bulusma = ayar.getString("bulusma", VARSAYILAN_BULUSMA);
        new Thread(() -> {
            String yeni = null;
            try { yeni = sonAdres(bulusma, ag, sir); } catch (Exception ignored) { }
            final String bulunan = yeni;
            runOnUiThread(() -> {
                kesifte = false;
                String eski = ayar.getString("adres", "");
                if (bulunan != null && !(bulunan + "/m/").equals(eski)) {
                    ayar.edit().putString("adres", bulunan + "/m/").apply();
                    web.loadUrl(bulunan + "/m/");
                } else if (sayfadan) {      // adres aynı: sayfada kal, sadece uyar
                    web.evaluateJavascript("kesifte=false;hata('Bilgisayara ulaşılamadı. Bilgisayar açık ve Nova Sl çalışıyor mu?')", null);
                } else {
                    web.loadUrl(BASLANGIC + "?hata=1");
                }
            });
        }).start();
    }

    private static String sonAdres(String bulusma, String ag, String sir) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(bulusma + "/" + ag + "/json?poll=1&since=all").openConnection();
        c.setConnectTimeout(10000); c.setReadTimeout(15000);
        String enIyi = null; long enYeni = -1;
        try (BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8))) {
            for (String satir; (satir = r.readLine()) != null; ) {
                try {
                    JSONObject m = new JSONObject(new JSONObject(satir).optString("message", ""));
                    String u = m.getString("u"); long t = m.getLong("t"); String imza = m.getString("s");
                    if (u.startsWith("https://") && imzaDogru(sir, u + "|" + t, imza) && t > enYeni) { enYeni = t; enIyi = u; }
                } catch (Exception ignored) { }
            }
        } finally { c.disconnect(); }
        return enIyi;
    }

    private static boolean imzaDogru(String sir, String veri, String imza) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(sir.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
        byte[] h = mac.doFinal(veri.getBytes(StandardCharsets.UTF_8));
        StringBuilder sb = new StringBuilder();
        for (byte x : h) sb.append(String.format("%02x", x));
        return MessageDigest.isEqual(sb.toString().getBytes(StandardCharsets.UTF_8), imza.getBytes(StandardCharsets.UTF_8));
    }

    private class Kopru {
        @JavascriptInterface public void qrOku() {
            runOnUiThread(() -> {
                ScanOptions o = new ScanOptions();
                o.setDesiredBarcodeFormats(ScanOptions.QR_CODE);
                o.setPrompt("Bilgisayardaki QR kodu okut");
                o.setBeepEnabled(false);
                o.setOrientationLocked(false);
                qrOkuyucu.launch(o);
            });
        }
        @JavascriptInterface public void adresGir(String adres) {
            runOnUiThread(() -> adresiKullan(adres));
        }
        @JavascriptInterface public void tekrarDene() {
            runOnUiThread(() -> {
                String a = ayar.getString("adres", "");
                web.loadUrl(a.isEmpty() ? BASLANGIC : a);
            });
        }
        @JavascriptInterface public boolean uzakVar() { return !ayar.getString("ag", "").isEmpty(); }
        @JavascriptInterface public String anahtar() { return ayar.getString("anahtar", ""); }
        @JavascriptInterface public void anahtarKaydet(String a) {
            if (a == null || a.isEmpty()) ayar.edit().remove("anahtar").apply();
            else ayar.edit().putString("anahtar", a).apply();
        }
        @JavascriptInterface public void kesfet() { runOnUiThread(() -> AnaEkran.this.kesfet(true)); }
        @JavascriptInterface public void sifirla() {
            runOnUiThread(() -> {
                ayar.edit().remove("adres").remove("anahtar").remove("ag").remove("sir").remove("bulusma").apply();
                web.clearHistory();
                web.loadUrl(BASLANGIC);
            });
        }
        @JavascriptInterface public String surum() { return BuildConfig.VERSION_NAME; }
    }
}
