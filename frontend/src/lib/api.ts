import { tr, localizedLabels, language } from './i18n';
import type { Box, ClipSpan, Plate, Task, Entry, Decision, TaskState } from './types';
import { pageNames } from './commandNames';
import { methods } from './profiles';

export const PRODUCT = 'RoadLens-ALPR';

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request(path: string, data?: FormData | object, method?: string, signal?: AbortSignal) {
  const multipart = data instanceof FormData;
  const headers: Record<string, string> = { 'X-RoadLens': '1', 'X-RoadLens-Language': language.value };
  if (data && !multipart) headers['Content-Type'] = 'application/json';
  let response: Response;
  try {
    response = await fetch('/api/' + path, {
      signal,
      method: method || (data ? 'POST' : 'GET'),
      headers,
      body: multipart ? data : data ? JSON.stringify(data) : undefined,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError(0, tr('无法连接本机服务。请检查启动窗口后重试。'));
  }
  if (!response.ok) {
    const info = await response.json().catch(() => null);
    throw new ApiError(response.status, info?.error || tr('服务暂时不可用，请检查本机运行状态'));
  }
  return response;
}

export async function api<T>(
  path: string,
  data?: FormData | object,
  method?: string,
  signal?: AbortSignal,
): Promise<T> {
  return (await request(path, data, method, signal)).json();
}
export function asset(task: Task | string, file: string) {
  return '/api/jobs/' + (typeof task === 'string' ? task : task.id) + '/assets/' + file;
}
export function crop(p: Plate) {
  const file = p.regionVersion
    ? 'area-' + p.idx + '-' + p.regionVersion + '.jpg'
    : 'plate-' + p.idx + '.jpg';
  return p.crop || asset(p.job, file);
}
export function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = PRODUCT + '-' + name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
export async function render(
  job: Task,
  mode: 'redacted' | 'annotated',
  regions: Box[] = [],
  clip?: ClipSpan,
) {
  const res = await request('jobs/' + job.id + '/render', { mode, regions, clip });
  const suffix = job.kind === 'video' ? '.mp4' : '.jpg';
  saveBlob(
    await res.blob(),
    (mode === 'redacted' ? tr('已遮挡-') : tr('已标注-')) +
      (clip ? tr('片段-{0}', clip.start + 1) + '-' + clip.end : job.id.slice(0, 8)) +
      suffix,
  );
}
export const label: Record<TaskState, string> = localizedLabels({
  queued: '排队中',
  running: '识别中',
  cancelling: '停止中',
  cancelled: '已取消',
  done: '已完成',
  failed: '失败',
});
export const decision: Record<Decision, string> = localizedLabels({
  pending: '待复核',
  confirmed: '已确认',
  corrected: '已修正',
  ignored: '已忽略',
});
export const titles = localizedLabels(pageNames);
export const timeSources = localizedLabels({
  exif: '照片 EXIF',
  filename: '文件名',
  manual: '手动填写',
  camera: '相机采集',
  video: '视频帧时间',
});
export const captureBasis = (job: Task) =>
  job.context?.captured == null
    ? tr('导入')
    : job.context.timeSource
      ? timeSources[job.context.timeSource]
      : tr('拍摄');
export const types = localizedLabels({ image: '图片', camera: '相机', video: '视频' });
export const plateColors: Record<string, string> = {
  蓝色: '#2664dd',
  绿色: '#0c9b6d',
  黄色: '#e6a119',
  白色: '#97a5b3',
  黑色: '#394454',
  未知: '#a3a9b0',
};
export const pending = (task: Task) => ['queued', 'running', 'cancelling'].includes(task.state);
export const percent = (value: number | null) =>
  value == null ? '—' : String((value * 100).toFixed(1)) + '%';
export const positionSource = (p: Plate) =>
  p.origin === 'manual'
    ? tr('手动补录')
    : p.origin === 'refined'
      ? tr('选区调整')
      : p.method && p.method !== 'full'
        ? tr('模型检测 · {0}', methods[p.method])
        : tr('模型检测');
export const datasetReady = (j: Task) =>
  j.kind !== 'video' &&
  j.state === 'done' &&
  !j.sample &&
  j.plates.some((p) => p.decision === 'corrected' || p.decision === 'confirmed') &&
  j.plates.every((p) => p.decision !== 'pending');
export function duration(ms = 0) {
  return ms < 1000 ? ms + ' ms' : ms < 60000 ? (ms / 1000).toFixed(2) + ' s' : stamp(ms / 1000);
}
export function stamp(seconds = 0, decimals = false) {
  const whole = Math.floor(seconds);
  const mm = String(Math.floor(whole / 60)).padStart(2, '0');
  const ss = String(whole % 60).padStart(2, '0');
  return (
    mm + ':' + ss + (decimals ? '.' + String(Math.floor((seconds - whole) * 100)).padStart(2, '0') : '')
  );
}
export function bytes(size: number) {
  for (const [unit, div] of [
    ['GB', 1024 ** 3],
    ['MB', 1024 ** 2],
    ['KB', 1024],
  ] as const) {
    if (size >= div) return (size / div).toFixed(1) + ' ' + unit;
  }
  return size + ' B';
}
export function date(time: number, full = false) {
  const d = new Date(time);
  const two = (n: number) => String(n).padStart(2, '0');
  return (
    (full ? d.getFullYear() + '-' : '') +
    two(d.getMonth() + 1) +
    '-' +
    two(d.getDate()) +
    ' ' +
    two(d.getHours()) +
    ':' +
    two(d.getMinutes()) +
    (full ? ':' + two(d.getSeconds()) : '')
  );
}
export function downloadCsv(name: string, rows: unknown[][]) {
  const quote = (value: unknown) => {
    let cell = String(value ?? '');
    if (/^\s*[=+@-]/.test(cell)) cell = "'" + cell;
    return '"' + cell.replaceAll('"', '""') + '"';
  };
  saveBlob(
    new Blob(['\ufeff', rows.map((r) => r.map(quote).join(',')).join('\r\n')], {
      type: 'text/csv;charset=utf-8',
    }),
    name + '.csv',
  );
}
export function csv(items: Entry[]) {
  const rows = [
    [
      tr('任务 ID'),
      tr('文件名'),
      tr('来源'),
      tr('任务时间'),
      tr('拍摄时间'),
      tr('点位'),
      tr('方向'),
      tr('车牌号'),
      tr('原始号码'),
      tr('颜色'),
      tr('版式'),
      tr('检测分数'),
      tr('OCR 字符均分'),
      tr('复核状态'),
      tr('备注'),
      tr('出现帧数'),
      tr('最佳帧时间（秒）'),
      tr('候选读数'),
      tr('提示'),
      tr('定位来源'),
      tr('时间依据'),
      tr('原片起始帧'),
      tr('原片结束帧'),
      tr('最佳帧在原片中的帧号'),
      tr('阈值'),
      tr('小车牌增强'),
      tr('暗光增强'),
      tr('重点区域（万分比）'),
    ],
    ...items.map(({ job: j, plate: p }) => [
      j.id,
      j.name,
      types[j.kind],
      date(j.created, true),
      j.context?.captured != null ? date(j.context.captured, true) : '',
      j.context?.station,
      j.context?.direction === 'in'
        ? tr('入口')
        : j.context?.direction === 'out'
          ? tr('出口')
          : tr('未指定'),
      p.number,
      p.original,
      tr(p.color),
      tr(p.layout),
      p.score,
      p.ocr,
      decision[p.decision],
      p.note,
      p.hits,
      p.at,
      p.variants?.map((v) => v.number + ' × ' + v.hits).join(tr('、')),
      p.reasons.map((r) => tr(r)).join(tr('、')),
      positionSource(p),
      captureBasis(j),
      j.kind === 'video' ? (j.segment?.start ?? 0) + 1 : '',
      j.kind === 'video' ? (j.segment?.end ?? j.frames) : '',
      j.kind === 'video' && p.frame != null ? (j.segment?.start ?? 0) + p.frame + 1 : '',
      j.threshold,
      j.enhanced ? tr('是') : tr('否'),
      j.plan?.light ? tr('是') : tr('否'),
      j.plan?.focus?.join(' '),
    ]),
  ];
  downloadCsv(String(Date.now()), rows);
}
export function entries(jobs: Task[]) {
  return jobs.flatMap((job) => job.plates.map((plate) => ({ job, plate })));
}
export const includesText = (text: string, needle: string) => {
  const strip = (s: string) =>
    s
      .normalize('NFKC')
      .replace(/[·.\s-]/g, '')
      .toLowerCase();
  return strip(text).includes(strip(needle));
};
export const searchJob = (job: Task, q: string) =>
  includesText(
    [
      job.name,
      job.inbox?.folder || '',
      job.context?.station || '',
      ...job.plates.flatMap((x) => [x.number, x.original, x.note]),
    ].join(' '),
    q,
  );
export function displayNumber(n: string) {
  return n.length > 2 ? n.slice(0, 2) + '·' + n.slice(2) : n || tr('未读出');
}
