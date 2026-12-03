package fun.icebear.donut;

import android.content.ClipData;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.text.TextUtils;
import android.webkit.CookieManager;
import androidx.core.content.FileProvider;
import androidx.core.content.pm.PackageInfoCompat;
import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

/**
 * Handles in-app APK updates for both Donut and Will flavors:
 * reads live PackageManager version info, downloads signed APK with active cookies,
 * reports smooth download progress, verifies SHA-256, persists pending install across
 * permission trips, and launches the Android system package installer directly.
 */
public final class PortalApkUpdater {

    private static final String PREFS_NAME = "portal_apk_updater";
    private static final String KEY_PENDING_APK_PATH = "pending_apk_path";
    private static final String APK_MIME = "application/vnd.android.package-archive";

    private static final AtomicBoolean BUSY = new AtomicBoolean(false);
    private static volatile File lastVerifiedApk = null;

    private PortalApkUpdater() {}

    public static String getAppVersionInfoJson(MainActivity activity) {
        try {
            PackageInfo pinfo = activity
                .getPackageManager()
                .getPackageInfo(activity.getPackageName(), 0);
            JSONObject obj = new JSONObject();
            obj.put("versionName", pinfo.versionName != null ? pinfo.versionName : "0.0.0");
            obj.put("versionCode", PackageInfoCompat.getLongVersionCode(pinfo));
            obj.put("applicationId", activity.getPackageName());
            return obj.toString();
        } catch (Exception ignored) {
            return "";
        }
    }

    public static boolean canInstallPackages(MainActivity activity) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            return activity.getPackageManager().canRequestPackageInstalls();
        }
        return true;
    }

    public static void openInstallPermissionSettings(MainActivity activity) {
        activity.runOnUiThread(() -> {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                Intent intent = new Intent(
                    Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + activity.getPackageName())
                );
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                activity.startActivity(intent);
            }
        });
    }

    public static void resumePendingInstallIfAllowed(MainActivity activity) {
        File file = loadPendingApk(activity);
        if (file == null || !file.isFile()) return;
        if (!canInstallPackages(activity)) return;
        clearPendingApk(activity);
        lastVerifiedApk = file;
        activity.emitUpdateProgress("installing", 100, "正在拉起系统安装器…");
        launchInstaller(activity, file);
    }

    public static boolean installDownloaded(MainActivity activity) {
        File file = lastVerifiedApk;
        if (file == null || !file.isFile()) {
            file = loadPendingApk(activity);
        }
        if (file == null || !file.isFile()) {
            file = findLatestCachedApk(activity);
        }
        if (file == null || !file.isFile()) {
            return false;
        }
        if (!canInstallPackages(activity)) {
            savePendingApk(activity, file);
            activity.emitUpdateProgress(
                "permission_required",
                100,
                "请先开启允许安装此来源应用的权限"
            );
            return true;
        }
        clearPendingApk(activity);
        lastVerifiedApk = file;
        activity.emitUpdateProgress("installing", 100, "正在拉起系统安装器…");
        launchInstaller(activity, file);
        return true;
    }

    public static boolean downloadAndInstall(
        MainActivity activity,
        String apkUrl,
        String expectedSha256,
        String versionName
    ) {
        return downloadAndInstall(activity, apkUrl, expectedSha256, versionName, 0L);
    }

    public static boolean downloadAndInstall(
        MainActivity activity,
        String apkUrl,
        String expectedSha256,
        String versionName,
        long expectedSizeBytes
    ) {
        if (TextUtils.isEmpty(apkUrl)) return false;
        if (!apkUrl.startsWith("http://") && !apkUrl.startsWith("https://")) return false;
        if (!BUSY.compareAndSet(false, true)) return true;

        new Thread(() -> {
            HttpURLConnection conn = null;
            File tmpFile = null;
            try {
                activity.emitUpdateProgress("downloading", 0, "正在连接服务器…");

                File updateDir = new File(activity.getCacheDir(), "updates");
                if (!updateDir.exists()) updateDir.mkdirs();
                cleanOldApks(updateDir);
                clearPendingApk(activity);
                lastVerifiedApk = null;

                String safeVer = TextUtils.isEmpty(versionName)
                    ? "latest"
                    : versionName.replaceAll("[^A-Za-z0-9._-]+", "_");
                File finalApk = new File(updateDir, "portal-update-" + safeVer + ".apk");
                tmpFile = new File(updateDir, "portal-update-" + safeVer + ".apk.tmp");

                URL url = new URL(apkUrl);
                conn = (HttpURLConnection) url.openConnection();
                conn.setConnectTimeout(15000);
                conn.setReadTimeout(60000);
                conn.setInstanceFollowRedirects(true);
                // Disable gzip so Content-Length is preserved for accurate progress reporting
                conn.setRequestProperty("Accept-Encoding", "identity");
                String cookies = CookieManager.getInstance().getCookie(apkUrl);
                if (!TextUtils.isEmpty(cookies)) {
                    conn.setRequestProperty("Cookie", cookies);
                }

                int code = conn.getResponseCode();
                if (code < 200 || code >= 300) {
                    throw new IllegalStateException("服务器返回 HTTP " + code);
                }

                long total = conn.getContentLengthLong();
                if (total <= 0 && expectedSizeBytes > 0) {
                    total = expectedSizeBytes;
                }
                MessageDigest digest = MessageDigest.getInstance("SHA-256");

                try (
                    InputStream in = new BufferedInputStream(conn.getInputStream());
                    FileOutputStream out = new FileOutputStream(tmpFile)
                ) {
                    byte[] buf = new byte[16384];
                    long downloaded = 0L;
                    int lastReported = -1;
                    long lastReportedBytes = 0L;
                    int read;
                    while ((read = in.read(buf)) != -1) {
                        out.write(buf, 0, read);
                        digest.update(buf, 0, read);
                        downloaded += read;
                        if (total > 0) {
                            int pct = (int) Math.min(99, (downloaded * 100L) / total);
                            if (pct >= lastReported + 2 || pct == 99) {
                                lastReported = pct;
                                activity.emitUpdateProgress("downloading", pct, "正在下载安装包…");
                            }
                        } else if (downloaded - lastReportedBytes >= 256 * 1024) {
                            lastReportedBytes = downloaded;
                            int syntheticPct = (int) Math.min(92, (downloaded / (64 * 1024)));
                            activity.emitUpdateProgress("downloading", syntheticPct, "正在下载安装包…");
                        }
                    }
                    out.flush();
                }

                activity.emitUpdateProgress("verifying", 100, "正在校验安装包完整性…");
                String actualSha256 = toHex(digest.digest());
                if (!TextUtils.isEmpty(expectedSha256)) {
                    String want = expectedSha256.trim().toLowerCase(Locale.ROOT);
                    if (!want.equals(actualSha256)) {
                        tmpFile.delete();
                        throw new SecurityException("安装包 SHA-256 校验未通过");
                    }
                }

                if (finalApk.exists()) finalApk.delete();
                if (!tmpFile.renameTo(finalApk)) {
                    throw new IllegalStateException("保存安装包失败");
                }
                tmpFile = null;
                lastVerifiedApk = finalApk;

                if (!canInstallPackages(activity)) {
                    savePendingApk(activity, finalApk);
                    activity.emitUpdateProgress(
                        "permission_required",
                        100,
                        "请先开启允许安装此来源应用的权限"
                    );
                    return;
                }

                activity.emitUpdateProgress("installing", 100, "正在拉起系统安装器…");
                launchInstaller(activity, finalApk);
            } catch (Exception e) {
                if (tmpFile != null && tmpFile.exists()) tmpFile.delete();
                String msg = e.getMessage() != null ? e.getMessage() : "下载更新失败";
                activity.emitUpdateProgress("error", 0, msg);
            } finally {
                if (conn != null) conn.disconnect();
                BUSY.set(false);
            }
        }, "PortalApkUpdater").start();

        return true;
    }

    @SuppressWarnings("deprecation")
    private static void launchInstaller(MainActivity activity, File apkFile) {
        activity.runOnUiThread(() -> {
            try {
                Uri contentUri = FileProvider.getUriForFile(
                    activity,
                    activity.getPackageName() + ".fileprovider",
                    apkFile
                );
                Intent intent = new Intent(Intent.ACTION_VIEW);
                intent.setDataAndType(contentUri, APK_MIME);
                intent.setClipData(ClipData.newRawUri("apk", contentUri));
                intent.addFlags(
                    Intent.FLAG_GRANT_READ_URI_PERMISSION
                        | Intent.FLAG_ACTIVITY_NEW_TASK
                        | Intent.FLAG_ACTIVITY_CLEAR_TOP
                );
                if (intent.resolveActivity(activity.getPackageManager()) != null) {
                    activity.startActivity(intent);
                    return;
                }
                // OEM fallback for ROMs that only resolve ACTION_INSTALL_PACKAGE
                Intent fallback = new Intent(Intent.ACTION_INSTALL_PACKAGE);
                fallback.setData(contentUri);
                fallback.setClipData(ClipData.newRawUri("apk", contentUri));
                fallback.addFlags(
                    Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK
                );
                activity.startActivity(fallback);
            } catch (Exception e) {
                activity.emitUpdateProgress(
                    "error",
                    0,
                    "无法拉起系统安装界面：" + (e.getMessage() != null ? e.getMessage() : "请重试")
                );
            }
        });
    }

    private static void savePendingApk(Context ctx, File file) {
        SharedPreferences prefs = ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        prefs.edit().putString(KEY_PENDING_APK_PATH, file.getAbsolutePath()).apply();
    }

    private static File loadPendingApk(Context ctx) {
        SharedPreferences prefs = ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        String path = prefs.getString(KEY_PENDING_APK_PATH, null);
        if (TextUtils.isEmpty(path)) return null;
        File f = new File(path);
        return f.isFile() ? f : null;
    }

    private static void clearPendingApk(Context ctx) {
        SharedPreferences prefs = ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        prefs.edit().remove(KEY_PENDING_APK_PATH).apply();
    }

    private static File findLatestCachedApk(Context ctx) {
        File dir = new File(ctx.getCacheDir(), "updates");
        File[] files = dir.listFiles();
        if (files == null) return null;
        File newest = null;
        for (File f : files) {
            if (f.isFile() && f.getName().endsWith(".apk")) {
                if (newest == null || f.lastModified() > newest.lastModified()) {
                    newest = f;
                }
            }
        }
        return newest;
    }

    private static void cleanOldApks(File updateDir) {
        File[] files = updateDir.listFiles();
        if (files == null) return;
        for (File f : files) {
            if (f.isFile()) f.delete();
        }
    }

    private static String toHex(byte[] bytes) {
        StringBuilder sb = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) {
            sb.append(String.format(Locale.ROOT, "%02x", b));
        }
        return sb.toString();
    }
}
