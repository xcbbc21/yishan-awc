# Yishan_AWC Android 原生客户端

基于 **Kotlin + Jetpack Compose + Material 3** 开发的 Yishan_AWC（一闪工作日历）原生 Android 手机端客户端，纯通过 `/api/v1` HTTP 契约与服务端交互。

## 主要功能

- **灵活连接与认证**
  - 支持自由配置任意服务端地址（兼容 HTTPS 域名、云端 HTTP+IP 如 `http://129.211.0.86` 以及局域网本地部署）。
  - 自动探测 `/health` 接口，识别是否开启管理员认证；支持管理员密码登录与本地免认证直连。
  - 会话 Token 使用 Android Keystore (`AES/GCM/NoPadding`) 加密存储，本地不保存明文密码。
- **工作日历（月 / 周 / 日三视图）**
  - 日期归属与时间展示严格统一按 `Asia/Shanghai` (UTC+8) 计算。
  - 月视图每日显示任务数与多状态色条；周视图横向 7 日条；日视图内置 24 小时活跃分布柱状图并支持按小时筛选。
  - 结合服务端 `ETag / If-None-Match` 实现省流量下拉刷新与每 60 秒自动刷新。
- **任务详情与完整时间线**
  - 展示任务快照、最新成果、阻塞原因、下一步、安全产出链接（仅允许 `http:` / `https:` / `mailto:`）与完整事件时间轴（含迟到未覆盖快照标记）。
  - 支持单条日志删除、批量勾选删除及整任务删除（均带二次确认）。
- **未结事项与全局搜索**
  - 独立「未结」页签集中追踪进行中与阻塞任务，高亮显示跨日与已持续天数。
  - 独立「搜索」页签支持跨日期分页检索，并可叠加 Agent / 项目 / 状态多维筛选。
- **Agent 准入管理与主题偏好**
  - 在「管理」页签直接审批（批准 / 拒绝 / 吊销 / 删除）Agent 白名单申请，底栏实时显示待审批数量徽标。
  - 延续 Web 端靛蓝浅色风格并完整适配深色模式（支持跟随系统 / 浅色 / 深色切换）。

## 云端编译打包（无需本机安装 Android SDK）

项目已内置 GitHub Actions 云端构建工作流：[`.github/workflows/android-build.yml`](../../.github/workflows/android-build.yml)。

- 每次推送涉及 `clients/android/**` 的变更，或在 GitHub 仓库 `Actions → Android Cloud Build` 页面点击 **Run workflow**，都会在云端 `ubuntu-latest` 环境自动完成：
  1. 运行全部 Kotlin 单元测试 (`testDebugUnitTest`)
  2. 运行 Android Lint 检查 (`lintDebug`)
  3. 编译并输出可安装 APK (`assembleDebug`)，作为 Artifact `yishan-awc-android-debug-apk` 上传保留 30 天。
- 可通过 GitHub 页面直接下载 APK，或使用 `gh` 命令行下载后通过 `adb install` 安装到手机：
  ```bash
  gh run download --name yishan-awc-android-debug-apk -D ./apk-out
  adb install -r ./apk-out/yishan-awc-android-v0.5.0-debug.apk
  ```

## 本地 Android Studio 打开（可选）

如果本机装有 Android Studio（Ladybug / 2024.2+）及 JDK 17，直接打开 `clients/android` 目录即可同步并运行。
