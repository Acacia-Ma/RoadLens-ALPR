# RoadLens-ALPR 开发者指南 · Developer guide

[中文使用指南](../README.md) · [English](#english) · [验证记录](verification.md)

## 简体中文

### 开发环境

在 Windows 上安装 64 位 Python 3.11 至 3.13、Node.js 22.12+ 和 npm。在项目根目录打开 PowerShell。`-Setup` 会创建或复用项目内的 `.venv`，安装 Python 依赖后退出。

```powershell
.\RoadLens-ALPR.cmd -Setup
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

- 前端使用 Vue 3、TypeScript、Vite、Tailwind CSS 4 和 [HeroUI 样式](https://github.com/heroui-inc/heroui/blob/v3/packages/styles/README.md)。Vite 开发服务器默认使用 `8080` 端口，将 `/api` 转发到 `127.0.0.1:5026`。后端使用 Flask、Waitress、SQLite、PyTorch 和 OpenCV。
- 新增界面文案时用 `tr()` 标记中文，在[词表](../locales/en.json)中补齐英文。构建时会从[页面和操作名称](../frontend/src/lib/commandNames.ts)生成双语搜索索引。启动器和报告也使用这份词表。修改后重建前端、重启服务并运行[语言测试](../frontend/tests/i18n.spec.ts)。

### 验证改动

```powershell
.\.venv\Scripts\python.exe tools\check.py
.\.venv\Scripts\python.exe -m unittest discover -s backend -v
Push-Location frontend
npm.cmd test
Pop-Location
```

`tools\check.py` 会校验权重并对两张示例图片执行推理。要比对来源仓库的权重和 OCR 代码，追加 `--compare "D:\Models\plate-source"`，将示例路径替换为包含 `backend/model/` 和 `backend/plate_recognition/` 的目录。

Playwright 在临时工作区运行，Windows 默认使用 Edge 和模拟相机。浏览器测试默认用 CPU。如需验证 CUDA，在 `npm.cmd test` 前设置 `$env:TEST_DEVICE = "cuda:0"`，完成后用 `Remove-Item Env:\TEST_DEVICE` 恢复默认设置。已验证的版本和范围见[测试记录](verification.md)。

### 准备发布

1. 新增或移除公开文件时，先检查[打包规则](../tools/package.py)，再运行 `.\.venv\Scripts\python.exe -B tools\package.py --refresh-sources`，审阅[文件清单](../tools/source-files.txt)。工作台也按这份清单提供源码下载。请将凭据、`var/` 中的原始画面和车牌记录、备份留在清单之外。
2. 运行 `.\.venv\Scripts\python.exe -B tools\package.py --github`，将源码导出到 `artifacts/github/RoadLens-ALPR/`。已存在的目录会保留。导出排除 Git 历史、运行环境、缓存、前端构建产物和工作区数据。
3. 用 `git ls-files backend/model backend/fonts frontend/src/fonts` 核对权重和字体。检测权重约 61 MiB，建议使用 Git 推送。分发前核对[许可证](../LICENSE)和[第三方声明](../NOTICE.md)。

## English

[User guide](../README_EN.md) · [简体中文](#简体中文) · [Verification log](verification.md#english-summary)

### Set up the project

Install 64-bit Python 3.11–3.13, Node.js 22.12+ and npm on Windows. Open PowerShell in the project root. The `-Setup` option prepares the project’s `.venv`, installs Python dependencies and exits.

```powershell
.\RoadLens-ALPR.cmd -Setup
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

- The frontend uses Vue 3, TypeScript, Vite, Tailwind CSS 4 and [HeroUI styles](https://github.com/heroui-inc/heroui/blob/v3/packages/styles/README.md). The Vite development server listens on port `8080` and forwards `/api` to `127.0.0.1:5026`. The backend uses Flask, Waitress, SQLite, PyTorch and OpenCV.
- Wrap Chinese interface text in `tr()` and add its translation to the [English catalog](../locales/en.json). The build generates a bilingual search index from [page and action names](../frontend/src/lib/commandNames.ts). The launcher and reports share the catalog. After editing it, rebuild the interface, restart the service and run the [language tests](../frontend/tests/i18n.spec.ts).

### Test changes

```powershell
.\.venv\Scripts\python.exe tools\check.py
.\.venv\Scripts\python.exe -m unittest discover -s backend -v
Push-Location frontend
npm.cmd test
Pop-Location
```

`tools\check.py` verifies the weights and runs inference on two samples. To compare the weights and OCR code with the upstream repository, append `--compare "D:\Models\plate-source"`. Replace that path with the directory containing `backend/model/` and `backend/plate_recognition/`.

Playwright runs in a temporary workspace with a simulated camera. On Windows it uses Edge by default. Browser tests use the CPU unless you set `$env:TEST_DEVICE = "cuda:0"` before `npm.cmd test`. Run `Remove-Item Env:\TEST_DEVICE` afterwards to return to the default. See the [verification log](verification.md#english-summary) for tested configurations.

### Prepare a release

1. When adding or removing public files, review the [packaging rules](../tools/package.py), run `.\.venv\Scripts\python.exe -B tools\package.py --refresh-sources` and inspect the [file list](../tools/source-files.txt). The workbench uses this list for source downloads. Exclude credentials, backups, original media and plate records stored in `var/`.
2. Run `.\.venv\Scripts\python.exe -B tools\package.py --github` to export the source to `artifacts/github/RoadLens-ALPR/`. The tool leaves existing directories intact and excludes Git history, environments, caches, compiled frontend files and workspace data.
3. Check the weights and fonts with `git ls-files backend/model backend/fonts frontend/src/fonts`. Use Git to push the roughly 61 MiB detector. Review the [license](../LICENSE) and [third-party notices](../NOTICE.md) before distribution.
