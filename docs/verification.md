# RoadLens-ALPR 1.8.1 验证记录

以下记录说明这台开发机上实际执行的检查，便于在另一台机器复现。示例数量有限，结果不能用作准确率、召回率或设备性能承诺。

## 1.8.1 项目标识与发布验证

[中文快速启动](../README.md#快速启动) · [English quick start](../README_EN.md#quick-start) · [界面图集](screenshots.md) · [打包测试](../backend/tests/test_package.py)

| 检查项目 | 方法和结果 |
| --- | --- |
| 项目标识 | 核对 `RoadLens-ALPR` 的中英文窗口标题、导航标识、帮助、系统信息、启动器、报告、数据集说明和下载文件名。五个 CMD 入口均通过两种语言的帮助检查。原 `RoadLens.cmd` 可以复用已启动的工作区。 |
| 界面和文档 | 在 Windows 的 Microsoft Edge 中截取 74 对中英文界面，共 148 个互不重复的 PNG。两份 README 各显示 7 个对应场景。用本地 Markdown 渲染页检查浅色和深色封面、390 和 1060 像素宽度的图片加载与页面宽度。相机使用模拟视频流，移动设备通过浏览器窗口尺寸模拟。 |
| 回归测试 | `python -m unittest discover -s backend -v` 通过 96 项。前端 94 项检查在 CPU 和 CUDA 上各通过一次。Ruff、Prettier、Vue TypeScript 类型检查及 Vite 生产构建均通过。 |
| 本机升级 | 工作区空闲后从新版入口停止旧服务，再启动 1.8.1。换版前后比对 SQLite 12 张业务表的逐表摘要、完整性和外键。对 13 个页面逐一切换中英文，检查 390 和 1440 像素布局，共 52 个组合。原有任务和名单保持一致。 |
| 模型和安装 | 通过 `tools/check.py --compare` 核对两份权重及四个 OCR 模块。在带空格的全新路径中，由启动器创建项目内 `.venv`。受限网络下使用 `-Once` 验证 PyPI、清华、阿里云的切换顺序。联网重试后安装成功，`pip check` 通过。新环境用 CPU 运行自检，快速路和双层黄牌两张图的三个号码与 CUDA 一致。 |
| 导出与恢复 | 在刚安装好的独立工作区导入两张图片，识别出 4 块车牌，下载英文复核报告和工作区备份。用 `恢复备份.cmd` 恢复到另一个空目录，核对 2 个任务、4 条车牌记录、10 个媒体文件的 SHA-256 和接口返回的记录。两次启动均通过 `停止服务.cmd` 正常退出。 |
| 发布目录 | 用 `--github` 的独立源码副本执行 `npm.cmd ci --offline` 和 `npm.cmd run build`。安装使用已缓存的 npm 依赖，18 个构建文件与正式版逐个一致。验证源码导出排除运行数据和编译产物，已有目录不会被覆盖。 |

## 随附模型、字体与许可核对

- [完整许可证](../LICENSE)逐字节匹配 [yolo26-plate 上游版本](https://github.com/we0091234/yolo26-plate/blob/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5/LICENSE)。保留旧版 MIT、前端组件和字体声明。[来源说明](../NOTICE.md)记录本地 OCR 适配差异。
- 使用临时 Git 索引在 Windows 检出源码，核对两份模型、四个 OCR 文件、9 个 WOFF2 和 Noto Sans SC 字体的 SHA-256。字体覆盖 OCR 字符表和图片标注的「未识别」提示。
- 使用 Edge 在 320、390、768、1440 像素宽度检查中英文帮助，打开许可证和来源说明，下载源码并对照[公开清单](../tools/source-files.txt)逐文件核验。下载内容不包含本机任务、虚拟环境或依赖缓存。
- 新增检查覆盖源码清单缺失、重复和越界路径、私有文件、跨站请求、许可入口及中文标注渲染。两份 README 的本地链接、帮助截图和图集均已检查。

### English summary

The Windows checkout retained both weights, four adapted OCR modules, the annotation font and nine web fonts. The browser source download matched the [public inventory](../tools/source-files.txt) and contained no workspace data. Tests covered localized help at four widths, glyph rendering, missing files and invalid source paths. See [provenance](../NOTICE.md#english) for the distinction between the original model files and the OCR adaptations.

## 模型与结果

运行 `tools/check.py --compare` 与本次重构使用的本机 YOLO26 项目核对两份权重的 SHA-256 和四个 OCR 模块的文件内容。另与 [we0091234/yolo26-plate 的固定版本](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5/weights) 对比两份公开权重，内容一致。CPU 和 GPU 均完成推理。

| 输入 | 观察结果 |
| --- | --- |
| 城市快速路合成图片 | 沪A6K219 蓝色单层，沪AD58271 绿色单层 |
| 双层黄牌图片 | 京EA5331 黄色双层 |
