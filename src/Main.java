package probe.twa;

import android.app.Activity;
import android.os.*;
import android.util.Log;
import android.webkit.*;
import android.widget.LinearLayout;
import androidx.webkit.*;
import java.io.*;
import java.net.*;
import java.util.*;

/** What a WebView does with an HTTP proxy that asks for a password: site and proxy live in this process and log every request they see. */
public class Main extends Activity {
    static final String T = "twaprobe", OK = "Basic " + android.util.Base64.encodeToString("user:right".getBytes(), android.util.Base64.NO_WRAP);
    static final int SITE = 18081, PROXY = 18082;
    static final String PAGE = "http://localhost:" + SITE + "/";
    final Handler ui = new Handler(Looper.getMainLooper());
    String mode; int asked; long t0;

    void log(String s) { Log.i(T, String.format(Locale.US, "%5d ", SystemClock.elapsedRealtime() - t0) + s); }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state); t0 = SystemClock.elapsedRealtime(); mode = getIntent().getStringExtra("mode");
        serve(SITE, false); serve(PROXY, true);
        log("BEGIN " + mode + " webview=" + WebView.getCurrentWebViewPackage().versionName + " override=" + WebViewFeature.isFeatureSupported(WebViewFeature.PROXY_OVERRIDE));
        LinearLayout root = new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL); setContentView(root);
        WebView a = web("A"), b = web("B"); root.addView(a, 600, 400); root.addView(b, 600, 400);
        switch (mode) {
            case "right": case "wrong": case "cancel": case "dead":
                on(mode.equals("dead") ? 18099 : PROXY, () -> a.loadUrl(PAGE + "page-" + mode));
                at(6000, () -> js(a, "get('/sub-" + mode + "','page')"));
                at(9000, () -> a.loadUrl("https://example.com/?" + mode));
                at(16000, () -> { js(a, "document.title+' '+location.href"); }); at(17000, this::done); break;
            case "worker": // the page and its service worker start without a proxy, the first proxied request is the worker's
                a.loadUrl(PAGE + "page-worker"); at(2000, () -> js(a, "reg()"));
                at(6000, () -> on(PROXY, () -> js(a, "worker('/from-worker-1')")));
                at(11000, () -> js(a, "get('/from-page','page')")); at(14000, () -> js(a, "worker('/from-worker-2')")); at(18000, this::done); break;
            case "other": // B is open and busy while the proxy goes on for A and off again
                b.loadUrl(PAGE + "page-other"); at(2000, () -> js(b, "stream();setInterval(function(){get('/tick','B tick')},700)"));
                at(5000, () -> on(PROXY, () -> a.loadUrl(PAGE + "page-A")));
                at(11000, () -> ProxyController.getInstance().clearProxyOverride(Runnable::run, () -> { log("PROXY OFF"); js(a, "get('/after-off','A')"); }));
                at(16000, this::done); break;
        }
    }
    void at(long ms, Runnable r) { ui.postDelayed(r, ms); }
    void done() { log("DONE"); }
    void js(WebView w, String s) { w.evaluateJavascript(s, v -> { if (v != null && !v.equals("null")) log("  js " + v); }); }
    void on(int port, Runnable then) {
        ProxyConfig c = new ProxyConfig.Builder().addProxyRule("http://127.0.0.1:" + port).removeImplicitRules().build();
        ProxyController.getInstance().setProxyOverride(c, r -> ui.post(r), () -> { log("PROXY ON " + port); then.run(); });
    }
    WebView web(String name) {
        WebView w = new WebView(this); w.getSettings().setJavaScriptEnabled(true); w.getSettings().setCacheMode(WebSettings.LOAD_NO_CACHE);
        w.setWebChromeClient(new WebChromeClient() { @Override public boolean onConsoleMessage(ConsoleMessage m) { log("  " + name + " console: " + m.message()); return true; } });
        w.setWebViewClient(new WebViewClient() {
            @Override public void onReceivedHttpAuthRequest(WebView v, HttpAuthHandler h, String host, String realm) {
                log("ASKED webview " + name + " host=" + host + " realm=" + realm + " n=" + ++asked);
                if (mode.equals("cancel") || asked > 6) h.cancel(); else h.proceed("user", mode.equals("wrong") ? "bad" : "right");
            }
            @Override public void onPageFinished(WebView v, String url) { log(name + " finished " + url + " title=" + v.getTitle()); }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) { log(name + " error " + e.getErrorCode() + " " + e.getDescription() + " " + r.getUrl()); }
            @Override public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse e) { log(name + " http " + e.getStatusCode() + " " + r.getUrl()); }
        });
        return w;
    }

    static final String HTML = "<script>function get(u,n){fetch(u).then(function(r){return r.status+' '+r.headers.get('x-via')}).catch(function(e){return 'failed '+e.message}).then(function(t){console.log(n+' '+u+' -> '+t)})}"
        + "function reg(){navigator.serviceWorker.onmessage=function(e){console.log(e.data)};navigator.serviceWorker.register('/sw.js').then(function(){return navigator.serviceWorker.ready}).then(function(r){window.sw=r.active;console.log('worker ready')},function(e){console.log('worker failed '+e.message)})}"
        + "function worker(u){window.sw?sw.postMessage(u):console.log('no worker')}"
        + "function stream(){fetch('/stream').then(function(r){var d=r.body.getReader(),n=0;(function f(){d.read().then(function(x){if(x.done){console.log('stream ended after '+n);return}n++;if(n%5==0)console.log('stream alive '+n);f()},function(e){console.log('stream broken after '+n+' '+e.message)})})()})}</script>";
    static final String SW = "self.addEventListener('install',function(){self.skipWaiting()});self.addEventListener('activate',function(e){e.waitUntil(clients.claim())});"
        + "self.addEventListener('message',function(e){fetch(e.data).then(function(r){return r.status+' '+r.headers.get('x-via')}).catch(function(x){return 'failed '+x.message}).then(function(t){e.source.postMessage('worker '+e.data+' -> '+t)})});";

    void serve(int port, boolean proxy) {
        try { ServerSocket s = new ServerSocket(port, 50, InetAddress.getByName("127.0.0.1"));
            new Thread(() -> { while (true) try { Socket c = s.accept(); new Thread(() -> talk(c, proxy)).start(); } catch (IOException e) { return; } }).start();
        } catch (IOException e) { throw new RuntimeException(e); }
    }
    void talk(Socket c, boolean proxy) {
        String via = proxy ? "proxy" : "direct";
        try { InputStream in = c.getInputStream(); OutputStream out = c.getOutputStream();
            while (true) {
                StringBuilder h = new StringBuilder(); int x; while (h.indexOf("\r\n\r\n") < 0) { if ((x = in.read()) < 0) return; h.append((char) x); }
                String[] lines = h.toString().split("\r\n"); String line = lines[0], auth = null;
                for (String l : lines) if (l.toLowerCase(Locale.US).startsWith("proxy-authorization:")) auth = l.substring(20).trim();
                if (!line.contains("favicon")) log((proxy ? "PROXY saw " : "SITE saw ") + line + (proxy ? " password=" + (auth == null ? "none" : auth.equals(OK) ? "right" : "wrong") : ""));
                if (proxy && !OK.equals(auth)) { out.write("HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Basic realm=\"probe\"\r\nContent-Length: 0\r\n\r\n".getBytes()); continue; }
                String[] p = line.split(" ");
                if (p[0].equals("CONNECT")) { String[] a = p[1].split(":"); Socket up = new Socket(a[0], Integer.parseInt(a[1])); out.write("HTTP/1.1 200 OK\r\n\r\n".getBytes());
                    Thread t = new Thread(() -> pipe(up, c)); t.start(); pipe(c, up); return; }
                String path = p[1].startsWith("http") ? new URL(p[1]).getPath() : p[1];
                if (path.equals("/stream")) { out.write(("HTTP/1.1 200 OK\r\nX-Via: " + via + "\r\nTransfer-Encoding: chunked\r\n\r\n").getBytes());
                    for (int i = 0; i < 200; i++) { out.write("2\r\nx\n\r\n".getBytes()); out.flush(); Thread.sleep(300); } return; }
                byte[] body = (path.equals("/sw.js") ? SW : path.startsWith("/page") ? "<title>via " + via + "</title>" + HTML : "ok").getBytes();
                out.write(("HTTP/1.1 200 OK\r\nX-Via: " + via + "\r\nCache-Control: no-store\r\nContent-Type: " + (path.equals("/sw.js") ? "text/javascript" : "text/html") + "\r\nContent-Length: " + body.length + "\r\n\r\n").getBytes()); out.write(body); out.flush();
            }
        } catch (Exception e) { log((proxy ? "PROXY" : "SITE") + " connection closed: " + e.getMessage()); } finally { try { c.close(); } catch (IOException ignored) {} }
    }
    static void pipe(Socket a, Socket b) { try { byte[] z = new byte[16384]; for (int n; (n = a.getInputStream().read(z)) > 0;) b.getOutputStream().write(z, 0, n); } catch (IOException ignored) {} finally { try { a.close(); b.close(); } catch (IOException ignored) {} } }
}
