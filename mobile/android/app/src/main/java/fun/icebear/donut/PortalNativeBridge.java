package fun.icebear.donut;

import android.app.DownloadManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.Base64;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.URLUtil;
import android.webkit.WebView;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;

/**
 * Native JS bridge exposed as `window.PortalAndroid` for both Donut and Will flavors.
 * Handles theme-synced system bars, screen wake-lock, Base64 Blob exports, and authenticated
 * direct file downloads via Android DownloadManager.
 */
public class PortalNativeBridge {

    private static final int MAX_BASE64_LENGTH = 50 * 1024 * 1024;
    private final MainActivity activity;

    public PortalNativeBridge(MainActivity activity) {
        this.activity = activity;
    }

    @JavascriptInterface
    public boolean isAndroidShell() {
        return true;
    }

    @JavascriptInterface
    public boolean hasAudioPermission() {
        return activity.hasAudioRecordPermission();
    }

    @JavascriptInterface
    public void requestAudioPermission() {
        activity.requestAudioRecordPermission();
    }

    @JavascriptInterface
    public void openAppSettings() {
        activity.runOnUiThread(() -> {
            Intent intent = new Intent(
                Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + activity.getPackageName())
            );
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            activity.startActivity(intent);
        });
    }

    @JavascriptInterface
    public String getAppVersionInfo() {
        return PortalApkUpdater.getAppVersionInfoJson(activity);
    }

    @JavascriptInterface
    public boolean canRequestPackageInstalls() {
        return PortalApkUpdater.canInstallPackages(activity);
    }

    @JavascriptInterface
    public void openInstallPermissionSettings() {
        PortalApkUpdater.openInstallPermissionSettings(activity);
    }

    @JavascriptInterface
    public boolean downloadAndInstallUpdate(String apkUrl, String expectedSha256, String versionName) {
        return PortalApkUpdater.downloadAndInstall(activity, apkUrl, expectedSha256, versionName, 0L);
    }

    @JavascriptInterface
    public boolean downloadAndInstallUpdateWithSize(
        String apkUrl,
        String expectedSha256,
        String versionName,
        long expectedSizeBytes
    ) {
        return PortalApkUpdater.downloadAndInstall(
            activity,
            apkUrl,
            expectedSha256,
            versionName,
            expectedSizeBytes
        );
    }

    @JavascriptInterface
    public boolean installDownloadedUpdate() {
        return PortalApkUpdater.installDownloaded(activity);
    }

    @JavascriptInterface
    public void setStatusBarStyle(final boolean isDark, final String bgColorHex) {
        activity.runOnUiThread(() -> activity.applySystemBarsTheme(isDark, bgColorHex));
    }

    @JavascriptInterface
    public void setKeepScreenOn(final boolean enabled) {
        activity.runOnUiThread(() -> {
            if (enabled) {
                activity.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            } else {
                activity.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            }
        });
    }

    @JavascriptInterface
    public boolean saveBase64File(String base64, String filename, String mimeType) {
        if (TextUtils.isEmpty(base64) || base64.length() > MAX_BASE64_LENGTH) {
            return false;
        }
        String safeName = sanitizeFilename(filename);
        String safeMime = TextUtils.isEmpty(mimeType) ? "application/octet-stream" : mimeType;

        try {
            byte[] bytes = Base64.decode(base64, Base64.DEFAULT);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                ContentResolver resolver = activity.getContentResolver();
                ContentValues values = new ContentValues();
                values.put(MediaStore.Downloads.DISPLAY_NAME, safeName);
                values.put(MediaStore.Downloads.MIME_TYPE, safeMime);
                values.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
                values.put(MediaStore.Downloads.IS_PENDING, 1);

                Uri uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                if (uri == null) return false;

                try (OutputStream out = resolver.openOutputStream(uri)) {
                    if (out == null) return false;
                    out.write(bytes);
                    out.flush();
                }

                values.clear();
                values.put(MediaStore.Downloads.IS_PENDING, 0);
                resolver.update(uri, values, null, null);
            } else {
                File dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
                if (dir == null || (!dir.exists() && !dir.mkdirs()) || !dir.canWrite()) {
                    dir = activity.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
                }
                if (dir == null) return false;
                if (!dir.exists()) dir.mkdirs();

                File target = uniqueFile(dir, safeName);
                try (FileOutputStream fos = new FileOutputStream(target)) {
                    fos.write(bytes);
                    fos.flush();
                }
            }

            activity.runOnUiThread(() ->
                Toast.makeText(activity, "已保存到下载目录: " + safeName, Toast.LENGTH_SHORT).show()
            );
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    /**
     * Attaches a WebView DownloadListener so direct HTTP(S) file downloads (e.g., Vault files)
     * carry the active session cookie into Android's system DownloadManager.
     */
    public static void attachDownloadListener(MainActivity activity, WebView webView) {
        webView.setDownloadListener((url, userAgent, contentDisposition, mimeType, contentLength) -> {
            if (TextUtils.isEmpty(url) || url.startsWith("blob:") || url.startsWith("data:")) {
                return;
            }
            try {
                String filename = sanitizeFilename(URLUtil.guessFileName(url, contentDisposition, mimeType));
                boolean isApk =
                    "application/vnd.android.package-archive".equalsIgnoreCase(mimeType)
                        || filename.toLowerCase(java.util.Locale.ROOT).endsWith(".apk");
                if (isApk) {
                    PortalApkUpdater.downloadAndInstall(activity, url, "", "direct", contentLength);
                    return;
                }
                DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url));
                if (!TextUtils.isEmpty(mimeType)) {
                    req.setMimeType(mimeType);
                }
                String cookies = CookieManager.getInstance().getCookie(url);
                if (!TextUtils.isEmpty(cookies)) {
                    req.addRequestHeader("Cookie", cookies);
                }
                if (!TextUtils.isEmpty(userAgent)) {
                    req.addRequestHeader("User-Agent", userAgent);
                }
                req.setTitle(filename);
                req.setDescription("正在下载文件");
                req.setNotificationVisibility(
                    DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED
                );
                req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, filename);

                DownloadManager dm = (DownloadManager) activity.getSystemService(Context.DOWNLOAD_SERVICE);
                if (dm != null) {
                    dm.enqueue(req);
                    Toast.makeText(activity, "开始下载: " + filename, Toast.LENGTH_SHORT).show();
                }
            } catch (Exception ignored) {
                Toast.makeText(activity, "下载启动失败，请重试", Toast.LENGTH_SHORT).show();
            }
        });
    }

    private static String sanitizeFilename(String raw) {
        String base = TextUtils.isEmpty(raw) ? "portal-export" : raw.trim();
        base = base.replaceAll("[\\\\/:*?\"<>|\\r\\n\\t]+", "_");
        while (base.startsWith(".")) {
            base = base.substring(1);
        }
        if (base.isEmpty()) {
            return "portal-export";
        }
        return base.length() > 120 ? base.substring(0, 120) : base;
    }

    private static File uniqueFile(File dir, String filename) {
        File candidate = new File(dir, filename);
        if (!candidate.exists()) return candidate;
        int dot = filename.lastIndexOf('.');
        String stem = dot > 0 ? filename.substring(0, dot) : filename;
        String ext = dot > 0 ? filename.substring(dot) : "";
        for (int i = 1; i < 100; i++) {
            File next = new File(dir, stem + "(" + i + ")" + ext);
            if (!next.exists()) return next;
        }
        return new File(dir, stem + "_" + System.currentTimeMillis() + ext);
    }
}
