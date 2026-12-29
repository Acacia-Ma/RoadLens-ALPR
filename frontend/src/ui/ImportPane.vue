<script setup lang="ts">
import { tr, systemText } from '../lib/i18n';

import ToggleField from './ToggleField.vue';
import ThresholdControl from './ThresholdControl.vue';
import FilePreview from './FilePreview.vue';
import EmptyArt from './EmptyArt.vue';
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue';
import {
  X,
  Camera,
  Plus,
  FolderOpen,
  CopyCheck,
  LoaderCircle,
  Undo2,
  CalendarClock,
  ScanSearch,
  History,
  ExternalLink,
} from '@lucide/vue';
import { ui, closeDialog, navigate, upload, notify, warn } from '../lib/workspace';
import { api, bytes, date, timeSources } from '../lib/api';
import { describeSpan } from '../lib/profiles';
import StudioPane from './StudioPane.vue';
import ProfilePicker from './ProfilePicker.vue';
import { blankCapture, inputTime } from '../lib/traffic';
import {
  duplicates,
  readTime,
  video,
  supported,
  validTime,
  type Evidence,
  type FileSlot,
} from '../lib/intake';
import type { Capture, Profile, Plan, Segment } from '../lib/types';
import CaptureFields from './CaptureFields.vue';
import Pager from './Pager.vue';
const context = ref(blankCapture());
const enhanced = ref(false);
const picker = ref<HTMLInputElement>();
const confidence = ref(ui.threshold);
const plan = ref<Plan>({});
const preview = ref<FileSlot>();
const profile = computed(() => ({
  threshold: confidence.value,
  enhanced: enhanced.value,
  plan: plan.value,
}));
function pick(p: Profile) {
  confidence.value = p.threshold;
  enhanced.value = p.enhanced;
  plan.value = p.plan;
}
if (ui.importProfile) pick(ui.importProfile);
function apply(p: Profile, s: Segment | null) {
  pick(p);
  if (preview.value) preview.value.segment = s ?? undefined;
  dupes.value = new Map();
  ui.tuning = false;
}
type Match = { id: string; name: string; created: number; start: number | null; end: number | null };
const history = ref(new Map<FileSlot, Match[]>());
const archiveScan = ref(false),
  unavailable = ref(0);
function equivalent(slot: FileSlot, m: Match) {
  return (slot.segment?.start ?? null) === m.start && (slot.segment?.end ?? null) === m.end;
}
const matched = computed(() =>
  [...history.value]
    .filter(([file, rows]) => rows.some((m) => equivalent(file, m)))
    .map(([item]) => item),
);
function skipHistory() {
  const skip = new Set(matched.value);
  ui.queue = ui.queue.filter((s) => !skip.has(s));
  page.value = 1;
}
const perFile = ref(false),
  page = ref(1),
  size = 50;
const times = reactive(new Map<FileSlot, Evidence>());
const override = reactive(new Map<FileSlot, number | null>());
const editing = ref<FileSlot>();
const reading = ref(false),
  progress = ref(0),
  scanning = ref(false);
const dupes = ref(new Map<number, number>());
const files = computed(() => ui.queue.map((s) => s.file));
const pageItems = computed(() => ui.queue.slice((page.value - 1) * size, page.value * size));
const absolute = (i: number) => (page.value - 1) * size + i;
let tick = 0,
  scan = 0;
const auto = computed(() => ui.dialog === 'import' && perFile.value);
const info = (slot: FileSlot): Evidence =>
  override.has(slot)
    ? { captured: override.get(slot) ?? null, timeSource: 'manual' }
    : times.get(slot) || { captured: null };
const filled = computed(() => ui.queue.filter((slot) => info(slot).captured != null).length);
function check(file: File) {
  if (!supported(file)) return tr('格式不支持');
  if (!file.size) return tr('文件为空');
  if (file.size > (video(file) ? 512 : 25) * 1024 ** 2) return tr('文件过大');
  if (video(file) && !ui.system?.ffmpeg) return tr('需要 FFmpeg / libx264');
  return '';
}
const invalid = computed(() => ui.queue.some((item) => check(item.file)));
const canPickFolder =
  typeof document !== 'undefined' && 'webkitdirectory' in document.createElement('input');
function choose(directory = false) {
  if (!picker.value) return;
  picker.value.toggleAttribute('webkitdirectory', directory);
  picker.value.click();
}
function add() {
  const input = picker.value;
  if (!input) return;
  const list = Array.from(input.files || []);
  const directory = input.hasAttribute('webkitdirectory');
  const next = directory
    ? list
        .filter(supported)
        .sort((a, b) =>
          a.webkitRelativePath.localeCompare(b.webkitRelativePath, 'zh-CN', { numeric: true }),
        )
    : list;
  input.value = '';
  input.removeAttribute('webkitdirectory');
  if (directory)
    notify(
      tr(
        '已选择 {0} 份素材{1}',
        next.length,
        next.length < list.length ? tr('，跳过 {0} 个其他文件', list.length - next.length) : '',
      ),
    );
  ui.queue = ui.queue.concat(next.map((file) => ({ file })));
}
function edit(slot: FileSlot, value: string) {
  const t = Date.parse(value);
  override.set(slot, validTime(t) ? t : null);
}
watch([auto, files], async ([active]) => {
  const seq = ++tick;
  reading.value = active;
  if (!active) return;
  try {
    for (const item of ui.queue) {
      if (seq !== tick) return;
      if (times.has(item)) continue;
      try {
        const evidence = await readTime(item.file);
        if (seq === tick) times.set(item, evidence);
      } catch {
        if (seq === tick) times.set(item, { captured: null });
      }
    }
  } finally {
    if (seq === tick) reading.value = false;
  }
});
watch(files, () => {
  scan++;
  scanning.value = false;
  dupes.value = new Map();
  history.value = new Map();
  unavailable.value = 0;
  const keep = new Set(ui.queue);
  for (const item of times.keys()) if (!keep.has(item)) times.delete(item);
  for (const item of override.keys()) if (!keep.has(item)) override.delete(item);
  if (editing.value && !keep.has(editing.value)) editing.value = undefined;
});
async function findDuplicates() {
  if (scanning.value) {
    scan++;
    scanning.value = false;
    return;
  }
  const id = ++scan;
  archiveScan.value = false;
  progress.value = 0;
  scanning.value = true;
  try {
    const result = await duplicates(
      files.value,
      (n) => (progress.value = n),
      () => scan !== id,
      ui.queue.map((item) => (item.segment ? item.segment.start + '-' + item.segment.end : '')),
    );
    if (scan !== id) return;
    dupes.value = result;
    if (!result.size) notify(tr('本批次没有内容和识别范围都相同的文件'));
  } catch (e) {
    if (scan === id) warn(e);
  } finally {
    if (scan === id) scanning.value = false;
  }
}
async function checkHistory() {
  if (scanning.value) {
    scan++;
    scanning.value = false;
    return;
  }
  const ticket = ++scan;
  history.value = new Map();
  unavailable.value = 0;
  progress.value = 0;
  archiveScan.value = true;
  scanning.value = true;
  const matches = new Map<FileSlot, Match[]>();
  const sizes = new Set(ui.jobs.filter((j) => j.state === 'done').map((j) => j.size));
  let failed = 0;
  try {
    for (const [i, slot] of ui.queue.entries()) {
      if (ticket !== scan) return;
      progress.value = i + 1;
      if (!sizes.has(slot.file.size) || check(slot.file)) continue;
      const body = new FormData();
      body.set('file', slot.file);
      try {
        const data = await api<{ matches: Match[]; unavailable: number }>('jobs/duplicates', body);
        if (ticket !== scan) return;
        if (data.matches.length) matches.set(slot, data.matches);
        if (data.unavailable) failed++;
      } catch {
        failed++;
      }
    }
    if (ticket !== scan) return;
    history.value = matches;
    unavailable.value = failed;
    if (!matches.size && !failed) notify(tr('已完成的历史任务中没有相同文件'));
  } finally {
    if (ticket === scan) scanning.value = false;
  }
}
function discardDuplicates() {
  if (!dupes.value.size) return;
  ui.queue = ui.queue.filter((_, i) => !dupes.value.has(i));
  page.value = 1;
}
onBeforeUnmount(() => {
  tick++;
  scan++;
  if (!ui.uploading) ui.queue = [];
});
function start() {
  if (reading.value || scanning.value || ui.uploading || invalid.value) return;
  const entries = ui.queue.map((item): Capture => ({
    ...context.value,
    ...(auto.value ? info(item) : { timeSource: context.value.captured == null ? undefined : 'manual' }),
  }));
  void upload(confidence.value, enhanced.value, entries, plan.value);
}
</script>
<template>
  <StudioPane
    v-if="ui.tuning && preview"
    :profile="profile"
    :file="preview.file"
    :batch="ui.queue.length"
    :segment="preview.segment"
    @accept="apply"
  />
  <template v-else>
    <template v-if="ui.dialog === 'import'">
      <input
        hidden
        ref="picker"
        type="file"
        multiple
        accept=".jpg,.jpeg,.webp,.png,.bmp,.mp4,.m4v,.mov,.avi,.mkv,.webm"
        @change="add"
      />
      <button v-if="!ui.queue.length" class="upload-drop" @click="choose()">
        <EmptyArt kind="upload" /><strong
          ><span>{{ tr('选择文件') }}</span> {{ tr('或拖放到这里') }}</strong
        >
        <small>{{ tr('支持多选 · 单张图片不超过 25 MiB，视频不超过 512 MiB') }}</small>
      </button>
      <div class="row intake-actions">
        <button v-if="ui.queue.length" class="link" @click="choose()">
          <Plus />{{ tr('继续添加文件') }}
        </button>
        <button v-if="canPickFolder" class="link" @click="choose(true)">
          <FolderOpen />{{ tr('选择文件夹') }}
        </button>
        <span class="grow"></span>
        <button
          v-if="ui.queue.length && ui.jobs.some((j) => j.state === 'done')"
          class="link"
          @click="checkHistory"
          :disabled="scanning && !archiveScan"
        >
          <LoaderCircle class="spin" v-if="scanning && archiveScan" /><History v-else />
          {{
            scanning && archiveScan
              ? tr('停止查重 {0}', progress) + '/' + ui.queue.length
              : tr('历史查重')
          }}
        </button>
        <button
          v-if="ui.queue.length > 1"
          class="link"
          @click="findDuplicates"
          :disabled="scanning && archiveScan"
        >
          <LoaderCircle class="spin" v-if="scanning && !archiveScan" /><CopyCheck v-else />{{
            scanning && !archiveScan
              ? tr('停止查重 {0}', progress) + '/' + ui.queue.length
              : tr('检查重复')
          }}
        </button>
        <small v-else-if="canPickFolder && !ui.queue.length">{{
          tr('包含子文件夹内的图片与视频')
        }}</small>
      </div>
      <div class="intake-dupes" v-if="history.size">
        <small>{{
          tr('历史中找到 {0} 份相同源文件。只移除识别时段相同的本批素材，历史任务保留。', history.size)
        }}</small>
        <button class="link" @click="skipHistory" :disabled="!matched.length || scanning">
          {{ tr('移除 {0} 份已识别', matched.length) }}
        </button>
      </div>
      <small class="caution" v-if="unavailable">{{
        tr('{0} 份素材的历史记录未能全部核对，可能有文件缺失或已变化。', unavailable)
      }}</small>
      <div class="intake-dupes" v-if="dupes.size">
        <small>{{
          tr('发现 {0} 份内容相同的文件。移除只会从本批列表去掉重复项，保留首次出现的文件。', dupes.size)
        }}</small>
        <button class="link" @click="discardDuplicates">{{ tr('移除 {0} 份重复', dupes.size) }}</button>
      </div>
    </template>
    <div v-if="ui.queue.length" class="intake-summary row">
      <strong>{{
        tr('{0} {1} 份素材', ui.dialog === 'import' ? tr('已选择') : tr('本次上传'), ui.queue.length)
      }}</strong><span class="grow"></span
      ><small>{{ bytes(files.reduce((sum, f) => sum + f.size, 0)) }}</small>
    </div>
    <div v-if="ui.queue.length" class="intake-list">
      <div v-for="(item, i) in pageItems" :key="absolute(i)" class="intake-item">
        <div class="row">
          <FilePreview :file="item.file" :invalid="!!check(item.file)" />
          <span class="ellipsis intake-name" :title="item.file.webkitRelativePath || item.file.name">{{
            item.file.webkitRelativePath || item.file.name
          }}</span>
          <span class="tag pending" v-if="dupes.has(absolute(i))">{{
            tr('重复第 {0} 项', dupes.get(absolute(i))! + 1)
          }}</span>
          <small>{{ bytes(item.file.size) }}</small>
          <button
            v-if="ui.dialog === 'import' && !check(item.file)"
            class="link intake-try"
            :disabled="scanning"
            :title="tr('预览与试算 {0}', item.file.name)"
            @click="
              preview = item;
              ui.tuning = true;
            "
          >
            <ScanSearch />{{ video(item.file) ? tr('试算与选段') : tr('试算') }}
          </button>
          <button
            v-if="ui.dialog === 'import'"
            class="icon"
            :title="tr('移除')"
            @click="ui.queue.splice(absolute(i), 1)"
          >
            <X />
          </button>
        </div>
        <div v-if="item.segment && ui.dialog === 'import'" class="row intake-when">
          <small>{{ tr('仅识别{0} · 保留完整原片', describeSpan(item.segment)) }}</small>
          <button
            @click="
              item.segment = undefined;
              dupes = new Map();
            "
            :disabled="scanning"
          >
            {{ tr('恢复整段') }}
          </button>
        </div>
        <details v-if="history.has(item)" class="history-matches">
          <summary>
            {{
              tr(
                '历史同源 {0} 份 · {1}',
                history.get(item)?.length,
                history.get(item)?.some((m) => equivalent(item, m))
                  ? tr('有相同识别范围')
                  : tr('识别范围不同'),
              )
            }}
          </summary>
          <a
            v-for="m in history.get(item)"
            :key="m.id"
            :href="'#/desk/task/' + m.id"
            target="_blank"
            rel="noopener"
          >
            <ExternalLink /><span
              >{{ m.name }} · {{ date(m.created, true) }}
              {{ m.start === null ? '' : ' · ' + tr('第 {0}–{1} 帧', m.start + 1, m.end) }}</span
            >
          </a>
        </details>
        <small class="caution" v-if="item.error || check(item.file)">{{
          systemText(item.error) || check(item.file)
        }}</small>
        <div v-if="auto" class="intake-when row">
          <button @click="editing = editing === item ? undefined : item" :title="tr('单独修改拍摄时间')">
            <CalendarClock />
            <template v-if="info(item).captured != null"
              >{{ date(info(item).captured!, true) }} ·
              {{ timeSources[info(item).timeSource!] }}</template
            >
            <template v-else>{{ times.has(item) ? tr('未指定 · 点击补录') : tr('读取中') }}</template>
          </button>
          <button
            v-if="override.has(item)"
            :title="tr('恢复自动读取')"
            @click="
              override.delete(item);
              editing = undefined;
            "
          >
            <Undo2 />{{ tr('还原') }}
          </button>
        </div>
        <input
          v-if="auto && editing === item"
          class="input intake-adjust"
          :aria-label="tr('单独修改拍摄时间')"
          type="datetime-local"
          :value="inputTime(info(item).captured)"
          step="1"
          min="1970-01-01T00:00:00"
          max="2099-12-31T23:59:59"
          @input="edit(item, ($event.target as HTMLInputElement).value)"
        />
      </div>
    </div>
    <Pager v-if="ui.queue.length > size" :total="ui.queue.length" v-model="page" :size="size" />
    <template v-if="ui.dialog === 'import'">
      <div class="profile-strip" v-if="ui.queue.length">
        <label>{{ tr('批次识别方案') }}</label>
        <ProfilePicker :profile="profile" @pick="pick" :video="ui.queue.every((i) => video(i.file))" />
        <small v-if="plan.focus">{{
          tr('重点区域按画面比例套用，请核对机位。{0}', plan.light ? tr('区域内同时启用暗光增强。') : '')
        }}</small>
      </div>
      <ThresholdControl id="import-confidence" v-model="confidence"
        ><small>{{
          tr('文件在本机处理。上传后可离开本页，原件副本和识别结果保存在任务中心。')
        }}</small></ThresholdControl
      >
      <div v-if="ui.queue.some((i) => !video(i.file))" class="enhance">
        <ToggleField v-model="enhanced">{{ tr('小车牌增强') }}</ToggleField>
        <small>{{ tr('对图片追加最多 4 个分区，适合远景和高分辨率照片。') }}</small>
      </div>
      <details class="capture-more">
        <summary>
          {{ tr('通行信息') }}
          <small>{{
            auto
              ? tr('逐文件读取 · {0}', filled) + '/' + ui.queue.length
              : tr('选填 · 本批次共用点位和方向')
          }}</small>
        </summary>
        <CaptureFields v-model="context" :hide-time="auto" />
        <label class="row intake-auto"
          ><input type="checkbox" v-model="perFile" />{{ tr('逐文件读取拍摄时间') }}
          <small v-if="auto">{{
            reading ? tr('读取中') : filled + ' / ' + ui.queue.length + tr(' 份有时间')
          }}</small>
        </label>
        <small v-if="auto">{{
          tr(
            '优先读取 JPEG 的 EXIF 原始时间，再匹配文件名，如 20261226_143005。未读到的留空，可点击上方每份文件的时间单独修改。',
          )
        }}</small>
        <small v-else>{{
          tr('视频请填写开始拍摄的时间。留空时按导入时间展示，不参与进出配对。')
        }}</small>
      </details>
      <small v-if="ui.queue.some((i) => i.segment)">{{
        tr('视频时间填写原片开始时刻，系统按选段起点顺延拍摄时间。仅分析选段，源文件仍保存整段。')
      }}</small>
      <small v-if="ui.schedule.paused" class="caution">{{
        tr('识别队列已暂停。导入后请在任务中心继续。')
      }}</small>
      <footer>
        <button class="button button--outline" @click="navigate('camera')">
          <Camera />{{ tr('实时相机') }}
        </button>
        <button
          class="button button--primary"
          :disabled="!ui.queue.length || invalid || ui.uploading || scanning || reading"
          @click="start"
        >
          {{ tr('开始识别{0}', ui.queue.length ? ' (' + ui.queue.length + ')' : '') }}
        </button>
      </footer>
    </template>
    <footer v-else>
      <button
        class="button button--primary"
        @click="
          closeDialog();
          ui.queue = [];
        "
      >
        {{ tr('完成') }}
      </button>
    </footer>
  </template>
</template>
