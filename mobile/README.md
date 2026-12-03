# Portal Mobile — Donut × Will Capacitor Android 双端壳工程

本目录通过 **Capacitor 7 远程 URL 模式 + Gradle 双 Product Flavor** 同源产出两枚独立、互不冲突的安卓 APK：

| Flavor | 应用名 | 包名 (`applicationId`) | 线上入口 | 特殊适配 |
|---|---|---|---|---|
| `donut` | **Donut** | `fun.icebear.donut` | `http://43.139.111.113:8443`（备案后切 `https://icebear-yearning.fun`） | 仅对备案前 IP 放行明文 HTTP；内嵌同源 **I-land**（GPU 硬件加速 + 自动播放音频 + 双 Cookie 持久化） |
| `will` | **Will** | `top.ameii.will` | `https://ameii-will.top:18760` | 纯 HTTPS 严格校验；植系图标与暗/亮启动页；无 Donut/I-land 代码 |

## 本地环境前置（Windows）

- **JDK 21**（`JAVA_HOME=C:\Program Files\Java\jdk-21`）
- **轻量 Android SDK**（`ANDROID_HOME=D:\Android\Sdk`，仅需 `cmdline-tools` + `platform-tools` + `platforms;android-35` + `build-tools;35.0.0`，无需安装 Android Studio）
- `android/local.properties`（已被 `.gitignore` 忽略）：`sdk.dir=D\:\\Android\\Sdk`

## 常用构建命令（在 `D:\OpenClaw\portal\mobile` 执行）

```powershell
# 1. 修改 editions.json 后同步双 Flavor 配置
pnpm run sync:flavors

# 2. 重新生成双端启动图标与启动页资源（在 WSL2 中运行 Pillow）
wsl -d OpenClaw -- /home/openclaw/portal-venv/bin/python3 /mnt/d/OpenClaw/portal/mobile/scripts/generate_android_icons.py

# 3. 编译 Debug APK（双端分别或同时编译）
cd android
.\gradlew.bat assembleDonutDebug
.\gradlew.bat assembleWillDebug
```

产物输出路径：
- Donut：`android/app/build/outputs/apk/donut/debug/app-donut-debug.apk`
- Will：`android/app/build/outputs/apk/will/debug/app-will-debug.apk`
