# RoadLens-ALPR

[简体中文](README.md) · **English** · [GitHub](https://github.com/Acacia-Ma/RoadLens-ALPR)　｜　[Quick start](#quick-start) · [Screenshots](docs/screenshots.md) · [Models](#models) · [Development](#development) · [Source tree](#source-tree) · [License](#license)

**Automatic license plate recognition for Chinese plates** · Windows · YOLO26s + OCR · v1.8.1 · [AGPL-3.0](LICENSE)

RoadLens-ALPR reads plates in photos, recordings and live camera frames on your computer. Select a reading to see its crop and character scores, or compare frames when a video yields conflicting readings. Search reviewed records by plate or site, count traffic and export an offline report with the original crops.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="rendering/en/workbench-dark.png">
  <img alt="RoadLens-ALPR in English with two plates highlighted, matching crops, detection scores and OCR scores" src="rendering/en/workbench.png">
</picture>

[Light theme](rendering/en/workbench.png) · [Dark theme](rendering/en/workbench-dark.png) · [Light sidebar](rendering/en/paper.png) · [Phone layout](rendering/en/mobile.png) · [Video tracks](rendering/en/video.png) · [Chinese workbench](rendering/workbench.png) · [All 74 views in both languages](docs/screenshots.md)

These screenshots use isolated workspaces and demonstration metadata. The [Expressway sample](docs/demo-image.md) is synthetic. The local models produced the boxes, readings and scores. The camera example uses a simulated video stream.

## Quick start

Clone the [GitHub repository](https://github.com/Acacia-Ma/RoadLens-ALPR) or download its source into a writable folder. On Windows, install **64-bit Python 3.11–3.13**, **Node.js 22.12+ and npm**. **Both model weights, OCR code, fonts and samples are included.** First run installs software dependencies. You do not need to download models or install fonts separately.

1. Double-click **`RoadLens-ALPR.cmd`**. To open in English regardless of browser settings, run `.\RoadLens-ALPR.cmd -Lang en` from PowerShell in the project folder.
2. Keep the launcher window open. On first run it creates a project-local `.venv`, installs Python and frontend dependencies, builds the interface and opens your browser. Failed downloads retry using mirrors. Later launches reuse the project environment. The default address is [127.0.0.1:5026](http://127.0.0.1:5026/). If that port is busy, use the address in the launcher.
3. Open **Expressway**. Select a plate, press `D` to zoom in, then select **OCR score** to inspect individual characters. Samples only enter your job list when you save them or submit a review.
4. Download pending exports, then run `.\RoadLens-ALPR.cmd -Stop`. Finish or cancel any active jobs and transfers first.

**Using an existing workspace**　Stop the service using that directory first. Open your data folder with `-DataDir` or [restore a backup](#storage-and-backup) to a new directory.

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

<details>
<summary><strong>First-run setup, mirrors and offline installation</strong></summary>

- The launcher checks the project environment first, then common Anaconda, Miniconda and CPython locations, PATH and the Python launcher. Use `setup.ps1 -PythonPath` for a specific interpreter. Download caches stay in `.roadlens-cache/`.
- On an NVIDIA system, the default installation tries CUDA 12.6 and can fall back to a standard build. PyTorch selects an available device at runtime. Explicit `-Cuda` keeps trying CUDA packages. `-Cpu` runs inference on the CPU and leaves installed GPU packages in place.
- Python dependencies use PyPI, then the [Tsinghua mirror](https://mirrors.tuna.tsinghua.edu.cn/help/pypi/) and Aliyun. CUDA downloads try PyTorch and the [SJTU mirror](https://mirror.sjtu.edu.cn/docs/pytorch-wheels). Frontend rebuilds use the npm registry and [npmmirror](https://npmmirror.com/). The settings apply only to installer processes. If every source fails, required downloads retry after 12 seconds with increasing delays up to 90 seconds. Press `Ctrl+C` to stop. Use `-Once` to exit after one failed round.
- The launcher reuses the locally built interface on subsequent launches. First inference may take several seconds. Video encoding uses FFmpeg with libx264. If the system encoder is missing, the launcher tries to install imageio-ffmpeg locally and retries at the next launch. Images and the camera still work without the encoder.
- The first launch usually needs internet access. For offline setup, prepare the frontend dependencies or compiled assets in advance and place compatible Python wheels in `wheelhouse/`. Create a fresh environment for each project.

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

The [YOLO26s detector](backend/model/yolo26s-plate-detect.pt) and [OCR weights](backend/model/plate_rec_color.pth) match the files from [we0091234/yolo26-plate at commit 72fdaaf](https://github.com/we0091234/yolo26-plate/tree/72fdaaf8b6b16115fa697f4c7f1bb101a34ae0c5/weights) byte for byte. The [four OCR modules](backend/plate_recognition) are adapted. See [NOTICE.md](NOTICE.md) for details. RoadLens-ALPR checks both local weights before loading them. A missing or incorrect file stops model loading.

| File | Role | SHA-256 |
| --- | --- | --- |
| `yolo26s-plate-detect.pt` | Plate detector, four keypoints and single/double row classification | `edb14a054b36d3edc6dfc06f4a9f7fe78912b28504bfb5dd261576886c3aeb0f` |
| `plate_rec_color.pth` | Number recognition and color classification after rectification | `786833c12c05aaaabf62db4e1acc94a83f72891c79ad22c1809389b26d802187` |

### Bundled fonts

[Inter and IBM Plex Mono](frontend/src/fonts) provide UI text and digits. [Noto Sans SC](backend/fonts/NotoSansSC.ttf) supplies labels on exported images and videos, and covers Chinese characters when system fonts are missing. All three ship with the source and their [OFL notices](NOTICE.md). The interface loads fonts locally.

## Input limits

| Input | Supported data |
| --- | --- |
| Images | JPEG, PNG, BMP or WebP up to 25 MiB, 36 megapixels and 12,000 pixels per side |
| Video | Decodable MP4, MOV, AVI, MKV, WebM or M4V up to 512 MiB, 4,096 pixels per side and 4,096 × 2,160 pixels overall |
| Camera | Browser video permission, sampled frames up to 1,600 pixels wide, no microphone access |

Video previews and rendered exports use constant-frame-rate H.264 MP4 without audio. Timing may differ slightly on variable-frame-rate sources. Check **Detection settings** for the actual inference device, model checks and encoder availability.

## Development

Regression checks cover the backend, browser workflows, CPU and CUDA inference, both languages and release contents. They run in isolated workspaces with a simulated camera. See the [verification log](docs/verification.md).

The frontend uses Vue 3, TypeScript, Vite, Tailwind CSS 4 and selected [HeroUI styles](https://github.com/heroui-inc/heroui/blob/v3/packages/styles/README.md). Vue manages interaction. The build uses Node.js 22.12+ and serves compiled assets and fonts locally. The development server on port 8080 proxies `/api` to port 5026. The backend uses Flask, Waitress, SQLite, PyTorch and OpenCV.

Wrap new interface strings in `tr()` and add their translations to [locales/en.json](locales/en.json). The full English dictionary loads on demand. The build creates a small bilingual search index from [page and action names](frontend/src/lib/commandNames.ts). The launcher and reporting service use the same catalog. Rebuild the frontend and restart the service after a catalog change. See [language tests](frontend/tests/i18n.spec.ts) and [verification notes in Chinese](docs/verification.md).

```powershell
.\.venv\Scripts\python.exe tools\check.py
.\.venv\Scripts\python.exe -m unittest discover -s backend -v
Push-Location frontend
npm.cmd ci
npm.cmd run build
npm.cmd test
Pop-Location
```

Pass `--compare "D:\Models\plate-source"` to `tools\check.py` to compare the weights and OCR code. Replace the example path with the source folder containing `backend/model/` and `backend/plate_recognition/`. On Windows the Playwright suite uses Edge, a temporary workspace and simulated media. Set `$env:TEST_DEVICE = "cuda:0"` before running tests for GPU coverage.

## Source tree

The repository contains the current source, models, samples, tests, guides and screenshots. The local `var/` folder holds job data, original media and plate readings. Store backups outside the repository to keep these records private.

To prepare a clean source copy, run `python -B tools/package.py --github` in the project root. The [packaging tool](tools/package.py) copies the listed files into `artifacts/github/RoadLens-ALPR/` and leaves any existing copy untouched. The export excludes Git history, environments, dependency caches, compiled assets and workspace data. Review the [license and third-party terms](#license) before distribution.

- When adding or removing public files, review the [packaging rules](tools/package.py), run `python -B tools/package.py --refresh-sources` and review the [public inventory](tools/source-files.txt). The workbench also uses this list for source downloads. Keep private files, credentials and workspace data outside the listed files.
- Use Git to push the complete source tree. The detector weighs about 61.16 MiB, above [GitHub's browser upload limit](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github) and below its regular Git file limit. Use `git ls-files backend/model backend/fonts frontend/src/fonts` to confirm Git tracks the models and fonts.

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
