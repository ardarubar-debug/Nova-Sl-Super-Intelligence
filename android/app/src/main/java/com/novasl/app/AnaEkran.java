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
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.activity.OnBackPressedCallback;
import androidx.activity.result.ActivityResultLauncher;
import androidx.appcompat.app.AppCompatActivity;

import com.journeyapps.barcodescanner.ScanContract;
import com.journeyapps.barcodescanner.ScanOptions;

/** Nova Sl: bilgisayardaki Nova Sl motoruna bağlanan Android kabuğu. */
public class AnaEkran extends AppCompatActivity {
    private static final String BASLANGIC = "file:///android_asset/baslangic.html";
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
                if (istek.isForMainFrame() && !istek.getUrl().toString().startsWith("file:"))
                    v.loadUrl(BASLANGIC + "?hata=1");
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

    /** QR içeriği ya da elle girilen adres: http://IP:8766/m/#e=KOD veya IP:8766 */
    private void adresiKullan(String metin) {
        String s = metin;
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://" + s;
        Uri u = Uri.parse(s);
        if (u.getHost() == null || u.getHost().isEmpty()) {
            web.loadUrl(BASLANGIC + "?hata=2");
            return;
        }
        int port = u.getPort() > 0 ? u.getPort() : 8766;
        String taban = u.getScheme() + "://" + u.getHost() + ":" + port + "/m/";
        ayar.edit().putString("adres", taban).apply();
        String parca = u.getFragment();
        web.loadUrl(parca != null && parca.startsWith("e=") ? taban + "#" + parca : taban);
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
        @JavascriptInterface public void sifirla() {
            runOnUiThread(() -> {
                ayar.edit().remove("adres").apply();
                web.clearHistory();
                web.loadUrl(BASLANGIC);
            });
        }
        @JavascriptInterface public String surum() { return BuildConfig.VERSION_NAME; }
    }
}
