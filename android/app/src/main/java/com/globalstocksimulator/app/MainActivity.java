package com.globalstocksimulator.app;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.view.View;
import android.view.Gravity;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.content.SharedPreferences;

public class MainActivity extends Activity {
    private WebView webView;
    private EditText serverInput;
    private SharedPreferences prefs;
    private static final String PREFS = "gss_settings";

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.rgb(7,17,31));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.VERTICAL);
        bar.setPadding(20, 18, 20, 14);
        TextView title = new TextView(this);
        title.setText("GLOBAL STOCK SIMULATOR");
        title.setTextColor(Color.rgb(84,213,207));
        title.setTextSize(14);
        title.setLetterSpacing(0.12f);
        bar.addView(title);
        serverInput = new EditText(this);
        serverInput.setSingleLine(true);
        serverInput.setTextColor(Color.WHITE);
        serverInput.setHintTextColor(Color.GRAY);
        serverInput.setHint("服务端地址，例如 http://192.168.1.10:8080");
        serverInput.setText(prefs.getString("server_url", "http://10.0.2.2:8080"));
        bar.addView(serverInput);
        Button connect = new Button(this);
        connect.setText("连接平台");
        connect.setOnClickListener(v -> connect());
        bar.addView(connect);
        root.addView(bar);

        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(7,17,31));
        webView.getSettings().setJavaScriptEnabled(true);
        webView.getSettings().setDomStorageEnabled(true);
        webView.getSettings().setAllowFileAccess(false);
        webView.getSettings().setAllowContentAccess(false);
        webView.getSettings().setMixedContentMode(android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return false;
            }
        });
        root.addView(webView, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        connect();
    }

    private void connect() {
        String url = serverInput.getText().toString().trim();
        while (url.endsWith("/")) url = url.substring(0, url.length()-1);
        if (!(url.startsWith("https://") || url.startsWith("http://"))) {
            serverInput.setError("请输入 http:// 或 https:// 地址"); return;
        }
        prefs.edit().putString("server_url", url).apply();
        webView.loadUrl(url + "/");
    }

    @Override public void onBackPressed() {
        if (webView != null && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }
}
