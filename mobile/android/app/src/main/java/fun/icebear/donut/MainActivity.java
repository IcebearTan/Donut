package fun.icebear.donut;

import android.Manifest;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.webkit.CookieManager;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.Toast;
import androidx.activity.OnBackPressedCallback;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.core.content.ContextCompat;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import androidx.core.view.WindowInsetsControllerCompat;
import com.getcapacitor.BridgeActivity;
import org.json.JSONObject;

/**
 * Shared Capacitor BridgeActivity for Donut & Will flavors.
 * Provides:
 * - Hierarchical Android Back handling delegated to `window.__portalHandleBack()` with double-back
 *   to background (keeping WebView & SSE warm).
 * - Android 15 Edge-to-Edge safe-area & IME insets padding + live Light/Dark status/nav bar sync.
 * - Persistent CookieManager (`portal_session` + I-land `iland_session`), autoplay audio, and
 *   `window.PortalAndroid` JS bridge for Blob/direct downloads and Pomodoro wake-lock.
 */
public class MainActivity extends BridgeActivity {

    private static final long DOUBLE_BACK_EXIT_WINDOW_MS = 2000L;
    private long lastRootBackPressAt = 0L;
    private ActivityResultLauncher<String> audioPermissionLauncher;

    @Override
    public void onCreate(Bundle savedInstanceState) {
        audioPermissionLauncher = registerForActivityResult(
            new ActivityResultContracts.RequestPermission(),
            granted -> emitPermissionResult("audio", Boolean.TRUE.equals(granted))
        );
        super.onCreate(savedInstanceState);
        applySystemBarsInsets();
        applyInitialSystemBarsTheme();
        configureWebView();
        registerHierarchicalBackHandler();
    }

    private void applySystemBarsInsets() {
        View content = findViewById(android.R.id.content);
        if (content == null) return;
        ViewCompat.setOnApplyWindowInsetsListener(content, (view, windowInsets) -> {
            Insets sys = windowInsets.getInsets(WindowInsetsCompat.Type.systemBars());
            Insets ime = windowInsets.getInsets(WindowInsetsCompat.Type.ime());
            int bottom = Math.max(sys.bottom, ime.bottom);
            view.setPadding(sys.left, sys.top, sys.right, bottom);
            return WindowInsetsCompat.CONSUMED;
        });
        ViewCompat.requestApplyInsets(content);
    }

    private void applyInitialSystemBarsTheme() {
        int nightFlags = getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK;
        boolean isDark = nightFlags == Configuration.UI_MODE_NIGHT_YES;
        applySystemBarsTheme(isDark, isDark ? "#212121" : "#FFFFFF");
    }

    @SuppressWarnings("deprecation")
    public void applySystemBarsTheme(boolean isDark, String bgColorHex) {
        Window window = getWindow();
        if (window == null) return;

        int color;
        try {
            color = Color.parseColor(bgColorHex);
        } catch (Exception ignored) {
            color = isDark ? Color.parseColor("#212121") : Color.WHITE;
        }

        window.getDecorView().setBackgroundColor(color);
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.VANILLA_ICE_CREAM) {
            window.setStatusBarColor(color);
            window.setNavigationBarColor(color);
        }

        WindowInsetsControllerCompat controller =
            WindowCompat.getInsetsController(window, window.getDecorView());
        if (controller != null) {
            controller.setAppearanceLightStatusBars(!isDark);
            controller.setAppearanceLightNavigationBars(!isDark);
        }
    }

    private void configureWebView() {
        if (this.bridge == null) return;
        WebView webView = this.bridge.getWebView();
        if (webView == null) return;

        CookieManager cookieManager = CookieManager.getInstance();
        cookieManager.setAcceptCookie(true);
        cookieManager.setAcceptThirdPartyCookies(webView, true);

        WebSettings settings = webView.getSettings();
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setDomStorageEnabled(true);
        settings.setSupportZoom(false);

        webView.addJavascriptInterface(new PortalNativeBridge(this), "PortalAndroid");
        PortalNativeBridge.attachDownloadListener(this, webView);
    }

    private void registerHierarchicalBackHandler() {
        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                WebView webView = bridge != null ? bridge.getWebView() : null;
                if (webView == null) {
                    handleRootBackPress();
                    return;
                }
                webView.evaluateJavascript(
                    "(function(){try{return !!(window.__portalHandleBack&&window.__portalHandleBack());}catch(e){return false;}})()",
                    value -> {
                        if ("true".equals(value)) {
                            lastRootBackPressAt = 0L;
                            return;
                        }
                        handleRootBackPress();
                    }
                );
            }
        });
    }

    private void handleRootBackPress() {
        long now = System.currentTimeMillis();
        if (now - lastRootBackPressAt <= DOUBLE_BACK_EXIT_WINDOW_MS) {
            lastRootBackPressAt = 0L;
            moveTaskToBack(true);
            return;
        }
        lastRootBackPressAt = now;
        Toast.makeText(this, "再按一次返回桌面", Toast.LENGTH_SHORT).show();
    }

    public boolean hasAudioRecordPermission() {
        return ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            == PackageManager.PERMISSION_GRANTED;
    }

    public void requestAudioRecordPermission() {
        runOnUiThread(() -> {
            if (hasAudioRecordPermission()) {
                emitPermissionResult("audio", true);
                return;
            }
            if (audioPermissionLauncher != null) {
                audioPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO);
            } else {
                emitPermissionResult("audio", false);
            }
        });
    }

    public void emitPermissionResult(final String permission, final boolean granted) {
        runOnUiThread(() -> {
            WebView webView = bridge != null ? bridge.getWebView() : null;
            if (webView == null) return;
            try {
                JSONObject payload = new JSONObject();
                payload.put("permission", permission);
                payload.put("granted", granted);
                webView.evaluateJavascript(
                    "window.__portalPermissionResult&&window.__portalPermissionResult(" + payload + ");",
                    null
                );
            } catch (Exception ignored) {
                // ignore serialization errors
            }
        });
    }

    public void emitUpdateProgress(final String state, final int percent, final String message) {
        runOnUiThread(() -> {
            WebView webView = bridge != null ? bridge.getWebView() : null;
            if (webView == null) return;
            try {
                JSONObject payload = new JSONObject();
                payload.put("state", state);
                payload.put("percent", percent);
                if (message != null) payload.put("message", message);
                webView.evaluateJavascript(
                    "window.__portalUpdateProgress&&window.__portalUpdateProgress(" + payload + ");",
                    null
                );
            } catch (Exception ignored) {
                // ignore serialization errors
            }
        });
    }

    @Override
    public void onResume() {
        super.onResume();
        PortalApkUpdater.resumePendingInstallIfAllowed(this);
    }

    @Override
    public void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    public void onStop() {
        super.onStop();
        CookieManager.getInstance().flush();
    }
}
