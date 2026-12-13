<h1 align="center">Umi-OCR-PPOCRv6 桌面版</h1>

<p align="center">
  <strong>在 Umi-OCR 的基础上进一步开发 · 识别引擎换用 SimdPaddleOCR 纯 C# SIMD · 完全本地推理</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/Umi--OCR-MIT-blue.svg" alt="MIT"></a>
  <a href="LICENSE-SimdPaddleOCR"><img src="https://img.shields.io/badge/SimdPaddleOCR-Apache--2.0-green.svg" alt="Apache-2.0"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-success.svg" alt="platform">
  <img src="https://img.shields.io/badge/离线运行-无需联网-ff7a45.svg" alt="offline">
  <img src="https://100milionseek.top/badge.svg" alt="100milionseek">
</p>

---

## 这是什么

本软件**在 [Umi-OCR](https://github.com/hiroi-sora/Umi-OCR) 的基础上进一步开发**，不是从零重写。三件事：

1. **界面与交互沿用 Umi-OCR** —— 暖色系配色（珍珠白底、宝蓝强调、暖炭文字）、图标体系、托盘使用习惯都取自 Umi-OCR。
2. **识别引擎换用 [SimdPaddleOCR](https://github.com/sdcb/SimdPaddleOCR)** —— 纯 C# SIMD 推理，不依赖 OpenCV / ONNX Runtime / Paddle Inference 等原生库；模型权重直接内嵌在 DLL 里，运行时零联网、零外部依赖。
3. **把 SimdPaddleOCR 3.0 的网页工作台封装成桌面软件** —— WebView2 无边框外壳、系统托盘常驻、全局热键截图识别、本地服务自动托管（自动选空闲端口、健康检查就绪后再加载界面）。

> **本软件仓库**：[github.com/py97/Umi-OCR-PPOCRv6](https://github.com/py97/Umi-OCR-PPOCRv6)
> **镜像仓库**：[cnb.cool/py6677/Umi-OCR-PPOCRv6](https://cnb.cool/py6677/Umi-OCR-PPOCRv6)

**免费、开源、完全离线**。完整可运行程序随 Releases 分发，解压即用，无需联网、无需安装 .NET。

---

## ✨ 界面预览

桌面版实际运行效果（1440×900）：

<p align="center">
  <img src="https://github.com/py97/Umi-OCR-PPOCRv6/releases/download/v3.0.0-desktop/home.jpg" width="49%" alt="首页">
  <img src="https://github.com/py97/Umi-OCR-PPOCRv6/releases/download/v3.0.0-desktop/ocr.jpg" width="49%" alt="文字识别">
</p>
<p align="center">
  <img src="https://github.com/py97/Umi-OCR-PPOCRv6/releases/download/v3.0.0-desktop/batch.jpg" width="49%" alt="批量处理">
  <img src="https://github.com/py97/Umi-OCR-PPOCRv6/releases/download/v3.0.0-desktop/about.jpg" width="49%" alt="关于">
</p>
<p align="center"><sub>左上起：首页 · 文字识别 · 批量处理 · 关于（选项排右侧「截图 Alt+Q」按钮与右上角窗口按钮为桌面版特有）</sub></p>

---

## 功能特性

- **五个识别能力页**：文字识别、文档解析、表格识别、印章识别、图像展平。
- **全局热键截图识别**：`Alt+Q` 框选屏幕任意区域 → 自动复制图片 → 自动跳到「文字识别」页完成识别，不管当前在哪个页面。五个能力页的选项排右侧也提供同一个「截图」按钮。
- **系统托盘常驻**：关闭窗口即缩到托盘，托盘双击召回；退出走托盘菜单。
- **批量处理**：一次导入多张图片并行识别，支持导出。
- **历史记录**：识别结果留存本机，随时回看。
- **完全离线**：模型权重内嵌，推理全在本机，图片不上传任何服务器。
- **多语言界面**：简体中文 / English 一键切换。
- **REST API**：自带 `/api/v1/*` 接口，可被其他程序调用（API 页有完整文档）。

---

## 下载与运行

前往 **Releases** 下载对应平台的压缩包，解压即用。

| 平台 | 推荐包 | 备选 |
| --- | --- | --- |
| Windows 10/11 x64 | `Umi-OCR-PPOCRv6_Desktop_win64.zip` | — |
| Linux x64（麒麟/UOS/Ubuntu） | `umi-ocr-ppocrv6_3.0.0_amd64.deb` | `Umi-OCR-PPOCRv6_linux-x64.tar.gz` |
| Linux arm64（飞腾/鲲鹏） | `umi-ocr-ppocrv6_3.0.0_arm64.deb` | `Umi-OCR-PPOCRv6_linux-arm64.tar.gz` |
| Linux x86_64（RPM 系） | `umi-ocr-ppocrv6-3.0.0-1.x86_64.rpm` | 同上 tar.gz |
| macOS Intel | `Umi-OCR-PPOCRv6_osx-x64.app.tar.gz` | — |
| macOS Apple Silicon | `Umi-OCR-PPOCRv6_osx-arm64.app.tar.gz` | — |

### Windows

解压后双击 `Umi-OCR-PPOCRv6.exe`。程序自带 .NET 运行时，**不需要安装 .NET**。
唯一前提是 WebView2 运行时：Windows 11 自带；Windows 10 多数机器没有，需装一次
[Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)（可离线安装）。

### Linux / macOS

当前发布包是「**本地识别服务 + 网页工作台**」形态：启动后自动选空闲端口、拉起服务、等健康检查就绪后打开浏览器。功能完整（五个能力页、批量、历史、API），截图识别可用系统截图工具截图后直接粘贴到「文字识别」页。

**Debian / Ubuntu / 麒麟 / 统信 UOS（.deb）**

```bash
sudo dpkg -i umi-ocr-ppocrv6_3.0.0_amd64.deb
```

装完后应用菜单里出现「Umi-OCR-PPOCRv6」，点它即可启动；也可在终端执行 `umi-ocr-ppocrv6`。
卸载：`sudo apt remove umi-ocr-ppocrv6`

**RHEL / CentOS / openEuler 等 RPM 系**

```bash
sudo rpm -i umi-ocr-ppocrv6-3.0.0-1.x86_64.rpm
```

同样装完出现菜单项，卸载 `sudo rpm -e umi-ocr-ppocrv6`。

**便携包（tar.gz，免安装）**

```bash
tar -xzf Umi-OCR-PPOCRv6_linux-x64.tar.gz
cd Umi-OCR-PPOCRv6_linux-x64
./启动.sh
```

**macOS**

```bash
tar -xzf Umi-OCR-PPOCRv6_osx-arm64.app.tar.gz     # 或 osx-x64
```

解压得到 `Umi-OCR-PPOCRv6.app`，拖进「应用程序」。**首次启动要右键 → 打开 → 再点「打开」**（程序未做代码签名，这样绕过 Gatekeeper 一次即可）。若提示「已损坏」，终端执行 `xattr -cr /Applications/Umi-OCR-PPOCRv6.app`。

服务自带 .NET 运行时，不依赖系统 dotnet。Linux 需要 glibc 2.23+（麒麟 V10、统信 UOS 20 均满足）及可用浏览器。

> 跨平台桌面壳（Tauri，无边框窗口 + 托盘常驻 + 全局热键 Alt+Q）代码已完成，正在联调，将随下一版本提供。

---

## 技术架构

```
┌─────────────────────────┐
│  桌面壳                  │  Windows: WinForms + WebView2
│  无边框窗口 / 托盘 / 热键 │  Linux/macOS: 服务 + 浏览器（Tauri 壳开发中）
└───────────┬─────────────┘
            │ 加载 http://127.0.0.1:<自动端口>
┌───────────▼─────────────┐
│  网页工作台              │  Vue 3 + TypeScript
│  五个能力页 / 批量 / 历史 │  暖色令牌取自 Umi-OCR
└───────────┬─────────────┘
            │ REST /api/v1/*
┌───────────▼─────────────┐
│  本地识别服务            │  ASP.NET Core 10，自包含
│  SimdPaddleOCR 引擎      │  纯 C# SIMD，模型权重内嵌 DLL
└─────────────────────────┘
```

服务每次启动自动挑一个空闲端口，宿主退出时一并结束服务进程；异常退出也不会残留孤儿进程。

---

## 与 Umi-OCR 的关系

| 维度 | Umi-OCR | 本软件 |
| --- | --- | --- |
| 定位 | 独立完整的离线 OCR 工具 | 在 Umi-OCR 基础上进一步开发的桌面版 |
| 界面技术 | Qt / QML（PySide2） | Vue 3 网页工作台 + WebView2 外壳 |
| 界面风格 | 暖色无边框 | **沿用** Umi-OCR 的暖色令牌与图标体系 |
| 识别引擎 | 可插拔插件（含 PP-OCRv6 等） | **SimdPaddleOCR** 纯 C# SIMD，进程内推理 |
| 原生依赖 | 依赖 OpenCV 等原生库 | **零原生依赖**，模型内嵌 DLL |
| 截图识别 | 支持 | 支持（全局热键 Alt+Q，自动进文字识别页） |
| 平台 | Windows | Windows / Linux / macOS |

本软件不替换 Umi-OCR，也不声称是它的替代品；它是建立在 Umi-OCR 界面设计与 SimdPaddleOCR 引擎之上的进一步开发。

---

## 系统要求

| 平台 | 最低要求 |
| --- | --- |
| Windows | Windows 10 1903+ / Windows 11，x64；WebView2 运行时 |
| Linux | glibc 2.23+，x86_64 或 aarch64；有可用浏览器 |
| macOS | macOS 11+，x86_64 或 arm64；有可用浏览器 |

内存建议 4 GB 以上（加载模型时占用较多）；磁盘约 1.2 GB。

---

## 许可与致谢

- **Umi-OCR**（界面设计基础）：Copyright (c) 2023 [hiroi-sora](https://github.com/hiroi-sora)，MIT。
- **SimdPaddleOCR**（识别引擎）：Copyright (c) 2023-2026 [sdcb](https://github.com/sdcb)，Apache-2.0（见 `LICENSE-SimdPaddleOCR`）。
- **PaddleOCR 模型**（PP-OCRv6 / PP-OCRv5 / 文档结构模型）：Apache-2.0，源自 [PaddlePaddle](https://github.com/PaddlePaddle/PaddleOCR)。
- **.NET 运行时**：随程序自包含分发，MIT。

本软件在 MIT 许可下分发，保留上述全部原始版权声明（详见 `NOTICE.md`）。

---

## 免责声明

本软件按「原样」提供，不提供任何明示或暗示的担保。使用本软件所产生的任何后果由使用者自行承担。
各第三方组件的许可条款以对应许可证文件及 `NOTICE.md` 为准。

---

## Star History

<a href="https://www.star-history.com/?repos=py97%2FUmi-OCR-PPOCRv6&type=date&legend=top-left">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=py97/Umi-OCR-PPOCRv6&type=date&theme=dark&legend=top-left" />
<source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=py97/Umi-OCR-PPOCRv6&type=date&legend=top-left" />
<img alt="Star History Chart" src="https://api.star-history.com/chart?repos=py97/Umi-OCR-PPOCRv6&type=date&legend=top-left" />
</picture>
</a>

---

<p align="center">基于 <a href="https://github.com/hiroi-sora/Umi-OCR">Umi-OCR</a> 进一步开发 · 引擎 <a href="https://github.com/sdcb/SimdPaddleOCR">SimdPaddleOCR</a> · MIT 许可</p>
