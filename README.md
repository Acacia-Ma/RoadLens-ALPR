# RoadLens-ALPR

<img align="right" src="frontend/public/mark.svg" alt="" width="56" height="56">

[![最新正式版](https://img.shields.io/github/v/release/Acacia-Ma/RoadLens-ALPR?label=release&labelColor=152937&color=087F72)](https://github.com/Acacia-Ma/RoadLens-ALPR/releases/latest)
[![GitHub Release 附件累计下载量](https://img.shields.io/github/downloads/Acacia-Ma/RoadLens-ALPR/total?label=downloads&labelColor=152937&color=2563A6)](https://github.com/Acacia-Ma/RoadLens-ALPR/releases)
[![许可证 AGPL-3.0-only](https://img.shields.io/github/license/Acacia-Ma/RoadLens-ALPR?label=license&labelColor=152937&color=53667A)](LICENSE)
[![支持 Python 3.11 至 3.13](https://img.shields.io/badge/Python-3.11%E2%80%933.13-336995?logo=python&logoColor=white&labelColor=152937)](#快速启动)

**简体中文** · [English](README_EN.md)　｜　[快速启动](#快速启动) · [功能总览](#功能总览) · [界面图集](docs/screenshots.md) · [模型来源](#模型来源) · [常见问题](#常见问题) · [许可](#许可)

RoadLens-ALPR 使用 YOLO26s 和 OCR 在本机识别图片、视频和实时相机画面中的**中国车牌**。你可以对照原图逐字复核号码，按点位统计车流，导出带车牌裁图的离线报告。

> **[下载 Windows 版 v1.8.1][windows]** · ZIP，142.6 MiB · [SHA-256 校验文件][checksum] · [最新正式版与发布说明](https://github.com/Acacia-Ma/RoadLens-ALPR/releases/latest)
>
> 安装 **64 位 Python 3.11 至 3.13**，完整解压后双击 `快捷启动.cmd`。界面已预先构建，无需安装 Node.js。

[windows]: https://github.com/Acacia-Ma/RoadLens-ALPR/releases/download/v1.8.1/RoadLens-ALPR-v1.8.1-Windows.zip
[checksum]: https://github.com/Acacia-Ma/RoadLens-ALPR/releases/download/v1.8.1/RoadLens-ALPR-v1.8.1-Windows.zip.sha256

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="rendering/workbench-dark.png">
  <img alt="RoadLens-ALPR 中文工作台，在城市快速路画面上定位两块车牌，右侧显示裁图、号码、检测分数和文字均分" src="rendering/workbench.png">
</picture>

[浅色工作台](rendering/workbench.png) · [深色工作台](rendering/workbench-dark.png) · [浅色侧栏](rendering/paper.png) · [手机布局](rendering/mobile.png) · [视频轨迹](rendering/video.png) · [英文工作台](rendering/en/workbench.png) · [全部 74 组双语截图](docs/screenshots.md)

截图来自隔离演示工作区。首屏的「城市快速路」是[内置合成素材](docs/demo-image.md)，标注框、裁图和分数来自本机模型推理。点位、时间和名单为演示数据。相机截图使用模拟视频流。

## 项目演进

早期的 [YOLOv5-Car-Detection-System](https://github.com/Acacia-Ma/YOLOv5-Car-Detection-System) 使用 YOLOv5 识别图片和视频中的车牌。RoadLens-ALPR 改用 YOLO26s 和 OCR，并将识别结果用于车流分析。你可以按点位统计过车数量，回看事件片段，再对照原图复核车牌号码。

想比较两个项目的识别效果，可以在两边运行同一段[测试视频](https://github.com/Acacia-Ma/YOLOv5-Car-Detection-System/blob/main/material/test.mp4)。

## 快速启动

1. 安装 [Windows 版 Python](https://www.python.org/downloads/windows/)，选择 **3.11、3.12 或 3.13 的 64 位安装程序**。将 [Windows 正式版][windows] 完整解压到可写目录。包内含两份模型权重、OCR 代码、字体和演示素材。
2. 双击 **`快捷启动.cmd`** 或 **`RoadLens-ALPR.cmd`**，保持启动窗口开启。首次启动会在项目内创建 `.venv` 并联网安装 Python 依赖，下载失败时自动换源重试。以后启动会复用该环境。
3. 浏览器会自动打开[本机工作台](http://127.0.0.1:5026/)。若默认端口被占用，请使用启动窗口显示的网址。打开「城市快速路」示例，选中车牌，按 `D` 放大，点击「文字均分」查看逐字分数。点击「保存示例」或提交复核后，示例才会进入任务中心。
4. 退出前先完成或取消排队中和运行中的任务，取走导出包，再双击 **`停止服务.cmd`** 或运行 `.\RoadLens-ALPR.cmd -Stop`。

通过 Git 克隆仓库或下载 **Code → Download ZIP**、**Source code** 源码包时，还需安装 **Node.js 22.12+ 和 npm**。构建和测试步骤见[开发者指南](docs/development.md)。

<details>
<summary><strong>如何校验 Windows 压缩包</strong></summary>

将 [SHA-256 校验文件][checksum] 和 ZIP 下载到同一目录，在该目录打开 PowerShell，运行以下命令。结果为 `True` 即可解压。若为 `False`，请确认两个文件的版本一致，重新下载后再次校验。

```powershell
$zip = "RoadLens-ALPR-v1.8.1-Windows.zip"
$expected = (Get-Content -LiteralPath "$zip.sha256" -TotalCount 1).Split(' ')[0]
(Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -eq $expected
```

</details>

**使用已有工作区**　先停止正在使用该目录的服务，再用 `-DataDir` 指向数据目录，或按[恢复备份](docs/operations.md#迁移与备份)将数据恢复到新目录。

<details>
<summary><strong>首次安装、自动换源和离线依赖</strong></summary>

1. 启动器会依次查找项目环境、常见的 Anaconda / Miniconda 和 Python 安装位置、PATH 及 Python 启动器。也可用 `setup.ps1 -PythonPath` 指定解释器。
2. 初次启动会在当前目录自动创建独立的 `.venv` 并安装依赖。启动器在项目内缓存下载内容，检测到 NVIDIA 设备时优先尝试 CUDA 12.6。自动模式获取不到 GPU 包时继续尝试通用版。运行时根据 PyTorch 的 CUDA 可用性选择 GPU 或 CPU。
3. Python 包从 PyPI 开始，失败后自动切换至[清华镜像](https://mirrors.tuna.tsinghua.edu.cn/help/pypi/)和阿里云镜像。CUDA 包会在 PyTorch 官方源与[上海交大镜像](https://mirror.sjtu.edu.cn/docs/pytorch-wheels)间切换。重建前端时 npm 会尝试官方源和 [npmmirror](https://npmmirror.com/)。设置只对安装子进程有效。必需依赖的所有候选源均失败时，普通启动会等待 12 秒后继续重试，间隔逐步增至 90 秒。按 Ctrl+C 可停止，恢复网络后再次双击即可。
4. 启动器会复用 Windows 正式版自带的界面或本机已构建的界面。首次推理需要加载模型，可能等待几十秒。安装完成后识别在本机执行。视频需要支持 libx264 的 FFmpeg，启动器会优先使用系统提供的版本，也会尝试安装项目内的 imageio-ffmpeg。缺少编码器时仍可使用图片和相机功能。

首次启动通常需要网络。离线安装时，请提前把与本机匹配的 Python wheel 文件放入 `wheelhouse/`。从源码运行还需备齐前端依赖或构建结果。每个项目使用独立环境，避免复制其他项目的 `.venv`。

</details>

<details>
<summary><strong>CPU、CUDA、端口、独立工作区和恢复命令</strong></summary>

使用 PowerShell 在项目根目录执行。每条命令可独立使用。

```powershell
.\快捷启动.cmd                       # 自动准备并在浏览器打开
.\快捷启动.cmd -Cpu                  # 指定 CPU 推理
.\快捷启动.cmd -Check               # 检查权重并实际识别两张图
.\停止服务.cmd                       # 空闲时停止本项目的默认工作区
.\停止服务.cmd -DataDir D:\RoadLens-ALPR-Data  # 停止指定工作区
.\快捷启动.cmd -Setup -Cuda          # 明确安装 CUDA 版依赖
.\快捷启动.cmd -Port 5030 -DataDir D:\RoadLens-ALPR-Data
.\恢复备份.cmd "D:\备份\RoadLens-ALPR-backup-a1b2c3d4.zip"   # 校验并恢复至新目录
.\start.ps1                         # 仅开启本机服务
.\start.ps1 -Build -Open             # 重装前端依赖、构建并打开页面
.\setup.ps1 -PythonPath "C:\Python313\python.exe"
```

显式指定 `-Cuda` 时优先保证对应 CUDA 依赖，无法获取会继续轮换下载。要在一轮源全部失败后返回错误，可加 `-Once`，适合无人值守检查。`-Cpu` 仅选择 CPU 推理，不会卸载已有 CUDA 包。使用多个工作区时，分别用 `-DataDir` 指定数据目录。需要固定地址时加 `-Port`，端口冲突会提示更换。切换已有工作区的端口或推理设备前，请先关闭该工作区的服务。

停止入口会核对工作区路径、端口和本次启动的服务标识。排队中、识别中、有导出任务或尚未取走的下载包时会提示原因并保留服务。请先在工作台完成处理，再次执行停止。停止服务会暂停自动收件，下次启动沿用已有开关。若旧服务无法验证身份，请从原启动窗口关闭。

</details>

## 功能总览

点击页面名称查看对应截图。在工作台按 `Ctrl+K`，输入中英文页面名称即可跳转。

[导入与任务](#新建与管理任务) · [试算与选段](#识别试算与任务调度) · [车流与剪辑](#车流分析和事件剪辑) · [复核与通行](#复核与通行记录) · [统计与导出](#数据统计与导出) · [数据与备份](#输入与数据管理)

| 页面 | 可完成的操作 |
| --- | --- |
| [识别工作台](rendering/workbench.png) | 调整结果栏宽度、收起素材栏、拖放文件、粘贴截图，查看原图、标注、遮挡及字符分数，放大、平移、全屏、复核与重新识别 |
| [实时相机](rendering/camera.png) | 浏览器授权后在本机连续识别，可切换设备、定格核对、设置点位与方向、保存快照、自动保存新号码 |
| [任务中心](rendering/queue.png) | 切换列表与网格、排序、筛选、管理队列，批量设置通行信息、下载数据集和移入回收站 |
| [自动收件](rendering/inbox.png) | 监看指定的本机收件目录，分配点位和方向，查看重复、失败和已收取的文件 |
| [批量试算](rendering/benchmark.png) | 对照标准与当前方案、筛查未检出和有差异的图片，下载汇总或明细，选中后按新方案重新识别 |
| [车牌档案](rendering/library.png) | 按车牌、文件、来源、颜色和复核状态检索记录，回到原画面，导出筛选结果 |
| [以牌查车](rendering/lookup.png) | 输入尾号、完整号码或通配符，查找相差一位的候选，按点位和时间查看原始画面与同号记录 |
| [复核中心](rendering/review.png) | 按条件连续复核、优先核对存疑项，保留模型读数、修订历史和备注，确认、修正、忽略或恢复 |
| [车辆名单](rendering/registry.png) | 新增或编辑常驻、访客、关注和其他车辆，设置有效期，导入 CSV 前预览冲突 |
| [通行记录](rendering/passages.png) | 核对进出配对与停留时长，查看当前与历史在场估计、超时和冲突，处理关注提醒 |
| [车流分析](rendering/flow.png) | 跨视频计算过线、区域停留和时段分布，按条件筛选事件，剪辑、批量打包或导出离线报告 |
| [数据统计](rendering/stats.png) | 按天查看识别趋势、号码、颜色、来源和复核比例，导出并查看同一时段的匹配档案 |
| [存储与备份](rendering/storage.png) | 检查媒体占用和文件异常，创建工作区备份，恢复或永久删除回收站中的任务 |

## 切换语言

点击顶栏的 **English** 或 **中文**，窄屏显示 **EN** 或 **中**。切换无需刷新，当前任务、已选车牌、筛选条件、缩放和配色会保留。首次打开时，浏览器首选语言为英语会显示英文，其他情况显示简体中文。手动选择会按浏览器和本机地址保存。浏览器禁用站点存储时，偏好仅在当前页面有效。

```powershell
.\RoadLens-ALPR.cmd -Lang zh
.\RoadLens-ALPR.cmd -Lang en
```

两条命令任选其一，可同时指定启动提示和打开页面的语言。服务已运行时也可打开[中文版](http://127.0.0.1:5026/?lang=zh)或[英文版](http://127.0.0.1:5026/?lang=en)。页面会读取一次语言参数，之后可随时从顶栏改回。使用 `-NoBrowser` 时，现有浏览器标签页不会被更改。

在 PowerShell 中运行 `.\RoadLens-ALPR.cmd -Help -Lang zh` 可查看中文参数说明和示例。此命令只需支持的 Python，不安装依赖，也不会启动服务。

- 菜单、帮助、快捷键、表单校验、识别提示、名单模板、CSV 表头和 HTML 报告跟随界面语言。
- 在任一语言下按 `Ctrl+K`，输入「车牌档案」或 `Plate archive`，按回车进入同一页面。也可以输入「外观设置」或 `Appearance` 打开外观面板。
- 车牌号码、用户文件名、点位、区域名、备注和复核历史保持原文。JSON、OCR 训练标签及备份保留原始数据，便于脚本和旧工作区继续使用。语言选择不会更换车牌识别模型或字符表。

## 新建与管理任务

点击 **新建识别**，拖放文件、粘贴图片或导入文件夹。用「检查重复」核对本批文件，用「历史查重」找已经处理过的内容。记录进出时可选择逐文件读取拍摄时间，并在导入前检查点位、方向和时间来源。

![任务中心网格，按状态筛选图片、视频和相机快照](rendering/task-grid.png)

- **浏览任务**　在文件名上按空格或点行尾的眼睛打开[快速预览](rendering/quick-preview.png)，方向键可跨页查看。进入工作台后用 `[` 和 `]` 切换文件。返回列表时保留排序、筛选和选择。
- **批量操作**　按住 `Shift` 勾选一段任务，处理中项目会跳过。可将选中范围扩展至全部匹配项。误移到回收站的任务可从提示中[撤销](rendering/undo.png)。
- **工作台布局**　按 `W` 进入[专注视图](rendering/focus.png)，按 `G` 收起素材栏。在[外观设置](rendering/palette.png)中调整主题、侧栏、强调色和表格密度，按 `Esc` 放弃预览。按 `?` 查看[完整快捷键](rendering/help.png)。

[空工作区入门](rendering/first-task.png) · [导入前检查](rendering/intake.png) · [任务列表](rendering/queue.png) · [队列进度](rendering/queue-running.png) · [图文操作指南](docs/interface.md)

## 识别试算与任务调度

| 想完成的操作 | 在哪里使用 |
| --- | --- |
| 先检查夜间、远景或固定机位的识别效果 | 在工作台按 `T`，或导入时点击「试算」。拖出重点区域、选择暗光增强，比较标准和当前方案的裁图、读数及耗时 |
| 比较两种方案在一批图片上的表现 | 进入「批量试算」。直接试用 6 张示例，或选择最多 50 张已处理的图片和快照。有复核参照时可查看命中、缺少和多出项 |
| 只分析一段录像 | 在「试算与选段」打开「画面速览」，点击缩略图定位。用 `I` / `O`、帧号或起止时间选段。正式任务只处理选段，保留完整原视频 |
| 复用同机位的设置 | 在试算窗口保存方案，下次可用于批量导入、重新识别、实时相机或某个自动收件目录 |
| 避免重复导入 | 在[历史查重](rendering/history-check.png)中核对同源任务。相同视频的不同选段可分别保留 |
| 先处理急件 | 在任务中心暂停或继续队列，在「处理中」将等待任务移到队首。可查看同批文件、视频处理速度和当前任务预计剩余时间 |

![单帧试算与重点区域](rendering/studio.png)

[打开本机批量试算](http://127.0.0.1:5026/#/bench) · [选段、复核参照和查重规则](docs/studio.md) · [视频画面速览](rendering/segment.png)

## 车流分析和事件剪辑

- **车流分析**　直接点击「分析示例」，或从任务中心选取最多 100 段已完成的视频。沿用各段设置、统一计数线或套用同机位录像的区域，在已有轨迹上计算过线方向和停留时长。
- **分组汇总**　按点位和出入方向、视频或全部素材汇总，支持每天、每小时和每 15 分钟的统计。点击「查看」回到对应记录，再从「原帧」检查画面。分析会提示拍摄时间缺失、同点位时段重叠和旧轨迹缺少断帧记录等情况。
- **事件剪辑**　工作台播放视频时按 `X`，用 `I` 和 `O` 选择首尾帧。默认遮挡，允许补画固定遮挡区域。批量剪辑可在事件前后留出时间并合并同一视频中的重叠片段，ZIP 中只存编号的无声 MP4。
- **报告与明细**　按当前筛选范围生成可打印的离线 HTML 报告，默认用编号代替车牌和文件名。汇总表、事件明细和片段对照表可以分别导出 CSV。**明细与对照表包含真实号码和文件名，请单独保管。**

![多视频车流分析](rendering/flow.png)

[视频工作台](rendering/video.png) · [计数线](rendering/count.png) · [区域热力图](rendering/zones.png) · [事件剪辑](rendering/clip.png) · [离线车流报告](rendering/traffic-report.png) · [查看操作步骤和统计口径](docs/flow.md) · [打开本机车流分析](http://127.0.0.1:5026/#/flow)

## 复核与通行记录

进入「复核中心」，筛选待核对的记录并开始连续复核。左侧查看来源画面和候选号，右侧核对裁图、逐字分数和模型读数。按 `Enter` 确认，`Alt+I` 忽略，`Alt+→` 跳过，`Alt+Backspace` 退回上一项。照片漏检时用 `R` 补画车牌区域或调整四角。视频支持按 `,` 和 `.` 逐帧定位，用 `S` 截取一帧独立复核。

![连续复核，逐条对照来源画面与车牌读数](rendering/session.png)

### 名单、出入与过线

- 在结果卡片点击名单图标即可登记。CSV 模板列为 `车牌号,分组,备注,有效期`，英文模板为 `Plate number,Group,Notes,Expiry`。两种表头都能导入，分组可填写常驻、访客、关注、其他，或 `Resident`、`Visitor`、`Watchlist`、`Other`。日期使用 `YYYY-MM-DD`，留空代表长期有效。可只导入首列。支持 UTF-8 和 GB18030，一次最多 1 MiB、1,000 行。已有登记默认跳过，勾选覆盖后才更新。
- 名单按完整号码匹配。关注提醒根据当前名单以及记录当日的有效期生成，包含符合条件的历史记录。已忽略项和未保存的示例不产生提醒。号码修正后重新匹配。标记处理和车牌复核分开记录。
- 同一停车场的入口和出口应使用**完全相同的点位名称**。配对要求有拍摄时间和通行方向。同号同点位按时间排序，出口匹配最近的未配对入口。连续入口、缺少一端的记录会单列。同一时刻进出冲突时停止配对并单列，核对时间和方向后重新计算。没有拍摄时间时只显示导入时间，不计算停留时长。视频使用第一帧的拍摄时间加车牌首次出现的偏移量。重新识别会生成独立任务，需要单独设置通行信息。
- 视频按同一车牌连续出现的轨迹汇总，保留候选号码、次数和最佳帧。过线计数以车牌框中心为准，每条轨迹仅计首次稳定穿越。忽略项不参与计数。无车牌车辆、遮挡、镜头移动和跟踪中断都会影响结果，不能直接用来推断道路总车流或实际停车收费。
- 相机默认只在内存中处理。开启「自动保存新号码」后连续两次读到相同号码会保存整帧，同号间隔 45 秒。切换标签页时暂停分析，离开相机页面或停止采集时释放设备。

[模拟相机画面](rendering/camera.png) · [车辆名单](rendering/registry.png) · [通行记录](rendering/passages.png) · [以牌查车](rendering/lookup.png) · [在场看板](rendering/parking.png) · [复核快捷键](docs/operations.md#连续复核)

## 数据统计与导出

「数据统计」按任务创建日期展示近 7、14 或 30 天的识别情况。切换[每日明细](rendering/daily.png)可导出只含日期和统计数字的表格。打开[对比上期](rendering/stats-compare.png)可查看前一时段的变化。选择某一天、颜色或号码可以回到匹配记录。

![数据统计中的识别趋势、车牌颜色、常见号码及来源分布](rendering/stats.png)

- 保存[框选调整](rendering/region.png)后可在详情中回看原读数与原裁图。手工定位只报告 OCR 分数。遮挡时一并覆盖历史框及忽略项。
- 要为后续训练准备数据，请在「任务中心 → 可导标注」选择完成复核的图片或快照，点击「批量导出 → 标注数据集」。数据集包含**未遮挡的完整画面和明文号码**。请在导出前逐图确认授权、漏标及忽略项。[数据格式和划分规则](docs/workflows.md#导出标注数据集)

检测阈值默认 30%，可在 5% 到 95% 之间按 1 个百分点微调。检测分数衡量定位把握，文字分数是各个识别字符输出分数的均值。高分仍可能误读。每张图片先分析全画面，小车牌增强最多追加 4 个分区。重点区域与暗光增强合用一次补扫，合计每张图最多 6 次推理。视频逐帧分析全画面，可额外补扫一次。

- 单任务可下载 JPG、无声 H.264 MP4、CSV、JSON 详情或源文件。标注使用当前复核号码并跳过忽略项。JSON 保留识别参数、权重校验值、车牌关键点、逐字分数与复核历史。
- 遮挡导出会盖住所有检测框，包含已忽略项。可以手动补充最多 50 个矩形，视频中的补充区域覆盖整段视频且位置固定。补画仅对本次单文件下载生效。**分享前请逐帧检查敏感区域，自动遮挡可能漏检。**
- 「批量导出」每次最多 100 个已完成任务。复核报告含 `report.html`、`records.csv`、`tasks.json` 和裁图，解压后可在浏览器打印。「标注图片与视频」和「遮挡」导出只含媒体，文件按任务选择顺序编号。批量遮挡包不含原文件名和车牌明细。ZIP 就绪后可在 30 分钟内下载一次，关闭提示会释放缓存。

![解压后离线打开的中文复核报告，包含裁图、原读数、复核结果及备注](rendering/recognition-report.png)

[自动收件与备份](docs/operations.md) · [试算与视频选段](docs/studio.md) · [导入、查车与标注](docs/workflows.md) · [界面图集](docs/screenshots.md)

## 模型来源

YOLO26s 检测模型和车牌 OCR 模型来自 [we0091234/yolo26-plate](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5)。模型和字体均随项目提供，无需另行下载。[模型校验与字体说明](NOTICE.md#模型与字体)

## 输入与数据管理

| 输入 | 限制 |
| --- | --- |
| 图片 | JPG、PNG、WebP、BMP，上限 25 MiB、3,600 万像素，长边最多 12,000 像素 |
| 视频 | MP4、MOV、AVI、MKV、WebM、M4V，上限 512 MiB，长边最多 4,096 像素，像素总量不超过 4,096 × 2,160。需要当前解码器支持该编码 |
| 相机 | 使用浏览器的本机视频权限。采样帧最长宽度 1,600 像素，采集不使用麦克风 |

服务仅绑定 `127.0.0.1`，采用单机共享工作区，无登录权限隔离。能访问此服务的本机用户可查看及修改整个工作区。不要将端口转发至公网。未自动导入旧账户、数据库或历史文件。

[自动收件](rendering/inbox.png)支持最多 12 个工作区内的收件目录。收件器保留原文件，可按目录去重。建议先用临时扩展名写入大文件，完成后再改为正式文件名。

默认数据目录 `var/` 包含数据库、名单、复核历史、源文件副本、示例缓存和处理结果。浏览器保存语言、主题、结果栏宽度、任务视图、表格密度、阈值、自定义识别方案和上次浏览位置等偏好，不同端口对应独立的浏览器存储。试算的预览副本在关闭窗口或闲置 15 分钟后清理。服务中断时未完任务下次从头处理。自动收件默认关闭，启用后服务重启会继续收取。

- 从任务中心移入回收站后，任务退出档案与统计。可在「存储与备份」恢复或永久删除。只有永久删除才会释放关联文件和记录。Windows 仍占用媒体时，程序稍后重试清理。导入位置的原始文件始终保留。
- 在「存储与备份」创建工作区 ZIP，双击 `恢复备份.cmd` 可校验并恢复到独立目录。**ZIP 未加密，包含原始画面、明文号码和备注。** 备份只纳入已结束的正式任务和名单。进行中任务、回收站、未保存的示例、收件目录与规则不在包内。
- 如需完整迁移，请先暂停自动收件并停止服务，完整复制数据目录，再用 `-DataDir` 指向副本。[分步操作和备份范围](docs/operations.md#迁移与备份)

## 常见问题

- **命令行提示脚本不可运行**　双击 `快捷启动.cmd`，它直接调用 Python，无需调整 PowerShell 执行策略。
- **第一次打开耗时较长**　等待依赖安装与首次推理完成。若下载中断，启动器会自动换源。若始终无法连接，可查看网络、代理与磁盘空间，或准备离线 wheel。
- **端口或目录正在使用**　查看启动窗口显示的网址。同一数据目录仅允许运行一个任务队列。升级前按 Ctrl+C 停止旧版，先备份 `var/`，然后用新版打开原数据目录。
- **GPU 不可用**　可先用 `-Cpu` 启动，检查 NVIDIA 驱动后用 `-Setup -Cuda` 安装配套依赖。首次识别后在「识别设置」查看实际推理设备。
- **视频无法处理**　确认「识别设置」显示 libx264 可用，检查视频能否完整解码以及可用磁盘空间。变帧率视频会以固定帧率输出，时间可能与原视频略有偏差。

## 许可

[RoadLens-ALPR](https://github.com/Acacia-Ma/RoadLens-ALPR) 集成程序采用 [GNU AGPL 第 3 版](LICENSE)（`AGPL-3.0-only`）。**允许个人和商业使用，允许修改与再分发。** 请遵守许可证中的源码提供、署名和通知要求。

- 本机运行无需把私人修改发布到 GitHub。分发修改版时应保留适用声明，注明修改和日期，按 AGPL 提供受其覆盖的完整作品及相应源码。
- 若修改版支持用户通过网络远程交互，应向这些用户显著提供免费取得该版本相应源码的途径。工作台按 `?` 打开「快捷键与帮助」，选择「下载源码」即可获取当前安装目录清单内的文件。部署者须确保它们与实际运行版本相符。
- 早期按 [MIT](docs/licenses/yolov5-mit.txt) 授予的权利保持有效。上游 [yolo26-plate](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5) 和推理依赖 [Ultralytics](https://www.ultralytics.com/license) 的许可、模型来源、字体及其他第三方声明见 [NOTICE.md](NOTICE.md) 和 [docs/licenses](docs/licenses)。使用数据与素材前请另行核对相关权限。

## Star History

<p align="center">
  <a href="https://www.star-history.com/#Acacia-Ma/RoadLens-ALPR&type=date&legend=top-left">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Acacia-Ma/RoadLens-ALPR&type=date&legend=top-left&theme=dark">
      <img src="https://api.star-history.com/svg?repos=Acacia-Ma/RoadLens-ALPR&type=date&legend=top-left" alt="Star History Chart" width="680">
    </picture>
  </a>
</p>
