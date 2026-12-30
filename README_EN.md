# RoadLens-ALPR

<img align="right" src="frontend/public/mark.svg" alt="" width="56" height="56">

[![Latest stable release](https://img.shields.io/github/v/release/Acacia-Ma/RoadLens-ALPR?label=release&labelColor=152937&color=087F72)](https://github.com/Acacia-Ma/RoadLens-ALPR/releases/latest)
[![Total GitHub release asset downloads](https://img.shields.io/github/downloads/Acacia-Ma/RoadLens-ALPR/total?label=downloads&labelColor=152937&color=2563A6)](https://github.com/Acacia-Ma/RoadLens-ALPR/releases)
[![License AGPL-3.0-only](https://img.shields.io/github/license/Acacia-Ma/RoadLens-ALPR?label=license&labelColor=152937&color=53667A)](LICENSE)
[![Python 3.11 to 3.13](https://img.shields.io/badge/Python-3.11%E2%80%933.13-336995?logo=python&logoColor=white&labelColor=152937)](#quick-start)

[简体中文](README.md) · **English**　｜　[Quick start](#quick-start) · [Features](#features) · [Screenshots](docs/screenshots.md) · [Models](#models) · [Troubleshooting](#troubleshooting) · [License](#license)

RoadLens-ALPR uses YOLO26s and OCR to read **Chinese license plates** in images, videos and live camera feeds. Processing runs on your computer. Review each character against the original image, count traffic by site and export offline reports with plate crops.

> **[Download v1.8.1 for Windows][windows]** · ZIP, 142.6 MiB · [SHA-256 checksum][checksum] · [Latest release and notes](https://github.com/Acacia-Ma/RoadLens-ALPR/releases/latest)
>
> Install **64-bit Python 3.11–3.13**, extract the entire ZIP and double-click `RoadLens-ALPR.cmd`. The prebuilt interface runs without Node.js.

[windows]: https://github.com/Acacia-Ma/RoadLens-ALPR/releases/download/v1.8.1/RoadLens-ALPR-v1.8.1-Windows.zip
[checksum]: https://github.com/Acacia-Ma/RoadLens-ALPR/releases/download/v1.8.1/RoadLens-ALPR-v1.8.1-Windows.zip.sha256

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="rendering/en/workbench-dark.png">
  <img alt="RoadLens-ALPR in English with two plates highlighted, matching crops, detection scores and OCR scores" src="rendering/en/workbench.png">
</picture>

[Light theme](rendering/en/workbench.png) · [Dark theme](rendering/en/workbench-dark.png) · [Light sidebar](rendering/en/paper.png) · [Phone layout](rendering/en/mobile.png) · [Video tracks](rendering/en/video.png) · [Chinese workbench](rendering/workbench.png) · [All 74 views in both languages](docs/screenshots.md)

These screenshots use isolated workspaces and demonstration metadata. The [Expressway sample](docs/demo-image.md) is synthetic. The local models produced the boxes, readings and scores. The camera example uses a simulated video stream.

## Project history

The earlier [YOLOv5-Car-Detection-System](https://github.com/Acacia-Ma/YOLOv5-Car-Detection-System) used YOLOv5 to detect license plates in images and videos. RoadLens-ALPR uses YOLO26s and OCR and adds traffic analysis. You can count vehicles by location, replay event clips, and check plate numbers against the original frames.

To compare recognition results, run the same [sample video](https://github.com/Acacia-Ma/YOLOv5-Car-Detection-System/blob/main/material/test.mp4) in both applications.

## Quick start

1. Install [Python for Windows](https://www.python.org/downloads/windows/). Choose the **64-bit installer for 3.11, 3.12 or 3.13**. Extract the [Windows ZIP][windows] to a writable folder. Both models, the OCR code, fonts and samples are included.
2. Double-click **`RoadLens-ALPR.cmd`** and keep the launcher window open. The first launch creates a project-local `.venv` and downloads Python dependencies, switching to mirrors if needed. Later launches reuse this environment.
3. Your browser opens the [local workbench](http://127.0.0.1:5026/). If the default port is busy, use the address in the launcher. Open **Expressway**, select a plate, press `D` to zoom in and select **OCR score** to inspect each character. A sample enters your job list when you save it or submit a review.
4. Finish or cancel queued and active jobs, download any pending exports, then run `.\RoadLens-ALPR.cmd -Stop`.

If you clone the repository or choose **Code → Download ZIP** or **Source code**, install **Node.js 22.12+ and npm** as well. See the [developer guide](docs/development.md#english) for build and test instructions.

<details>
<summary><strong>Verify the Windows ZIP</strong></summary>

Save the [SHA-256 checksum][checksum] and the ZIP in the same folder. Open PowerShell there and run the commands below. If you see `True`, the checksums match. If you see `False`, confirm that the versions match, download both files again and repeat the check before extracting the ZIP.

```powershell
$zip = "RoadLens-ALPR-v1.8.1-Windows.zip"
$expected = (Get-Content -LiteralPath "$zip.sha256" -TotalCount 1).Split(' ')[0]
(Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -eq $expected
```

</details>

**Using an existing workspace**　Stop the service using that directory first. Open your data folder with `-DataDir` or [restore a backup](#storage-and-backup) to a new directory.

<details>
<summary><strong>First-run setup, mirrors and offline installation</strong></summary>

- The launcher checks the project environment first, then common Anaconda, Miniconda and CPython locations, PATH and the Python launcher. Use `setup.ps1 -PythonPath` for a specific interpreter. Download caches stay in `.roadlens-cache/`.
- On an NVIDIA system, the default installation tries CUDA 12.6 and can fall back to a standard build. PyTorch selects an available device at runtime. Explicit `-Cuda` keeps trying CUDA packages. `-Cpu` runs inference on the CPU and leaves installed GPU packages in place.
- Python dependencies use PyPI, then the [Tsinghua mirror](https://mirrors.tuna.tsinghua.edu.cn/help/pypi/) and Aliyun. CUDA downloads try PyTorch and the [SJTU mirror](https://mirror.sjtu.edu.cn/docs/pytorch-wheels). Frontend rebuilds use the npm registry and [npmmirror](https://npmmirror.com/). The settings apply only to installer processes. If every source fails, required downloads retry after 12 seconds with increasing delays up to 90 seconds. Press `Ctrl+C` to stop. Use `-Once` to exit after one failed round.
- The launcher reuses the interface bundled with the Windows ZIP or built locally from source. First inference may take several seconds. Video encoding uses FFmpeg with libx264. If the system encoder is missing, the launcher tries to install imageio-ffmpeg locally and retries at the next launch. Images and the camera still work without the encoder.
- The first launch usually needs internet access. For offline setup, place compatible Python wheels in `wheelhouse/`. When running from source, also prepare the frontend dependencies or compiled assets in advance. Create a fresh environment for each project.

</details>

<details>
<summary><strong>Device, port, workspace and setup commands</strong></summary>

Run the commands individually from the project root. Stop a running workspace before changing its port or inference device.

```powershell
.\RoadLens-ALPR.cmd -Check -Lang en
.\RoadLens-ALPR.cmd -Cpu -Lang en
.\RoadLens-ALPR.cmd -Setup -Cuda -Lang en
.\RoadLens-ALPR.cmd -Port 5030 -DataDir "D:\RoadLens-ALPR-Data" -Lang en
.\RoadLens-ALPR.cmd -Stop -DataDir "D:\RoadLens-ALPR-Data" -Lang en
.\start.ps1 -Build -Open -Lang en
.\setup.ps1 -PythonPath "C:\Python313\python.exe" -Lang en
```

Use `-NoBrowser` to start the service without opening a tab. The stop command verifies the workspace, port and service identity before sending a request.

</details>

## Features

Select a page name to see its screenshot. In the app, press `Ctrl+K` and type the page name in English or Chinese to open it.

[Import and manage jobs](#create-and-manage-jobs) · [Compare settings](#test-settings-and-select-a-video-range) · [Traffic and clips](#traffic-analysis-and-clips) · [Review and access](#review-and-access-records) · [Statistics and exports](#statistics-and-exports) · [Storage and backup](#storage-and-backup)

| Page | What you can do |
| --- | --- |
| [Workbench](rendering/en/workbench.png) | Drop files or paste a screenshot. Zoom in on a plate, check character scores, compare the original and redacted views, or rerun recognition. |
| [Live camera](rendering/en/camera.png) | Switch cameras, freeze a frame, set the site and direction, and save snapshots manually or when a new number appears. |
| [Jobs](rendering/en/queue.png) | Switch between list and grid views, filter jobs, reorder the queue, edit access details in bulk and export labeled datasets. |
| [Auto import](rendering/en/inbox.png) | Watch local folders, assign a site and direction to each one, and check which files were imported, skipped or failed. |
| [Batch comparison](rendering/en/benchmark.png) | Compare settings across images, check missed or conflicting readings, export results and rerun selected images. |
| [Plate archive](rendering/en/library.png) | Filter by number, filename, source, plate color or review status. Open the original frame or export the matching records. |
| [Plate search](rendering/en/lookup.png) | Search by suffix, full number or wildcard. Check one-character differences and follow sightings across sites and times. |
| [Review](rendering/en/review.png) | Prioritize uncertain readings. Confirm, correct, ignore or restore them while keeping model output, notes and edit history. |
| [Vehicle registry](rendering/en/registry.png) | Manage residents, visitors and watchlists, set expiry dates and check for conflicts before importing a CSV file. |
| [Access log](rendering/en/passages.png) | Match entries and exits, check dwell times and past occupancy, and review overstays, conflicts and watchlist alerts. |
| [Traffic analysis](rendering/en/flow.png) | Compare crossings, zone visits and time periods across videos. Filter events, trim clips and export offline reports. |
| [Statistics](rendering/en/stats.png) | Explore daily trends, frequent plates, colors, sources and review rates. Open or export records for the same period. |
| [Storage & backup](rendering/en/storage.png) | Check media usage and file integrity, back up a workspace, and restore or permanently delete jobs in the trash. |

## Language

Select **English** or **中文** in the top bar. The compact control shows **EN** or **中**. Switching keeps the current job, selected plate, filters, zoom and theme. The first visit uses English when English is the browser’s primary language. Other browsers start in Simplified Chinese. Your choice is saved for this browser and local address. With site storage disabled, the selection lasts until you reload.

```powershell
.\RoadLens-ALPR.cmd -Lang en
.\RoadLens-ALPR.cmd -Lang zh
```

Choose either command to set the launcher language and the page it opens. If the service is already running on its default port, open the [English workspace](http://127.0.0.1:5026/?lang=en) or [Chinese workspace](http://127.0.0.1:5026/?lang=zh). The page consumes the language parameter once. You can switch again from the top bar. With `-NoBrowser`, existing tabs keep their language.

For the full option list and examples, run `.\RoadLens-ALPR.cmd -Help -Lang en`. It works with a supported Python installation before any packages are installed. It exits without setting up the environment or starting a service.

- The interface, help, validation messages, registry template, CSV headings and HTML reports follow the selected language.
- In either language, press `Ctrl+K`, type `Plate archive` or `车牌档案` and press Enter. To open the appearance panel, search for `Appearance` or `外观设置`.
- Plate text, user filenames, site and zone names, notes and saved reviews retain their original spelling. JSON, OCR training labels and backups keep their stored values for compatibility. Changing languages leaves the recognition model and its character set unchanged.

## Create and manage jobs

Select **New job**. Drop files, paste an image or select a folder with subfolders. **Find duplicates** checks the current batch. **Check history** looks for earlier copies in the workspace. Different ranges of one recording can be processed separately. Use **Access details** to set the site, direction and capture time. Check the per-file timestamp taken from JPEG metadata or an unambiguous filename before starting.

![Jobs in grid view with filters, source details and bulk actions](rendering/en/task-grid.png)

- **Browse** with the eye button or press Space while the filename has focus. Move through [quick previews](rendering/en/quick-preview.png) with the arrow keys or swipe on a narrow screen. Press Enter to open the workbench or Esc to close. Use `[` and `]` to move through the current filtered list. Returning preserves your selection, filters and sorting.
- **Select** a range with Shift-click. Active jobs are skipped. You can extend the selection to every matching job. The [actions menu](rendering/en/task-menu.png) includes metadata, rerun and trash actions. Use [Undo](rendering/en/undo.png) after a removal or restore the job later from **Storage & backup**.
- **Focus** with `W`, hide the sample strip with `G`, or drag the results divider. Use `/` to search the current list and `?` for [keyboard help](rendering/en/help.png).
- **Appearance** opens from the arrow beside the theme switch. Preview system, dark or light mode, turn off **Dark sidebar**, adjust the accent and choose compact tables. Press Esc to discard the preview or **Apply appearance** to keep it.

[Empty workspace](rendering/en/first-task.png) · [Import preview](rendering/en/intake.png) · [Job list](rendering/en/queue.png) · [Appearance](rendering/en/palette.png) · [Focus mode](rendering/en/focus.png)

## Test settings and select a video range

| Goal | Where to start |
| --- | --- |
| Improve readings at night or at a distance | Press `T` on a completed job or select **Test** while importing. Draw a focus region, enable **Low light** and compare crops, readings and elapsed time. |
| Compare settings on several photos | In **Batch comparison**, use **Compare samples** for six bundled images or select up to 50 completed photos and snapshots. Fully reviewed images can serve as references for missing or extra readings. |
| Process part of a recording | In **Test & trim**, use **Overview** to seek by thumbnail. Set the start and end using `I` and `O`, frame numbers or **Select by time**. |
| Reuse settings | Save a preset in the browser for imports, reruns, the camera or an auto import folder. |
| Prioritize urgent jobs | Use **Pause queue**, **Resume queue** and **Run next** in **Jobs**. The current job continues before the next waiting job starts. |

![Single-frame comparison of the baseline and current settings with a focus region](rendering/en/studio.png)

The default threshold is 30%. Adjust it between 5% and 95% in one-point steps. **Small plates** adds up to four overlapping tiles to the full image. A focus region and low-light enhancement share one additional pass. Video uses the full frame with up to one extra pass. Detection scores reflect localization. The OCR score averages character scores. Even a high score can be wrong.

The comparison summary CSV omits numbers and filenames. Detailed files contain identifying data. The selected interval controls processing, playback and rendered exports. **Jobs and backups retain the full source recording.**

[Batch comparison](rendering/en/benchmark.png) · [Video overview](rendering/en/segment.png) · [Time selection](rendering/en/segment-time.png) · [Queue progress](rendering/en/queue-running.png)

## Traffic analysis and clips

Use **Traffic analysis → Analyze sample** to try an unsaved recording. Choose up to 100 completed recordings from **Jobs**. The browser reads stored tracks one recording at a time. Choose each video’s own rules, a shared line or a saved set of zones and lines. These comparisons leave saved settings intact.

- **Count** (`C`) lets you drag a horizontal or vertical counting line. Each non-ignored track counts once at its first stable crossing. Select a row to jump to the crossing frame.
- **Zones** (`Z`) supports six polygons per video with 3–12 vertices each. The heatmap uses plate centers. A visit starts with two consecutive observations and can span one missing frame. Newer tracks exclude interpolated privacy masks from analysis. Older videos may need a rerun.
- **Grouped summary** compares sites and directions, individual videos or all recordings by day, hour or 15-minute intervals. Event time is based on the first frame in local time. Missing times are shown separately. Overlapping recordings can count a vehicle twice.
- **Trim clip** (`X`) opens the clip editor. Set inclusive boundaries with `I` and `O`. Apply padding and merge overlapping clips from the same source. Batch ZIPs contain numbered, silent MP4s. The separate event and index CSV files contain original numbers and filenames.

![Traffic analysis across three videos with hourly distribution, per-video counts and event details](rendering/en/flow.png)

The [offline traffic report](rendering/en/traffic-report.png) uses aliases for plates and filenames by default. Times, sites and zone names remain visible. Camera movement, occlusion and missed detections can change counts. The figures describe visible plate tracks. Check the original recording before drawing conclusions about traffic or parking.

[Video workbench](rendering/en/video.png) · [Counting line](rendering/en/count.png) · [Zone heatmap](rendering/en/zones.png) · [Grouping](rendering/en/flow-groups.png) · [Clip editor](rendering/en/clip.png)

## Review and access records

In **Review**, filter pending readings and start a review session. Compare the original image with the crop, inspect character scores and choose a video candidate or correct the reading. Press Enter to confirm, `Alt+I` to ignore, `Alt+Right` to skip, `Alt+Backspace` to undo your last decision or `Alt+R` to reset the input. If another window saved changes first, refresh the record before submitting.

![Review session showing the original frame, plate crop, candidate readings and editable number](rendering/en/session.png)

- **Edit region** (`R`) lets you mark a missed plate on a photo or refine its four corners. Save after checking the OCR preview. You can revisit previous readings and crops. Redaction covers previous and revised positions.
- **Capture frame** (`S`) saves a video frame as an independent image job or downloads the unredacted JPG. Use comma and period to step through frames. Set the capture time, site and direction for a derived image to count as an access event.
- **Plate search** finds exact numbers, fragments, wildcard patterns and candidates within a single character edit. Filter a plate’s timeline and export matching records as CSV.
- **Live camera** asks for video access when you select **Start camera**. Use **Freeze** to inspect a completed frame. Saving is off by default. **Auto-save new plates** saves the whole frame after two consecutive matching readings, with a 45-second cooldown per number. Switching tabs pauses recognition. Leaving the camera page releases the device.

### Vehicle registry

Use **Vehicle registry → Import → Download template**. This is an example of the English format.

```csv
Plate number,Group,Notes,Expiry
沪A00001,Resident,Space B16,
浙A00002,Visitor,Delivery,2030-01-31
```

The group values are `Resident`, `Visitor`, `Watchlist` and `Other`. Both languages accept the Chinese header `车牌号,分组,备注,有效期` and groups `常驻`, `访客`, `关注` and `其他`. Leave the inclusive expiry date blank for an indefinite entry. You can also import a plate-only list. Preview changes before overwriting existing entries. The limit is 1,000 rows and 1 MiB per UTF-8 or GB18030 file.

**Access log** pairs each exit with the nearest unmatched entry for the same plate and site. Use identical site names and specify the capture time and direction. Missing capture times use the import date for display only. Conflicting directions at the same time interrupt pairing. **Occupancy** estimates which vehicles were present at a selected time. Check repeated entries, missing exits and time conflicts. Watchlist acknowledgements and recognition reviews are tracked separately.

[Camera simulation](rendering/en/camera.png) · [Vehicle registry](rendering/en/registry.png) · [Access log](rendering/en/passages.png) · [Plate search](rendering/en/lookup.png) · [Occupancy](rendering/en/parking.png)

## Statistics and exports

Use **Statistics** for the last 7, 14 or 30 days by job creation date. Turn on **vs. previous period** to compare adjacent intervals. Pick a day, color or plate to inspect the matching records. **Daily table** exports dates and totals without plate numbers.

![Statistics with recognition activity, plate colors, frequent plates and job sources](rendering/en/stats.png)

- **Single job** exports include JPG, silent H.264 MP4, CSV, JSON and the original file. Annotations use the latest number and omit ignored readings.
- **Batch export** accepts up to 100 completed jobs. Choose **Review report**, extract the ZIP and open `report.html` beside its `crops/` folder. The report works offline and includes `records.csv` and `tasks.json`. The download is available once for 30 minutes after completion. Dismissing it releases the file.
- **Redaction** covers detected boxes including ignored plates. Draw up to 50 extra rectangles for a single export. On video they stay fixed for the selected interval. Batch redaction uses automatic boxes only. **Check every frame before sharing. Missed detections may expose plates.**
- **Jobs → Dataset ready → Batch export → Labeled dataset** exports reviewed images and snapshots, YOLO Pose corner labels, OCR crops, text and JSON. Related plates, identical images and frames of the same video stay in one split. A single group yields training data only. The dataset contains **unmasked images and original plate numbers**. Confirm authorization and check for missing labels and duplicates before use.

![The offline recognition report with thumbnails, plate crops, scores and review decisions](rendering/en/recognition-report.png)

[Daily table](rendering/en/daily.png) · [Previous period](rendering/en/stats-compare.png) · [Dataset options](rendering/en/dataset.png) · [All screenshots](docs/screenshots.md)

## Storage and backup

RoadLens-ALPR listens on `127.0.0.1`. Browsers that can reach the service share the workspace and can edit its contents without authentication. Keep the port private. The default `var/` folder contains the database, original media copies, results and model cache. Browser preferences such as language, theme and presets are stored separately for each address. Incomplete jobs restart from the beginning. Legacy account data is excluded.

- **Auto import** watches up to 12 folders under the workspace’s `inbox/` directory. Assign a site and direction to each folder. The service checks for stable files every five seconds and preserves originals. It can skip identical content per folder. Write large files with a temporary extension and rename them when complete. Auto import starts disabled. Once enabled, it continues after you close the browser and resumes on service restart.
- **Storage & backup** lets you restore trashed jobs or permanently remove them. **Check media files** checks presence and file size. **Verify file contents** compares recorded SHA-256 hashes for originals, previews, crops and tracks. Older files without checksums are listed separately.
- **Create backup ZIP** saves finished, failed and cancelled jobs with their source files, results, review history, analysis settings and registry. Active jobs, unsaved samples, trash, input folders and import rules are excluded. **Backups contain unencrypted originals, plate numbers and notes.** Store them privately and restore only trusted archives.

### Restore a workspace

Run `.\RoadLens-ALPR.cmd -Restore -Lang en` and drag a backup into the prompt, or use the first command below with a destination that does not exist yet. The launcher checks the manifest, file digests and data relationships. It opens a separate workspace under `var-restored/` unless you supply a destination. The second command opens that restored folder again.

```powershell
.\RoadLens-ALPR.cmd -Restore "D:\Backups\RoadLens-ALPR-backup-a1b2c3d4.zip" -DataDir "D:\RoadLens-ALPR-Recovered" -Lang en
.\RoadLens-ALPR.cmd -DataDir "D:\RoadLens-ALPR-Recovered" -Lang en
```

To move the entire workspace, pause auto import, stop the service and copy the full data folder. Start the project with `-DataDir` pointing to the copy.

[Auto import](rendering/en/inbox.png) · [Storage and trash](rendering/en/storage.png) · [Media verification](rendering/en/audit.png)

## Models

The YOLO26s detector and plate OCR model come from [we0091234/yolo26-plate](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5). Both models and all required fonts are included. [Model checksums and fonts](NOTICE.md#models-and-fonts)

## Input limits

| Input | Supported data |
| --- | --- |
| Images | JPEG, PNG, BMP or WebP up to 25 MiB, 36 megapixels and 12,000 pixels per side |
| Video | Decodable MP4, MOV, AVI, MKV, WebM or M4V up to 512 MiB, 4,096 pixels per side and 4,096 × 2,160 pixels overall |
| Camera | Browser video permission, sampled frames up to 1,600 pixels wide, no microphone access |

Video previews and rendered exports use constant-frame-rate H.264 MP4 without audio. Timing may differ slightly on variable-frame-rate sources. Check **Detection settings** for the actual inference device, model checks and encoder availability.

## Troubleshooting

- **PowerShell blocks a script.** Double-click `RoadLens-ALPR.cmd` or run `.\RoadLens-ALPR.cmd -Lang en` in the project folder. There is no need to change the execution policy.
- **The first run keeps retrying.** Check network access, proxy settings and free disk space. Use `-Once` to inspect one round of download errors. Restart after connectivity returns or supply compatible wheels in `wheelhouse/`.
- **The browser shows the previous version.** Stop the service for that workspace, back up its data folder and launch the new version with `-DataDir` pointing to the same folder. Use the address printed in the new launcher window.
- **The GPU is unavailable.** Start with `-Cpu`. For CUDA, check the NVIDIA driver, run `.\RoadLens-ALPR.cmd -Setup -Cuda` and check the device in **Detection settings** after the first inference.
- **A recording will not process.** Check that the entire source decodes, that libx264 is available in **Detection settings** and that there is enough disk space for the output.

## License

The integrated [RoadLens-ALPR application](https://github.com/Acacia-Ma/RoadLens-ALPR) uses the [GNU Affero General Public License, version 3](LICENSE) (`AGPL-3.0-only`). **Personal and commercial use, modification and redistribution are permitted** subject to the license, including its source and notice requirements.

- Local use does not require publishing private edits on GitHub. When distributing a modified version, retain applicable notices, identify and date changes, and provide the covered work as a whole and its Corresponding Source under the AGPL.
- If your modified version supports remote interaction over a network, prominently offer those users free access to its Corresponding Source. Press `?` in the workbench and choose **Download source** to get the files listed for the local installation. Operators must keep these files in sync with what is running.
- Earlier grants under the [MIT license](docs/licenses/yolov5-mit.txt) remain valid. For [yolo26-plate](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5), [Ultralytics](https://www.ultralytics.com/license), model provenance, fonts and other third-party terms, see [NOTICE.md](NOTICE.md) and [docs/licenses](docs/licenses). Verify permission to use the data and media separately.

## Star History

<p align="center">
  <a href="https://www.star-history.com/#Acacia-Ma/RoadLens-ALPR&type=date&legend=top-left">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Acacia-Ma/RoadLens-ALPR&type=date&legend=top-left&theme=dark">
      <img src="https://api.star-history.com/svg?repos=Acacia-Ma/RoadLens-ALPR&type=date&legend=top-left" alt="Star History Chart" width="680">
    </picture>
  </a>
</p>
