package ai.cal.supernova;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.google.mlkit.vision.barcode.common.Barcode;
import com.google.mlkit.vision.codescanner.GmsBarcodeScanner;
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions;
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning;

import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Supernova Code para Android.
 *
 * O app é uma casca nativa em volta da interface servida pela ponte no Colab:
 * conecta pelo QR code do notebook, guarda o servidor e o código de acesso,
 * e cuida do que o navegador comum faria mal (downloads com cookie, anexos,
 * teclado, botão voltar, túnel que mudou de endereço).
 */
public class MainActivity extends Activity {

    private static final int COLOR_BG = Color.parseColor("#0F0B1E");
    private static final int COLOR_SURFACE = Color.parseColor("#171230");
    private static final int COLOR_LINE = Color.parseColor("#3B3266");
    private static final int COLOR_TEXT = Color.parseColor("#EEEAFE");
    private static final int COLOR_MUTED = Color.parseColor("#9C94C2");
    private static final int COLOR_HALFA = Color.parseColor("#FF5E87");
    private static final int COLOR_ERR = Color.parseColor("#FF6B5E");
    private static final int REQ_FILES = 41;

    private FrameLayout root;
    private WebView web;
    private View connectView;
    private TextView connectError;
    private EditText linkInput;
    private ValueCallback<Uri[]> fileCallback;
    private String serverBase;
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences("supernova", MODE_PRIVATE);

        root = new FrameLayout(this);
        root.setBackgroundColor(COLOR_BG);
        setContentView(root);
        applyInsets();

        WebView.setWebContentsDebuggingEnabled(true);
        CookieManager.getInstance().setAcceptCookie(true);

        if (!handleIntent(getIntent())) {
            String base = prefs.getString("server", null);
            String token = prefs.getString("token", "");
            if (base != null) {
                openServer(base, token);
            } else {
                showConnect(null);
            }
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        handleIntent(intent);
    }

    /** Abre links https://xxxx.trycloudflare.com/#t=... vindos de fora do app. */
    private boolean handleIntent(Intent intent) {
        if (intent == null || intent.getData() == null) return false;
        return connectFromText(intent.getData().toString(), false);
    }

    // ------------------------------------------------------------------ insets

    private void applyInsets() {
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            int l, t, r, b;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets sys = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                android.graphics.Insets ime = insets.getInsets(WindowInsets.Type.ime());
                l = sys.left; t = sys.top; r = sys.right; b = Math.max(sys.bottom, ime.bottom);
            } else {
                l = insets.getSystemWindowInsetLeft(); t = insets.getSystemWindowInsetTop();
                r = insets.getSystemWindowInsetRight(); b = insets.getSystemWindowInsetBottom();
            }
            v.setPadding(l, t, r, b);
            return insets;
        });
    }

    // ------------------------------------------------------------------ conexão

    private static final Pattern URL_RE = Pattern.compile("(https?://[^\\s/#?]+)");
    private static final Pattern TOKEN_RE = Pattern.compile("[#&?]t=([^&\\s]+)");

    /** Aceita o link do QR, só o endereço, ou "endereço código". */
    private boolean connectFromText(String raw, boolean showErrors) {
        if (raw == null) return false;
        raw = raw.trim();
        Matcher mu = URL_RE.matcher(raw);
        if (!mu.find()) {
            if (showErrors) showConnect("Isso não parece um link. Use o endereço https://… que o notebook mostrou.");
            return false;
        }
        String base = mu.group(1);
        String token = "";
        Matcher mt = TOKEN_RE.matcher(raw);
        if (mt.find()) {
            try {
                token = URLDecoder.decode(mt.group(1), StandardCharsets.UTF_8.name());
            } catch (Exception e) {
                token = mt.group(1);
            }
        } else {
            String rest = raw.substring(mu.end()).replaceAll("^[/\\s]+", "").trim();
            if (!rest.isEmpty() && !rest.contains("/")) token = rest;
            else if (base.equals(prefs.getString("server", ""))) token = prefs.getString("token", "");
        }
        prefs.edit().putString("server", base).putString("token", token).apply();
        openServer(base, token);
        return true;
    }

    private void openServer(String base, String token) {
        serverBase = base;
        if (connectView != null) {
            root.removeView(connectView);
            connectView = null;
        }
        if (web == null) createWebView();
        String url = base + "/" + (token.isEmpty() ? "" : "#t=" + Uri.encode(token));
        web.loadUrl(url);
    }

    private void showConnect(String error) {
        if (connectView == null) {
            connectView = buildConnectView();
            root.addView(connectView, new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        }
        connectView.bringToFront();
        connectError.setText(error == null ? "" : error);
        connectError.setVisibility(error == null ? View.GONE : View.VISIBLE);
        String saved = prefs.getString("server", null);
        if (saved != null && linkInput.getText().length() == 0) linkInput.setHint(saved);
    }

    private int dp(float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private GradientDrawable rounded(int fill, int stroke, float radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(fill);
        g.setCornerRadius(dp(radiusDp));
        if (stroke != 0) g.setStroke(dp(1), stroke);
        return g;
    }

    private Button button(String text, boolean primary) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(16);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setTextColor(primary ? Color.parseColor("#1A0710") : COLOR_TEXT);
        b.setBackground(primary ? rounded(COLOR_HALFA, 0, 14) : rounded(COLOR_SURFACE, COLOR_LINE, 14));
        b.setStateListAnimator(null);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
        lp.topMargin = dp(10);
        b.setLayoutParams(lp);
        return b;
    }

    private View buildConnectView() {
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackgroundColor(COLOR_BG);

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.BOTTOM);
        col.setPadding(dp(26), dp(32), dp(26), dp(28));
        scroll.addView(col, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        TextView star = new TextView(this);
        star.setText("✦");
        star.setTextColor(COLOR_HALFA);
        star.setTextSize(40);
        col.addView(star);

        TextView title = new TextView(this);
        title.setText("Supernova\nCode");
        title.setTextColor(COLOR_TEXT);
        title.setTextSize(46);
        title.setTypeface(Typeface.create("sans-serif-black", Typeface.NORMAL));
        title.setLineSpacing(0, 0.9f);
        title.setLetterSpacing(-0.03f);
        col.addView(title);

        TextView lead = new TextView(this);
        lead.setText("Rode o notebook no Colab e escaneie o QR code que aparece na última célula.");
        lead.setTextColor(COLOR_MUTED);
        lead.setTextSize(16);
        lead.setPadding(0, dp(10), 0, dp(18));
        col.addView(lead);

        Button scan = button("Escanear QR code", true);
        scan.setOnClickListener(v -> scanQr());
        col.addView(scan);

        linkInput = new EditText(this);
        linkInput.setHint("ou cole o link do Colab");
        linkInput.setHintTextColor(Color.parseColor("#6C6494"));
        linkInput.setTextColor(COLOR_TEXT);
        linkInput.setTextSize(15);
        linkInput.setSingleLine(true);
        linkInput.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        linkInput.setBackground(rounded(COLOR_SURFACE, COLOR_LINE, 14));
        linkInput.setPadding(dp(16), 0, dp(16), 0);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(52));
        lp.topMargin = dp(18);
        col.addView(linkInput, lp);

        Button go = button("Conectar", false);
        go.setOnClickListener(v -> {
            String t = linkInput.getText().toString();
            if (t.trim().isEmpty() && prefs.getString("server", null) != null) {
                openServer(prefs.getString("server", ""), prefs.getString("token", ""));
            } else {
                connectFromText(t, true);
            }
        });
        col.addView(go);

        connectError = new TextView(this);
        connectError.setTextColor(COLOR_ERR);
        connectError.setTextSize(14);
        connectError.setPadding(0, dp(14), 0, 0);
        col.addView(connectError);
        return scroll;
    }

    private void scanQr() {
        GmsBarcodeScannerOptions opts = new GmsBarcodeScannerOptions.Builder()
                .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
                .build();
        GmsBarcodeScanner scanner = GmsBarcodeScanning.getClient(this, opts);
        scanner.startScan()
                .addOnSuccessListener(code -> connectFromText(code.getRawValue(), true))
                .addOnFailureListener(e -> showConnect("O leitor de QR não abriu (" + e.getMessage() + "). Cole o link abaixo."));
    }

    // ------------------------------------------------------------------ WebView

    private void createWebView() {
        web = new WebView(this);
        web.setBackgroundColor(COLOR_BG);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportMultipleWindows(false); // links com target=_blank abrem aqui mesmo
        s.setAllowFileAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " SupernovaCode/Android");
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (serverBase != null && u.toString().startsWith(serverBase)) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) {
                    showConnect("Não consegui abrir o servidor. O Colab pode ter desconectado ou o túnel mudou de endereço: rode a célula de iniciar e escaneie o QR de novo.");
                }
            }

            @Override
            public void onReceivedHttpError(WebView view, WebResourceRequest req, WebResourceResponse resp) {
                int code = resp.getStatusCode();
                if (req.isForMainFrame() && (code == 502 || code == 503 || code == 530 || code == 1033)) {
                    showConnect("O túnel do Colab não está mais no ar (HTTP " + code + "). Rode a célula de iniciar e escaneie o novo QR code.");
                }
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                try {
                    Intent i = params.createIntent();
                    i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                    startActivityForResult(i, REQ_FILES);
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });

        web.setDownloadListener((url, userAgent, disposition, mime, length) -> download(url, userAgent, disposition, mime));
        root.addView(web, 0, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void download(String url, String userAgent, String disposition, String mime) {
        try {
            String name = fileNameFrom(disposition);
            if (name == null) name = URLUtil.guessFileName(url, disposition, mime);
            DownloadManager.Request r = new DownloadManager.Request(Uri.parse(url));
            String cookies = CookieManager.getInstance().getCookie(url);
            if (cookies != null) r.addRequestHeader("Cookie", cookies);
            r.addRequestHeader("User-Agent", userAgent);
            r.setTitle(name);
            r.setMimeType(mime);
            r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "SupernovaCode/" + name);
            ((DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE)).enqueue(r);
            Toast.makeText(this, "Baixando " + name + " para Downloads/SupernovaCode", Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            Toast.makeText(this, "Não consegui baixar: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    private static String fileNameFrom(String disposition) {
        if (disposition == null) return null;
        Matcher m = Pattern.compile("filename\\*=UTF-8''([^;]+)", Pattern.CASE_INSENSITIVE).matcher(disposition);
        if (m.find()) {
            try {
                return URLDecoder.decode(m.group(1), StandardCharsets.UTF_8.name()).replaceAll("[/\\\\]", "_");
            } catch (Exception ignored) {
            }
        }
        m = Pattern.compile("filename=\"?([^\";]+)\"?", Pattern.CASE_INSENSITIVE).matcher(disposition);
        return m.find() ? m.group(1).replaceAll("[/\\\\]", "_") : null;
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == REQ_FILES && fileCallback != null) {
            fileCallback.onReceiveValue(parseFiles(resultCode, data));
            fileCallback = null;
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }

    private Uri[] parseFiles(int resultCode, Intent data) {
        if (resultCode != RESULT_OK || data == null) return null;
        if (data.getClipData() != null) {
            int n = data.getClipData().getItemCount();
            Uri[] out = new Uri[n];
            for (int i = 0; i < n; i++) out[i] = data.getClipData().getItemAt(i).getUri();
            return out;
        }
        return WebChromeClient.FileChooserParams.parseResult(resultCode, data);
    }

    // ------------------------------------------------------------------ voltar

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (connectView != null && web != null && serverBase != null) {
            root.removeView(connectView);
            connectView = null;
            return;
        }
        if (web != null && web.canGoBack()) {
            web.goBack();
            return;
        }
        new AlertDialog.Builder(this, android.R.style.Theme_Material_Dialog_Alert)
                .setTitle("Supernova Code")
                .setItems(new String[]{"Trocar servidor (novo QR code)", "Recarregar", "Sair"}, (d, which) -> {
                    if (which == 0) showConnect(null);
                    else if (which == 1 && web != null) web.reload();
                    else if (which == 2) finish();
                })
                .show();
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }
}
