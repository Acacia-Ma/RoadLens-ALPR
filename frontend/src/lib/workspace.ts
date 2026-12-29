import { readPreference, savePreference } from './preferences';
import { tr } from './i18n';
import { computed, reactive, watch, ref } from 'vue';
import { ask } from './confirmation';
import type {
  Task,
  Page,
  System,
  Schedule,
  Segment,
  Plan,
  Profile,
  Dialog,
  ClipPreview,
  Engine,
  Plate,
  Change,
  Mode,
  Member,
  Capture,
  Bundle,
} from './types';
import type { FileSlot } from './intake';
import { api, entries, pending, titles } from './api';

export interface TrashEntry {
  id: string;
  token: string;
}
export interface Notice {
  id: number;
  text: string;
  error: boolean;
  undo?: TrashEntry[];
}
export interface TaskListState {
  ids: string[];
  opened: string;
  current: string;
  page: number;
  scroll: number;
  selected: string[];
  search: string;
  tab: string;
  source: string;
  sort: string;
  batch: string;
}
const read = (k: string) => readPreference('lens.' + k);
const storedThreshold = Number(read('threshold'));
const chosenTheme = read('theme');
type Appearance = 'light' | 'dark' | 'system';
export type LightAccent = 'teal' | 'blue' | 'amber';
export type AppearanceOptions = {
  theme: Appearance;
  dense: boolean;
  lightAccent: LightAccent;
  inkNav: boolean;
};
export const defaultAppearance: AppearanceOptions = {
  theme: 'light',
  dense: false,
  lightAccent: 'teal',
  inkNav: true,
};
const savedAccent = read('lightAccent');
const accent: LightAccent =
  savedAccent === 'blue' || savedAccent === 'amber' ? savedAccent : defaultAppearance.lightAccent;
const preference: Appearance =
  chosenTheme === 'system' || chosenTheme === 'dark' ? chosenTheme : 'light';
const colorScheme = window.matchMedia('(prefers-color-scheme: dark)');
const systemDark = ref(colorScheme.matches);
colorScheme.addEventListener('change', (e) => (systemDark.value = e.matches));
export const ui = reactive({
  page: 'desk' as Page,
  dialog: '' as Dialog,
  tuning: false,
  studioIndex: 0,
  schedule: { active: [], paused: false, held: null } as Schedule,
  scheduling: false,
  sidebar: false,
  focusDesk: false,
  collapsed: read('compact') === '1',
  theme: preference as Appearance,
  lightAccent: accent as LightAccent,
  inkNav: read('inkNav') !== '0',
  dense: read('dense') === '1',
  threshold: storedThreshold >= 5 && storedThreshold <= 95 ? storedThreshold : 30,
  mode: 'annotated' as Mode,
  online: true,
  booted: false,
  system: null as System | null,
  jobs: [] as Task[],
  registry: [] as Member[],
  memberNumber: '',
  visitNumber: '',
  lookup: { query: '', exact: false },
  bundle: null as Bundle | null,
  clipIndex: null as { id: string; rows: unknown[][] } | null,
  scope: [] as Task[],
  revision: -1,
  current: null as Task | null,
  selection: -1,
  reviewSet: [] as { job: string; idx: number; version: number }[],
  snapshotFrame: 0,
  excerpt: null as ClipPreview | null,
  flowSelection: null as string[] | null,
  benchSelection: null as string[] | null,
  benchProfile: { threshold: 25, enhanced: true, plan: {} } as Profile,
  importProfile: null as Profile | null,
  sampleOrigin: null as null | { page: Page; slug: string },
  initialFrame: -1,
  route: '',
  desk: read('desk') || 'example/avenue',
  loading: false,
  movingToTrash: false,
  target: null as Task | null,
  editPlate: null as Plate | null,
  queue: [] as FileSlot[],
  uploading: false,
  // Only ids and view settings travel with a queue preview. Task data stays live.
  taskList: null as TaskListState | null,
  peekList: null as TaskListState | null,
  statDays: 7,
  statCompare: false,
  statDetail: false,
  statDay: undefined as number | undefined,
  statsScope: null as {
    from: number;
    until: number;
    label: string;
    number: string;
    color: string;
    source?: Task['kind'];
  } | null,
  messages: [] as Notice[],
});
export const appearancePreview = ref<AppearanceOptions | null>(null);
export const displayedAppearance = computed<AppearanceOptions>(
  () =>
    appearancePreview.value ?? {
      theme: ui.theme,
      dense: ui.dense,
      lightAccent: ui.lightAccent,
      inkNav: ui.inkNav,
    },
);
const activeTheme = computed(() => displayedAppearance.value.theme);
export const dark = computed(
  () => activeTheme.value === 'dark' || (activeTheme.value === 'system' && systemDark.value),
);
export function toggleTheme() {
  ui.theme = dark.value ? 'light' : 'dark';
}
watch(
  displayedAppearance,
  ({ dense, lightAccent, inkNav }) => {
    const root = document.documentElement;
    root.classList.toggle('dense-tables', dense);
    root.dataset.accent = lightAccent;
    root.dataset.navigation = inkNav ? 'ink' : 'paper';
  },
  { immediate: true },
);
watch(
  () => ui.inkNav,
  (value) => savePreference('lens.inkNav', value ? '1' : '0'),
);
watch(
  () => ui.lightAccent,
  (value) => savePreference('lens.lightAccent', value),
);
watch(
  () => ui.dense,
  (value) => savePreference('lens.dense', value ? '1' : '0'),
);
watch(
  () => ui.theme,
  (value) => savePreference('lens.theme', value),
);
watch(
  dark,
  (isDark) => {
    const theme = isDark ? 'dark' : 'light';
    document.documentElement.dataset.theme = theme;
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', theme === 'dark' ? '#151618' : '#eef3f7');
  },
  { immediate: true },
);
watch(
  () => ui.threshold,
  (v) => savePreference('lens.threshold', String(v)),
);
watch(
  () => ui.collapsed,
  (v) => savePreference('lens.compact', v ? '1' : '0'),
);

export const archive = computed(() => entries(ui.jobs));
export const memberIndex = computed(() => new Map(ui.registry.map((m) => [m.number, m])));
export const stations = computed(() =>
  Array.from(new Set(ui.jobs.map((t) => t.context?.station).filter((s): s is string => !!s))).sort(),
);
export const pendingReview = computed(() => archive.value.filter((e) => e.plate.decision === 'pending'));
export const running = computed(() => ui.jobs.filter(pending));
export const engine = computed(() => ui.system?.engine);

let seq = 0;
export function notify(message: unknown, error = false, undo?: TrashEntry[]) {
  const id = ++seq;
  const text = message instanceof Error ? message.message : String(message);
  // Keep pending actions and errors accessible when several operations finish together.
  const history = ui.messages.filter((item) => item.undo || item.error);
  ui.messages = [...history.slice(-2), { id, text, error, undo }];
}
export function dismissNotice(id: number) {
  ui.messages = ui.messages.filter((m) => m.id !== id);
}
export function forgetUndo(entries: TrashEntry[]) {
  const tokens = new Set(entries.map((e) => e.token));
  ui.messages = ui.messages.filter((m) => !m.undo?.some((e) => tokens.has(e.token)));
}
export async function undoTrash(entries: TrashEntry[]) {
  forgetUndo(entries);
  try {
    const result = await api<{ restored: number }>('trash/restore', { entries });
    notify(tr('已恢复 {0} 个任务', result.restored));
  } catch (e) {
    warn(e);
  } finally {
    await refresh().catch(warn);
  }
}
export const warn = (e: unknown) => notify(e, true);
export function modal(kind: Dialog, task: Task | null = ui.current, plate: Plate | null = null) {
  ui.tuning = false;
  ui.studioIndex = task?.segment?.start || 0;
  ui.sidebar = false;
  ui.dialog = kind;
  ui.target = task;
  ui.editPlate = plate;
}
export function editMember(number = '') {
  ui.memberNumber = number;
  modal('member');
}
export function showVehicle(query = '', exact = true) {
  ui.lookup = { query, exact };
  navigate('lookup');
}
export function showVisits(number = '') {
  ui.visitNumber = number;
  navigate('visits');
}
export function batchDialog(kind: 'capture' | 'batch', tasks: Task[]) {
  if (!tasks.length) return;
  ui.scope = tasks;
  modal(kind, tasks[0]);
}
export function openClip(task: Task, selection: ClipPreview) {
  ui.excerpt = selection;
  modal('clip', task);
}
export function analyzeVideos(tasks: Task[]) {
  ui.flowSelection = tasks.map((t) => t.id);
  navigate('flow');
}
export function comparePhotos(tasks: Task[]) {
  ui.benchSelection = tasks.map((t) => t.id);
  navigate('bench');
}
export function closeDialog() {
  ui.tuning = false;
  if (ui.dialog === 'clip') ui.excerpt = null;
  if (ui.dialog === 'session') ui.reviewSet = [];
  if (ui.dialog === 'peek') ui.peekList = null;
  ui.dialog = '';
}
export function navigate(page: Page, target?: string, idx = -1) {
  ui.sidebar = false;
  closeDialog();
  const path = page === 'desk' ? 'desk/' + (target || ui.desk) : page;
  const hash = '#/' + path + (idx >= 0 ? '?p=' + idx : '');
  if (location.hash === hash) onRoute();
  else location.hash = hash;
}
export function openJob(task: Task | string, idx = -1) {
  const id = typeof task === 'string' ? task : task.id;
  navigate('desk', 'task/' + id, idx);
}
export function returnToVideo(source: NonNullable<Task['frameSource']>) {
  const path =
    source.sample && !ui.jobs.some((j) => j.id === source.job)
      ? 'example/' + source.sample
      : 'task/' + source.job;
  navigate('desk', path + '?f=' + source.frame);
}
export function openDemo(slug: string) {
  navigate('desk', 'example/' + slug);
}
export function filterLibrary(scope: NonNullable<typeof ui.statsScope>) {
  ui.statsScope = scope;
  navigate('library');
}

let ticket = 0;
async function onRoute(initial = false) {
  const [path, query] = location.hash.replace(/^#\/?/, '').split('?');
  const [key, ...parts] = path.split('/');
  const page = Object.hasOwn(titles, key) ? (key as Page) : 'desk';
  if (!initial) {
    closeDialog();
    ui.sidebar = false;
  }
  if (page !== 'queue' && page !== 'desk') ui.taskList = null;
  if (page !== 'desk' || parts[0] !== 'example' || parts[1] !== ui.sampleOrigin?.slug)
    ui.sampleOrigin = null;
  ui.page = page;
  window.scrollTo({ top: 0 });
  const token = ++ticket;
  if (page !== 'desk') {
    ui.focusDesk = false;
    ui.loading = false;
    ui.mode = 'annotated';
    return;
  }
  const next = parts.length ? parts.join('/') : ui.desk;
  const [source, id] = next.split('/');
  if (!id || !['task', 'example'].includes(source)) {
    openDemo('avenue');
    return;
  }
  if (source === 'task' && ui.taskList?.ids.includes(id)) ui.taskList.current = id;
  else ui.taskList = null;
  ui.route = next;
  ui.current = null;
  if (ui.mode !== 'redacted') ui.mode = 'annotated';
  ui.loading = true;
  const params = new URLSearchParams(query);
  const p = params.get('p');
  const frame = Number(params.get('f') ?? -1);
  ui.initialFrame = Number.isSafeInteger(frame) ? frame : -1;
  ui.selection = p === null ? -1 : Number(p);
  try {
    const data =
      source === 'example' ? await api<Task>('examples/' + id, {}) : await api<Task>('jobs/' + id);
    if (ticket !== token) return;
    ui.current = data;
    ui.desk = next;
    savePreference('lens.desk', next);
    if (source === 'task' && !ui.jobs.some((j) => j.id === id)) void refresh().catch(warn);
  } catch (e) {
    if (ticket !== token) return;
    warn(e);
    if (next !== 'example/avenue') openDemo('avenue');
  } finally {
    if (ticket === token) ui.loading = false;
  }
}

export async function refresh() {
  const res = await api<{ jobs: Task[]; revision: number; registry: Member[] }>('jobs');
  if (res.revision >= ui.revision) {
    ui.jobs = res.jobs;
    ui.registry = res.registry;
    ui.revision = res.revision;
  }
}
export async function system() {
  ui.system = await api<System>('system');
}
let pollTimer: number;
let pollBusy = false;
let queueVersion = 0;
export async function schedule(action: { paused: boolean } | { next: string }) {
  if (ui.scheduling) return;
  ui.scheduling = true;
  try {
    const state = await api<Schedule>('queue', action);
    queueVersion++;
    ui.schedule = state;
    notify(
      'next' in action
        ? tr('已排到等待队列首位')
        : action.paused
          ? tr('已请求暂停识别队列')
          : tr('识别队列已继续'),
    );
  } catch (e) {
    warn(e);
  } finally {
    ui.scheduling = false;
    void poll();
  }
}
export async function poll() {
  if (pollBusy) return;
  pollBusy = true;
  clearTimeout(pollTimer);
  try {
    const version = queueVersion;
    const data = await api<
      Schedule & {
        revision: number;
        engine: Engine;
        bundle: Bundle | null;
      }
    >('pulse');
    if (version === queueVersion)
      ui.schedule = { active: data.active, paused: data.paused, held: data.held };
    ui.bundle = data.bundle;
    if (ui.clipIndex && ui.clipIndex.id !== data.bundle?.id) ui.clipIndex = null;
    if (!ui.booted) {
      await init();
      return;
    }
    if (ui.system) ui.system.engine = data.engine;
    const changed = ui.revision !== data.revision;
    if (changed) {
      if (ui.revision > data.revision) ui.revision = -1;
      await refresh();
    }
    const active = new Map(data.active.map((r) => [r.id, r]));
    for (const job of ui.jobs) {
      const change = active.get(job.id);
      if (change && pending(job)) Object.assign(job, change);
    }
    const current = ui.current;
    if (current && ui.page === 'desk') {
      const change = active.get(current.id);
      if (change && pending(current)) Object.assign(current, change);
      else if (pending(current) || (changed && !current.sample)) {
        if (!current.sample && !ui.jobs.some((r) => r.id === current.id)) {
          openDemo('avenue');
        } else {
          const job = await api<Task>('jobs/' + current.id);
          if (ui.current?.id === job.id) ui.current = job;
        }
      }
    }
    ui.online = true;
  } catch {
    ui.online = false;
  } finally {
    pollBusy = false;
    pollTimer = window.setTimeout(
      poll,
      document.hidden
        ? 5000
        : running.value.length ||
            ui.uploading ||
            ui.bundle?.state === 'running' ||
            ui.bundle?.state === 'cancelling' ||
            (ui.current && pending(ui.current))
          ? 650
          : 3000,
    );
  }
}
async function init() {
  await Promise.all([system(), refresh()]);
  ui.online = true;
  ui.booted = true;
  await onRoute(true);
}
export async function boot() {
  window.addEventListener('hashchange', () => onRoute());
  window.addEventListener('focus', poll);
  try {
    await init();
  } catch {
    ui.online = false;
  }
  void poll();
}

export function importFiles(files: File[], profile?: Profile) {
  if (ui.uploading) return notify(tr('当前批次仍在上传，请稍候'));
  ui.importProfile = profile || null;
  ui.queue = files.map((file) => ({ file }));
  modal('import');
}
export async function upload(threshold: number, enhanced = false, contexts?: Capture[], plan?: Plan) {
  if (ui.uploading || !ui.queue.length) return;
  ui.uploading = true;
  const batch = crypto.randomUUID();
  const created: Task[] = [];
  closeDialog();
  try {
    for (const [index, item] of ui.queue.entries()) {
      const context = contexts?.[index];
      const data = new FormData();
      data.set('threshold', String(threshold / 100));
      data.set('batch', batch);
      data.set('file', item.file);
      if (plan) data.set('plan', JSON.stringify(plan));
      if (item.segment) data.set('segment', JSON.stringify(item.segment));
      if (enhanced) data.set('enhanced', '1');
      if (context) data.set('context', JSON.stringify(context));
      try {
        const job = await api<Task>('jobs', data);
        item.task = job.id;
        created.push(job);
        if (created.length === 1) openJob(job);
      } catch (e) {
        item.error = (e as Error).message;
      }
    }
    await refresh();
    if (ui.queue.some((item) => item.error)) {
      const bad = ui.queue.filter((q) => q.error).length;
      warn(tr('{0} 个文件未能导入', bad));
      modal('uploads');
    } else {
      notify(tr('{0} 个文件已加入任务', created.length));
      ui.queue = [];
    }
  } catch (e) {
    warn(e);
  } finally {
    ui.uploading = false;
    void poll();
  }
}

export async function cancel(task: Task) {
  try {
    const res = await api<Task>('jobs/' + task.id + '/cancel', {});
    if (ui.current?.id === res.id) ui.current = res;
    await refresh();
  } catch (e) {
    warn(e);
  }
}
export async function retry(
  task: Task,
  confidence = task.threshold,
  enhanced = task.enhanced,
  plan?: Plan,
  segment?: Segment | null,
) {
  const res = await api<Task>('jobs/' + task.id + '/retry', {
    threshold: confidence,
    enhanced,
    plan,
    segment,
  });
  if (res.sample) openDemo(res.sample);
  else openJob(res);
  await refresh();
  void poll();
}
export async function saveTask(task: Task, starred?: boolean, counter?: Task['counter']) {
  const saved = await api<Task>('jobs/' + task.id, { save: true, starred, counter }, 'PATCH');
  return syncSavedTask(task, saved);
}
export async function syncSavedTask(task: Task, saved: Task) {
  if (ui.current?.id === task.id) {
    ui.current = saved;
    if (task.sample && ui.page === 'desk') {
      ui.desk = ui.route = 'task/' + saved.id;
      savePreference('lens.desk', ui.desk);
      history.replaceState(null, '', '#/desk/' + ui.desk);
    }
  }
  await refresh();
  return saved;
}
export async function star(task: Task) {
  try {
    await saveTask(task, !task.starred);
    notify(task.starred ? tr('已取消收藏') : tr('已收藏任务'));
  } catch (e) {
    warn(e);
  }
}
export async function askDelete(items: Task[]) {
  if (!items.length || ui.movingToTrash) return;
  // Freeze the selection before the next catalog update can reorder or change it.
  const ids = items.map((item) => item.id);
  const names = items.slice(0, 4).map((item) => item.name);
  if (ids.length > names.length) names.push(tr('另有 {0} 个任务', ids.length - names.length));
  const ok = await ask({
    tone: 'danger',
    title: tr('将 {0} 个任务移入回收站？', ids.length),
    message: tr(
      '这些任务将从档案、统计和通行记录中移除。媒体与复核记录仍占用磁盘，可在「存储与备份」恢复。',
    ),
    detail: names.join('\n'),
    action: tr('移入回收站'),
  });
  if (!ok) return;
  ui.movingToTrash = true;
  try {
    const { entries } = await api<{ entries?: TrashEntry[] }>('trash', { ids, returnEntries: true });
    if ((ui.current && ids.includes(ui.current.id)) || ids.some((id) => ui.desk === 'task/' + id)) {
      ui.current = null;
      ui.desk = 'example/avenue';
      savePreference('lens.desk');
      if (ui.page === 'desk') openDemo('avenue');
    }
    notify(tr('{0} 个任务已移入回收站', ids.length), false, entries);
  } catch (e) {
    warn(e);
  } finally {
    await refresh().catch(warn);
    ui.movingToTrash = false;
  }
}
export async function review(task: Task, changes: Change[]) {
  if (task.sample) await saveTask(task);
  try {
    const updated = await api<Task>('jobs/' + task.id + '/review', { changes });
    if (ui.current?.id === task.id) ui.current = updated;
    await refresh();
    notify(task.sample ? tr('已保存示例和复核结果') : tr('复核已保存'));
    return updated;
  } catch (e) {
    void poll();
    throw e;
  }
}
export async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    notify(tr('已复制 {0}', text));
  } catch {
    warn(tr('剪贴板不可用，请手动复制'));
  }
}
