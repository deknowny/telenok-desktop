package probe.twa;

import android.app.Activity;
import android.net.Uri;
import android.os.*;
import android.util.Log;
import android.webkit.*;
import java.io.*;
import java.util.*;
import org.json.*;

/** cases.json one by one in a fresh WebView; `--ez copy false` is the control: telegram.org fails as when it is cut. */
public class Main extends Activity {
    static final String T = "twaprobe";
    final Handler ui = new Handler(Looper.getMainLooper());
    JSONArray cases; byte[] script; boolean copy, real; int index = -1; WebView web; long start; volatile int served, blocked;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        copy = getIntent().getBooleanExtra("copy", true); real = getIntent().getBooleanExtra("real", false); // real: telegram.org itself answers
        try { script = read("twa.js"); cases = new JSONArray(new String(read("cases.json"), "UTF-8")); } catch (Exception e) { throw new RuntimeException(e); }
        Log.i(T, "BEGIN copy=" + copy + " real=" + real + " webview=" + WebView.getCurrentWebViewPackage().versionName);
        next();
    }
    byte[] read(String name) throws IOException {
        try (InputStream in = getAssets().open(name)) { ByteArrayOutputStream out = new ByteArrayOutputStream(); byte[] b = new byte[65536]; for (int n; (n = in.read(b)) > 0;) out.write(b, 0, n); return out.toByteArray(); }
    }
    /** What the app would do: only the script's exact address, any query, with or without www. */
    static boolean isScript(Uri u) {
        String host = u.getHost();
        return "https".equals(u.getScheme()) && ("telegram.org".equals(host) || "www.telegram.org".equals(host)) && "/js/telegram-web-app.js".equals(u.getPath());
    }
    void next() {
        if (web != null) web.destroy();
        if (++index >= cases.length()) { Log.i(T, "DONE"); return; }
        served = blocked = 0; web = new WebView(this); setContentView(web); web.getSettings().setJavaScriptEnabled(true); web.getSettings().setDomStorageEnabled(true);
        web.setWebChromeClient(new WebChromeClient() { @Override public boolean onConsoleMessage(ConsoleMessage m) { Log.i(T, "  console: " + m.message()); return true; } });
        web.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                if (real) return null;
                Uri u = r.getUrl(); String host = String.valueOf(u.getHost());
                Map<String, String> h = new HashMap<>(); h.put("Access-Control-Allow-Origin", "*");
                if (copy && isScript(u)) { served++; return new WebResourceResponse("application/javascript", "utf-8", 200, "OK", h, new ByteArrayInputStream(script)); }
                if (host.equals("telegram.org") || host.endsWith(".telegram.org")) { blocked++; return new WebResourceResponse("text/plain", "utf-8", 503, "Cut", h, new ByteArrayInputStream(new byte[0])); }
                return null;
            }
        });
        start = SystemClock.elapsedRealtime();
        try { JSONObject c = cases.getJSONObject(index);
            String hash = !c.getString("name").startsWith("launch") ? "" : "#tgWebAppData=" + Uri.encode("user=" + Uri.encode("{\"id\":7}")) + "&tgWebAppVersion=9.1&tgWebAppPlatform=ios&tgWebAppThemeParams=" + Uri.encode("{\"bg_color\":\"#101010\"}");
            String proxy = "<script nonce=a>window.posted=[];window.TelegramWebviewProxy={postEvent:function(n,d){posted.push(n)}};</script>";
            web.loadDataWithBaseURL("https://probe.example/" + index + hash, proxy + c.getString("html"), "text/html", "utf-8", null); } catch (JSONException e) { throw new RuntimeException(e); }
        ui.postDelayed(this::poll, 200);
    }
    void poll() {
        web.evaluateJavascript("JSON.stringify([String(window.R),window.END===1])", v -> {
            try {
                JSONArray a = new JSONArray((String) new JSONTokener(v).nextValue()); long ms = SystemClock.elapsedRealtime() - start;
                if (!a.getBoolean(1) && ms < 8000) { ui.postDelayed(this::poll, 100); return; }
                JSONObject c = cases.getJSONObject(index); String want = c.getString("expect"), got = a.getString(0);
                Log.i(T, (want.equals(got) ? "PASS " : "FAIL ") + c.getString("name") + " | want " + want + " | got " + got + " | served " + served + " cut " + blocked + " end " + a.getBoolean(1) + " " + ms + "ms");
            } catch (Exception e) { Log.i(T, "ERROR " + index + " " + v + " " + e); }
            next();
        });
    }
}
