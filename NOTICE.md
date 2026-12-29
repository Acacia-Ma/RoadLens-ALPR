# RoadLens-ALPR

Copyright (c) 2026 RoadLens-ALPR contributors

[项目主页 / Project home](https://github.com/Acacia-Ma/RoadLens-ALPR) · [English](#english) · [GNU AGPL v3](LICENSE)

## 许可与来源

你可以依照 [GNU Affero General Public License 第 3 版](LICENSE)（`AGPL-3.0-only`）使用、修改和再分发本版 RoadLens-ALPR 集成程序，包括商业使用。请按许可证保留适用的版权和许可声明。欢迎保留上方原项目链接。本说明不增加许可条件。在适用法律允许的范围内，本程序不提供任何担保。

### 版本与改动

- 本版于 2026-12-29 更新。项目从原 YOLOv5 工作台重构为使用 YOLO26s 的本机车牌识别工作台，重新实现界面、任务队列、复核、导出和启动流程。本次发布统一许可说明，补全随附字体与获取源码的入口。
- 原项目按 MIT 发布的内容保留[原版权和 MIT 声明](docs/licenses/yolov5-mit.txt)。本次许可选择不撤销已经取得的权利。第三方材料的版权仍归相应权利人。
- [we0091234/yolo26-plate](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5) 的[许可](docs/licenses/AGPL-3.0.txt)为 AGPL-3.0。`backend/model/` 下的两份权重与上游提交 `72fdaaf` 的 `weights/` 目录内同名文件逐字节一致。
- `backend/plate_recognition/` 沿用本次重构所用 YOLO26 项目的 OCR 适配版本。相对上述上游，包含包初始化文件、调整过的网络定义和推理代码，以及双层车牌拆分逻辑的整理。它们与权重分开核对，不是上游目录的逐字节副本。上游提供[检测训练代码](https://github.com/we0091234/yolo26-plate/blob/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5/train.py)和 [OCR 训练项目](https://github.com/we0091234/crnn_plate_recognition)的说明。
- 启动器按 [Python 依赖清单](backend/requirements.txt)安装 [Ultralytics 8.4.75](https://github.com/ultralytics/ultralytics/tree/v8.4.75)，本项目使用其 AGPL-3.0 许可选项。模型来源、文件一致性和适用许可需要分别核对。摘要不能证明训练数据或其他第三方材料的权属。

### 模型与字体

两份权重都从本地加载，来源为上游的 [weights 目录](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5/weights)。

- [`yolo26s-plate-detect.pt`](backend/model/yolo26s-plate-detect.pt) 定位车牌，区分单层与双层车牌，并预测四个角点。
- [`plate_rec_color.pth`](backend/model/plate_rec_color.pth) 在透视校正和双层拼接后识别车牌号码与颜色。预处理和推理使用项目内的[四个 OCR 模块](backend/plate_recognition)。

在「识别设置」中可检查权重、推理设备和视频编码器。文件缺失或 [SHA-256 校验值](#sha-256)不符时，程序会停止加载相应模型。更换权重前请确认来源、关键点顺序、类别、字符表和预处理方式，并用示例图片检查结果。

[Inter 和 IBM Plex Mono](frontend/src/fonts) 用于界面文字和数字。[Noto Sans SC](backend/fonts/NotoSansSC.ttf) 用于图片和视频标注，也在系统缺少中文字体时补充界面字形。字体在本机加载，来源及 OFL 许可见下方的第三方材料表。

### 获取源码

按 `?` 打开「快捷键与帮助」，选择「下载源码」，可从当前安装目录取得本版源码、模型、构建脚本、依赖清单和许可。下载不需要登录或访问外部网站。文件按[源码清单](tools/source-files.txt)选取，工作区和虚拟环境不在其中。

发布修改版时请标明改动和日期，按 AGPL 第 4 至 6 条保留声明并提供相应源码。若修改版支持用户通过计算机网络远程交互，须按第 13 条显著地向这些用户免费提供取得该版本相应源码的途径。请同步更新源码清单、界面和实际运行版本。

## English

You may use, modify and redistribute the integrated RoadLens-ALPR program under the [GNU Affero General Public License, version 3](LICENSE) (`AGPL-3.0-only`), including for commercial purposes. Preserve applicable copyright and license notices. A link to the original project above is appreciated. This notice adds no license conditions. The program comes without warranty to the extent permitted by law.

### Changes and provenance

- Updated on 2026-12-29. The original YOLOv5 project was rebuilt as a local YOLO26s plate recognition workbench with a new interface, queue, review tools, exports and launcher. This revision aligns licensing, bundles fonts and adds access to source.
- The [original MIT notice](docs/licenses/yolov5-mit.txt) remains with material previously distributed under MIT. Existing grants remain valid. Third-party rights stay with their respective holders.
- [we0091234/yolo26-plate](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5) carries [AGPL-3.0](docs/licenses/AGPL-3.0.txt). Both files in `backend/model/` match the corresponding files in `weights/` at commit `72fdaaf` byte for byte.
- `backend/plate_recognition/` contains the adapted OCR modules from the YOLO26 project used for this rebuild. Differences from the cited upstream include a package initializer, changes to network definitions and inference, and cleanup of double-row preprocessing. Only the weights were identical to that upstream snapshot. See the upstream [detector training script](https://github.com/we0091234/yolo26-plate/blob/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5/train.py) and [OCR training project](https://github.com/we0091234/crnn_plate_recognition).
- The launcher installs [Ultralytics 8.4.75](https://github.com/ultralytics/ultralytics/tree/v8.4.75) under its AGPL-3.0 option using the [Python requirements](backend/requirements.txt). File identity documents provenance. It does not establish rights to training data or other third-party material.

### Models and fonts

RoadLens-ALPR loads both models locally. The original files are in the upstream [weights directory](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5/weights).

- [`yolo26s-plate-detect.pt`](backend/model/yolo26s-plate-detect.pt) locates each plate, distinguishes single and double rows, and predicts four corner points.
- [`plate_rec_color.pth`](backend/model/plate_rec_color.pth) reads the number and classifies the plate color after perspective correction and double-row merging. The [four adapted OCR modules](backend/plate_recognition) handle preprocessing and inference.

Open **Detection settings** to check the weights, inference device and video encoder. A missing file or a [SHA-256 checksum](#sha-256) mismatch prevents the affected model from loading. Before changing the weights, check their source, keypoint order, classes, character set and preprocessing, then test the bundled samples.

[Inter and IBM Plex Mono](frontend/src/fonts) provide interface text and digits. [Noto Sans SC](backend/fonts/NotoSansSC.ttf) supplies image and video labels and covers missing Chinese glyphs in the interface. All fonts load locally. The third-party materials table below lists their sources and OFL notices.

### Getting the source

Press `?` to open help and choose **Download source**. The local installation supplies the source, models, build scripts, dependency lists and notices without an account or external website. The [source inventory](tools/source-files.txt) excludes workspaces and virtual environments.

When distributing changes, mark them with dates, preserve notices and provide Corresponding Source as required by sections 4–6. If a modified version supports remote interaction over a computer network, section 13 requires a prominent offer of free access to the Corresponding Source for that version to those users. Keep the inventory, interface and running version in sync.

## SHA-256

在项目根目录用 PowerShell 核对模型文件。

Run this command in PowerShell from the project root to verify the model files.

```powershell
$weights = @(
    '.\backend\model\yolo26s-plate-detect.pt'
    '.\backend\model\plate_rec_color.pth'
)
Get-FileHash -LiteralPath $weights -Algorithm SHA256 | Format-List Path, Hash
```

`yolo26s-plate-detect.pt`

```text
edb14a054b36d3edc6dfc06f4a9f7fe78912b28504bfb5dd261576886c3aeb0f
```

`plate_rec_color.pth`

```text
786833c12c05aaaabf62db4e1acc94a83f72891c79ad22c1809389b26d802187
```

## 字体和第三方材料 / Fonts and third-party materials

| 材料 / Material | 来源与条款 / Source and terms |
| --- | --- |
| [Noto Sans SC](https://github.com/google/fonts/tree/d50d12f162efc7bde4ce60f64b03949c56c9f317/ofl/notosanssc) | [SIL OFL 1.1](docs/licenses/noto-sans-sc.txt) · `backend/fonts/NotoSansSC.ttf` · 中文标注与界面后备字体 / Labels and UI fallback |
| [Inter](https://www.npmjs.com/package/@fontsource-variable/inter/v/6.0.0) · [IBM Plex Mono](https://www.npmjs.com/package/@fontsource/ibm-plex-mono/v/6.0.0) | Fontsource 6.0.0 · [Inter OFL](docs/licenses/inter.txt) · [Plex OFL](docs/licenses/ibm-plex-mono.txt) · `frontend/src/fonts/` |
| 前端组件 / UI components | [Vue](docs/licenses/vue.txt) · [HeroUI](docs/licenses/heroui-styles.txt) · [Tailwind CSS](docs/licenses/tailwindcss.txt) · [Lucide](docs/licenses/lucide.txt) |
| 样例与截图 / Samples and screenshots | [合成示例说明 / Synthetic example](docs/demo-image.md) · [界面图集 / Gallery](docs/screenshots.md) |

其他样例来自原项目。使用和再分发样例、截图、第三方软件与模型时须遵守各自适用的条款，并核对隐私和数据使用权限。程序许可不授予对他人车牌、影像或数据的处理权。

Other samples come from the earlier project. Observe applicable terms for samples, screenshots, third-party software and models. Verify permission before processing or sharing images and plate data. The program license grants no rights over other people's data.
