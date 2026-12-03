# Portal Mobile — Donut × Will Capacitor Android 双端壳工程

本目录通过 **Capacitor 7 远程 URL 模式 + Gradle 双 Product Flavor** 同源产出两枚独立、互不冲突的安卓 APK：

| Flavor | 应用名 | 包名 (`applicationId`) | 线上入口 | 特殊适配 |
|---|---|---|---|---|
| `donut` | **Donut** | `fun.icebear.donut` | `http://43.139.111.113:8443`（备案后切 `https://icebear-yearning.fun`） | 仅对备案前 IP 放行明文 HTTP；内嵌同源 **I-land**（GPU 硬件加速 + 自动播放音频 + 双 Cookie 持久化） |
| `will` | **Will** | `top.ameii.will` | `https://ameii-will.top:18760` | 纯 HTTPS 严格校验；植系图标与暗/亮启动页；无 Donut/I-land 代码 |

## 已集成原生能力（M2）

- **分级系统返回键**：`MainActivity` 拦截 `OnBackPressedDispatcher` → 调用 `window.__portalHandleBack()`（弹窗 → 抽屉 → 子视图 → 主路由降级），回到 `#chat` 根页后 2 秒内双击返回桌面后台保活（不杀 WebView 与 SSE）。
- **Android 15 Edge-to-Edge 与主题状态栏同步**：自动适配 `systemBars` 与 `ime` 软键盘安全区，随 Donut/Will 浅深主题实时切换状态栏/导航栏底色与图标反色。
- **原生文件下载桥 (`PortalNativeBridge`)**：记账 CSV、报销 ZIP 通过 `MediaStore.Downloads`（Android 10+ 零权限）保存至系统下载目录；Vault 直链下载自动携带登录 Cookie 移交系统 `DownloadManager`。
- **番茄专注屏幕常亮**：接入 `FLAG_KEEP_SCREEN_ON`。

## 本地环境前置（Windows）

- **JDK 21**（`JAVA_HOME=C:\Program Files\Java\jdk-21`）
- **轻量 Android SDK**（`ANDROID_HOME=D:\Android\Sdk`，无需安装 Android Studio）
- `android/local.properties`（gitignored）：`sdk.dir=D\:\\Android\\Sdk`
- `android/keystore.properties`（gitignored，参考 `keystore.properties.example`）：指向仓库外的正式签名密钥（如 `D:\Android\Keys\portal-release.jks`）

## 常用构建命令

```powershell
# 1. 修改 editions.json 后同步双 Flavor 配置
pnpm --dir D:\OpenClaw\portal\mobile run sync:flavors

# 2. 重新生成双端启动图标与启动页资源（在 WSL2 中运行 Pillow）
wsl -d OpenClaw -- /home/openclaw/portal-venv/bin/python3 /mnt/d/OpenClaw/portal/mobile/scripts/generate_android_icons.py

# 3. 本地一键构建正式签名双版 Release APK（含 apksigner 验签与 SHA256SUMS.txt）
powershell -ExecutionPolicy Bypass -File D:\OpenClaw\portal\mobile\scripts\build_release_apks.ps1

# 可选：指定版本号或仅打单版
powershell -ExecutionPolicy Bypass -File D:\OpenClaw\portal\mobile\scripts\build_release_apks.ps1 -VersionName 1.2.0 -VersionCode 10200 -Edition donut

# 4. 将正式签名 APK + latest.json 推送至线上服务器（供手机端应用内自动更新）
powershell -ExecutionPolicy Bypass -File D:\OpenClaw\portal\mobile\scripts\publish_mobile_apk.ps1 -Edition both -VersionName 1.2.0 -VersionCode 10200 -Notes "新增应用内自动更新","重构移动端个人中心与软件信息页"
```

正式签名产物输出至 `mobile/dist/`（gitignored）：
- `Donut-v<version>.apk`
- `Will-v<version>.apk`
- `SHA256SUMS.txt`

## GitHub Actions 自动化打包（M3）

工作流位于 `.github/workflows/android-apk.yml`，在 GitHub 仓库 `Settings -> Secrets and variables -> Actions` 配置以下 4 个 Secrets 后即可自动构建并发布正式签名双版 APK：

| Secret 名称 | 说明 |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | 正式 `.jks` 文件的 Base64 编码 |
| `ANDROID_KEYSTORE_PASSWORD` | `keystore.properties` 中的 `storePassword` |
| `ANDROID_KEY_ALIAS` | `portal-release` |
| `ANDROID_KEY_PASSWORD` | `keystore.properties` 中的 `keyPassword` |

在本地 Windows PowerShell 导出 `ANDROID_KEYSTORE_BASE64` 到剪贴板：

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes('D:\Android\Keys\portal-release.jks')) | Set-Clipboard
```

推送版本标签即可触发自动打包并创建 GitHub Release：

```bash
git tag android-v1.1.0
git push origin android-v1.1.0
```
