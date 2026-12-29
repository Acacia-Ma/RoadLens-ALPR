<script setup lang="ts">
import { readPreference, savePreference } from '../lib/preferences';
import { sampleTitle, tr } from '../lib/i18n';

import { ask } from '../lib/confirmation';
import { computed, ref, watch, onMounted, onUnmounted, nextTick } from 'vue';
import {
  Image as Picture,
  ArrowLeft,
  Film,
  Bookmark,
  Info,
  RotateCcw,
  Star,
  Download,
  ArrowDownToLine,
  CheckCheck,
  Play,
  ChevronLeft,
  ChevronRight,
  ScanSearch,
  Plus,
  Flag,
  ChevronDown,
  Images,
  History,
  PanelTopClose,
  PanelTopOpen,
  FileImage,
  Clock3,
  ArrowRightLeft,
  Pentagon,
  Scan,
} from '@lucide/vue';
import { asset, bytes, duration, pending, entries, csv, titles } from '../lib/api';
import {
  ui,
  navigate,
  importFiles,
  modal,
  openDemo,
  openJob,
  saveTask,
  returnToVideo,
  star,
  review,
  notify,
  warn,
} from '../lib/workspace';
import { useInspector } from '../lib/useInspector';
import EmptyArt from '../ui/EmptyArt.vue';
import Viewer from '../ui/Viewer.vue';
import ResultCard from '../ui/ResultCard.vue';

const current = computed(() => ui.current);
const example = computed(() => (ui.route.startsWith('example/') ? ui.route.slice(8) : undefined));
const exampleInfo = computed(() => ui.system?.examples.find((x) => x.id === example.value));
const fileTitle = computed(() => {
  if (current.value?.name) return sampleTitle(current.value);
  return tr(exampleInfo.value?.name || '加载中');
});
const demos = ref(!!example.value);
const rail = ref<HTMLElement>();
const inspector = useInspector();
const { width, min, max, origin, roomy } = inspector;
const folded = ref(readPreference('lens.stripFolded') === '1');
const hovered = ref(-1);
watch(folded, (next) => savePreference('lens.stripFolded', next ? '1' : '0'));
function showStrip(mode: boolean) {
  demos.value = mode;
  folded.value = false;
}
const viewer = ref<InstanceType<typeof Viewer>>();
function prepare(tune = false) {
  modal('rerun');
  if (current.value?.kind === 'video')
    ui.studioIndex = viewer.value?.currentSourceIndex() ?? current.value.segment?.start ?? 0;
  ui.tuning = tune;
}
const checking = ref(false);
const attention = ref(false);
const selected = computed(() => ui.selection);
const plates = computed(() => current.value?.plates || []);
const displayed = computed(() =>
  attention.value
    ? plates.value.filter((p) => p.reasons.length && p.decision === 'pending')
    : plates.value,
);
const doubts = computed(
  () => plates.value.filter((p) => p.reasons.length && p.decision === 'pending').length,
);
const candidates = computed(() =>
  displayed.value.filter((p) => p.decision === 'pending' && p.number.length > 1),
);
// Single uploads and old jobs may have an empty batch identifier.
const batch = computed(() => {
  const id = current.value?.batch;
  return id ? ui.jobs.filter((j) => j.batch === id).reverse() : [];
});
const jobs = computed(() => {
  if (!ui.taskList) return batch.value.length > 1 ? batch.value : ui.jobs;
  const order = new Map(ui.jobs.map((t) => [t.id, t]));
  return ui.taskList.ids.flatMap((id) => order.get(id) ?? []);
});
const railItems = computed(() =>
  demos.value
    ? (ui.system?.examples || []).map((e) => ({
        key: e.id,
        label: tr(e.name),
        kind: e.kind,
        img: '/api/examples/' + e.id + '?thumb=1',
        active: example.value === e.id,
      }))
    : jobs.value.map((j) => ({
        key: j.id,
        label: j.name,
        kind: j.kind,
        img: j.state === 'done' ? asset(j, 'thumb.jpg') : '',
        active: current.value?.id === j.id,
      })),
);
const railIndex = computed(() => railItems.value.findIndex((item) => item.active) + 1);
const railTitle = computed(() =>
  ui.taskList ? tr('任务列表') : batch.value.length > 1 ? tr('同批文件') : tr('最近任务'),
);
const previousFile = computed(() => railItems.value[railIndex.value - 2]);
const nextFile = computed(() => railItems.value[railIndex.value]);
function changeFile(step: -1 | 1) {
  const item = step === -1 ? previousFile.value : nextFile.value;
  if (item && !ui.loading) browse(item.key);
}
function toggleFocus() {
  ui.focusDesk = !ui.focusDesk;
  window.scrollTo({ top: 0 });
}
const canBack = ref(false),
  canNext = ref(false);
function measure() {
  const el = rail.value;
  if (!el || folded.value) return;
  canBack.value = el.scrollLeft > 2;
  canNext.value = el.scrollLeft + el.clientWidth < el.scrollWidth - 2;
}
function slide(sign: number) {
  rail.value?.scrollBy({
    left: sign * Math.max(155, (rail.value?.clientWidth || 300) * 0.65),
    behavior: 'smooth',
  });
}
function select(id: number, seek = true) {
  ui.selection = id;
  if (seek) viewer.value?.goToPlate(id);
  if (ui.mode === 'original') ui.mode = 'annotated';
  nextTick(() => {
    const el = document.querySelector<HTMLElement>('.results-scroll .result.is-selected');
    const root = el?.parentElement;
    if (root && el && root.clientHeight < root.scrollHeight) {
      if (el.offsetTop < root.scrollTop || el.offsetHeight > root.clientHeight)
        root.scrollTop = el.offsetTop;
      else if (el.offsetTop + el.offsetHeight > root.scrollTop + root.clientHeight)
        root.scrollTop = el.offsetTop + el.offsetHeight - root.clientHeight;
    }
  });
}
function zoomPlate(id: number) {
  viewer.value?.zoomToPlate(id);
  select(id, false);
}
function key(e: KeyboardEvent) {
  if (
    e.defaultPrevented ||
    ui.dialog ||
    ui.sidebar ||
    origin.value ||
    e.isComposing ||
    e.keyCode === 229 ||
    (e.target as Element)?.closest('input,textarea,select,[contenteditable]') ||
    e.altKey ||
    e.ctrlKey ||
    e.metaKey
  )
    return;
  if (!e.repeat && !viewer.value?.fullscreen && !document.fullscreenElement) {
    if (e.key.toLowerCase() === 'g' && !ui.focusDesk) folded.value = !folded.value;
    if (e.key.toLowerCase() === 'w' || (e.key === 'Escape' && ui.focusDesk)) {
      toggleFocus();
      return;
    }
    if (
      !e.shiftKey &&
      (e.code === 'BracketLeft' || e.code === 'BracketRight' || ['[', ']'].includes(e.key))
    ) {
      e.preventDefault();
      changeFile(e.code === 'BracketLeft' || e.key === '[' ? -1 : 1);
      return;
    }
  }
  if (e.key === 'Escape') ui.selection = -1;
  if (!e.repeat && e.key.toLowerCase() === 'd') {
    const plate = displayed.value.find((p) => p.idx === selected.value) ?? displayed.value[0];
    if (plate) zoomPlate(plate.idx);
  }
  if (!e.repeat && e.key.toLowerCase() === 't' && current.value?.state === 'done') prepare(true);
  if (['ArrowLeft', 'ArrowRight'].includes(e.key) && displayed.value.length) {
    e.preventDefault();
    const idx = displayed.value.findIndex((p) => p.idx === selected.value);
    const n = displayed.value.length;
    const next =
      idx < 0 ? (e.key === 'ArrowRight' ? 0 : n - 1) : (idx + (e.key === 'ArrowRight' ? 1 : n - 1)) % n;
    select(displayed.value[next].idx);
  }
  if (!e.repeat && current.value?.state === 'done' && current.value.kind === 'video') {
    if (e.key.toLowerCase() === 'z') modal('zones');
    if (e.key.toLowerCase() === 'c') modal('count');
  }
  if (e.key.toLowerCase() === 'r' && current.value?.state === 'done' && current.value.kind !== 'video')
    modal('region', current.value, plates.value[selected.value] || null);
  if (e.key.toLowerCase() === 'e' && current.value && plates.value[selected.value])
    modal('edit', current.value, plates.value[selected.value]);
}
async function confirmAll() {
  if (checking.value || !current.value) return;
  const task = current.value;
  const items = candidates.value;
  const flagged = items.filter((p) => p.reasons.length);
  if (!items.length) return;
  if (
    flagged.length &&
    !(await ask({
      tone: 'review',
      title: tr('已核对 {0} 项存疑结果？', flagged.length),
      message: tr(
        '本次将{0}确认 {1} 个号码。请先对照画面，核对存疑的车牌。',
        task.sample ? tr('保存示例并') : '',
        items.length,
      ),
      detail:
        flagged
          .slice(0, 4)
          .map((p) => p.number)
          .join(tr('、')) + (flagged.length > 4 ? tr(' 等') : ''),
      action: tr('确认 {0} 项', items.length),
    }))
  )
    return;
  if (task.id !== current.value?.id) return;
  checking.value = true;
  try {
    await review(
      task,
      items.map(({ idx, version }) => ({ idx, version, decision: 'confirmed' })),
    );
  } catch (e) {
    warn(e);
  } finally {
    checking.value = false;
  }
}
function browse(key: string) {
  if (demos.value) openDemo(key);
  else openJob(key);
}
const saving = ref(false);
const returnLabel = computed(() =>
  ui.sampleOrigin ? tr('返回{0}', titles[ui.sampleOrigin.page]) : tr('返回任务列表'),
);
async function save() {
  if (!current.value || saving.value) return;
  const from = ui.sampleOrigin;
  saving.value = true;
  try {
    const saved = await saveTask(current.value);
    notify(tr('已加入任务中心'));
    if (
      from &&
      ui.sampleOrigin === from &&
      ui.page === 'desk' &&
      current.value?.id === saved.id &&
      !ui.dialog
    ) {
      if (from.page === 'stats') ui.statDay = undefined;
      if (from.page === 'lookup') ui.lookup = { query: saved.plates[0]?.number || '', exact: true };
      navigate(from.page);
    }
  } catch (e) {
    warn(e);
  } finally {
    saving.value = false;
  }
}
let observer: ResizeObserver;
watch(
  () => ui.route,
  () => {
    demos.value = !!example.value;
    hovered.value = -1;
    attention.value = false;
  },
);
let regionsAtOpen: (number | undefined)[] = [];
watch(
  () => ui.dialog,
  (dialog, previous) => {
    if (dialog === 'region') regionsAtOpen = plates.value.map((p) => p.regionVersion);
    if (previous !== 'region' || dialog || selected.value < 0) return;
    const plate = plates.value[selected.value];
    if (plate?.regionVersion && plate.regionVersion !== regionsAtOpen[plate.idx]) {
      attention.value = false;
      select(plate.idx, false);
    }
  },
);
watch(doubts, (n) => {
  if (!n) attention.value = false;
});
watch(
  [railItems, demos, folded, () => ui.focusDesk],
  async () => {
    await nextTick();
    const item = rail.value?.querySelector<HTMLElement>('.current');
    if (
      item &&
      rail.value &&
      (item.offsetLeft < rail.value.scrollLeft ||
        item.offsetLeft + item.offsetWidth > rail.value.scrollLeft + rail.value.clientWidth)
    )
      rail.value.scrollLeft = Math.max(0, item.offsetLeft - 25);
    measure();
  },
  { immediate: true },
);
onMounted(() => {
  window.addEventListener('keydown', key);
  observer = new ResizeObserver(measure);
  if (rail.value) observer.observe(rail.value);
});
onUnmounted(() => {
  window.removeEventListener('keydown', key);
  observer.disconnect();
});
</script>

<template>
  <div class="workbench">
    <div class="file-line row">
      <div class="file-steps" role="group" :aria-label="tr('切换素材')">
        <button
          v-if="ui.taskList || ui.sampleOrigin"
          class="icon back-list"
          :title="returnLabel"
          :aria-label="returnLabel"
          @click="navigate(ui.sampleOrigin?.page ?? 'queue')"
        >
          <ArrowLeft />
        </button>
        <button
          class="icon"
          :aria-label="tr('上一个文件')"
          aria-keyshortcuts="["
          :title="previousFile ? tr('上一个文件 [ · {0}', previousFile.label) : tr('上一个文件 [')"
          :disabled="!previousFile || ui.loading"
          @click="changeFile(-1)"
        >
          <ChevronLeft />
        </button>
        <span v-if="ui.focusDesk && railIndex">{{ railIndex }} / {{ railItems.length }}</span>
        <button
          class="icon"
          :aria-label="tr('下一个文件')"
          aria-keyshortcuts="]"
          :title="nextFile ? tr('下一个文件 ] · {0}', nextFile.label) : tr('下一个文件 ]')"
          :disabled="!nextFile || ui.loading"
          @click="changeFile(1)"
        >
          <ChevronRight />
        </button>
      </div>
      <div class="file-heading">
        <div class="row">
          <h2 :title="fileTitle" aria-live="polite" aria-atomic="true">
            {{ fileTitle }}
          </h2>
          <span
            v-if="current?.sample || (example && ui.loading)"
            class="chip"
            :title="exampleInfo?.synthetic ? tr('AI 合成示例') : undefined"
            >{{ exampleInfo?.synthetic ? tr('合成示例') : tr('示例') }}</span
          >
          <button
            v-if="current && !current.sample"
            :title="tr('收藏任务')"
            class="icon"
            :class="{ gold: current.starred }"
            :aria-pressed="!!current.starred"
            @click="star(current)"
          >
            <Star :fill="current.starred ? 'currentColor' : 'none'" />
          </button>
          <button class="icon" v-if="current" :title="tr('文件详情')" @click="modal('info')">
            <Info />
          </button>
        </div>
        <div class="metadata" v-if="current">
          <span v-if="current.width"
            ><Film v-if="current.kind === 'video'" /><FileImage v-else />{{ current.width }} ×
            {{ current.height }}</span
          >
          <span>{{ bytes(current.size) }}</span>
          <span v-if="current.elapsed != null"><Clock3 />{{ duration(current.elapsed) }}</span>
          <span class="accent" v-if="current.enhanced || current.plan">{{ tr('增强') }}</span>
          <span v-if="current.segment" class="accent">{{
            tr('原片 {0}–{1} 帧', current.segment.start + 1, current.segment.end)
          }}</span>
          <button
            class="link frame-parent"
            v-if="current.frameSource"
            :disabled="
              !current.frameSource.sample && !ui.jobs.some((j) => j.id === current?.frameSource?.job)
            "
            :title="tr('返回来源视频')"
            @click="returnToVideo(current.frameSource)"
          >
            <Film />{{ tr('第 {0} 帧', current.frameSource.frame + 1) }}
          </button>
        </div>
      </div>
      <button
        class="icon focus-toggle"
        :title="ui.focusDesk ? tr('退出专注视图 (W)') : tr('专注视图 (W)')"
        :aria-pressed="ui.focusDesk"
        aria-keyshortcuts="w"
        @click="toggleFocus"
      >
        <PanelTopOpen v-if="ui.focusDesk" /><PanelTopClose v-else />
      </button>
      <div class="file-actions row" role="group" :aria-label="tr('文件操作')">
        <template v-if="current?.state === 'done'">
          <div class="action-set">
            <button
              class="button button--ghost"
              v-if="current.kind === 'video'"
              :title="tr('过线计数')"
              @click="modal('count')"
            >
              <ArrowRightLeft /><span>{{ tr('过线计数') }}</span>
            </button>
            <button
              class="button button--ghost"
              v-if="current.kind === 'video'"
              :title="tr('区域分析')"
              @click="modal('zones')"
            >
              <Pentagon /><span>{{ tr('区域分析') }}</span>
            </button>
            <button
              v-if="current.kind !== 'video'"
              class="button button--ghost"
              :title="tr('框选识别')"
              @click="modal('region')"
            >
              <Scan /><span>{{ tr('框选识别') }}</span>
            </button>
            <button
              class="button button--ghost trial-start"
              :title="current.kind === 'video' ? tr('试算与选段 (T)') : tr('试算识别方案 (T)')"
              @click="prepare(true)"
            >
              <ScanSearch /><span class="test-label">{{
                current.kind === 'video' ? tr('试算与选段') : tr('试算')
              }}</span>
              <span v-if="current.kind === 'video'" class="trim-label">{{ tr('选段') }}</span>
            </button>
            <button class="button button--ghost" :title="tr('重新识别')" @click="prepare()">
              <RotateCcw /><span>{{ tr('重新识别') }}</span>
            </button>
          </div>
          <button
            class="button button--outline export-action"
            :title="tr('导出结果')"
            @click="modal('export')"
          >
            <Download /><span>{{ tr('导出') }}</span>
          </button>
        </template>
      </div>
    </div>
    <div
      ref="layout"
      class="workspace-layout"
      :class="{ resizing: !!origin }"
      :style="{ '--inspector-width': width + 'px' }"
    >
      <div class="visual-column">
        <Viewer
          ref="viewer"
          :key="ui.route"
          :job="current"
          :example="example"
          :selected="selected"
          :hovered="hovered"
          @highlight="hovered = $event"
          @pick="select($event, false)"
        />
      </div>
      <div
        class="split-handle"
        role="separator"
        :aria-label="tr('调整识别结果栏宽度')"
        aria-orientation="vertical"
        tabindex="0"
        :aria-valuemin="min"
        :aria-valuemax="max"
        :aria-valuenow="width"
        :aria-valuetext="tr('{0} 像素', width)"
        :title="tr('拖动调整宽度，双击还原')"
        @pointerdown="inspector.start"
        @pointermove="inspector.move"
        @pointerup="inspector.finish"
        @pointercancel="inspector.finish"
        @lostpointercapture="inspector.finish"
        @dblclick="inspector.reset"
        @keydown="inspector.key"
      ></div>
      <section class="results" :aria-label="tr('识别结果')">
        <header class="results-heading row">
          <h2>{{ tr('识别结果') }}</h2>
          <b class="counter" v-if="current?.state === 'done'">{{ plates.length }}</b>
          <button
            v-if="doubts"
            class="review-filter"
            :aria-pressed="attention"
            :class="{ selected: attention }"
            @click="attention = !attention"
          >
            <Flag />{{ attention ? tr('显示全部') : tr('{0} 项存疑', doubts) }}
          </button>
          <button
            v-if="current?.sample && current.state === 'done'"
            class="link"
            :title="ui.sampleOrigin ? tr('保存示例并{0}', returnLabel) : undefined"
            :disabled="saving"
            @click="save"
          >
            <Bookmark />{{ saving ? tr('保存中') : ui.sampleOrigin ? tr('保存并返回') : tr('保存示例') }}
          </button>
        </header>
        <div v-if="current?.state === 'done' && plates.length" class="results-scroll">
          <ResultCard
            v-for="p in displayed"
            :key="current.id + '-' + p.idx"
            :task="current"
            :plate="p"
            :active="selected === p.idx"
            :highlighted="hovered === p.idx"
            :show-characters="roomy && displayed.length <= 2"
            @pointerenter="hovered = p.idx"
            @pointerleave="hovered = -1"
            @select="select(p.idx)"
            @zoom="zoomPlate(p.idx)"
          />
        </div>
        <div v-else class="empty grow">
          <EmptyArt :kind="!current || pending(current) ? 'time' : 'search'" />
          <strong>{{
            !current || pending(current)
              ? tr('等待识别结果')
              : current.state === 'done'
                ? tr('未检测到车牌')
                : tr('没有识别结果')
          }}</strong>
          <template v-if="current?.state === 'done' && current.kind !== 'video'"
            ><span>{{ tr('拖框选中车牌，直接识别号码和颜色。') }}</span
            ><button class="button button--outline" @click="modal('region')">
              <Scan />{{ tr('手动框选车牌') }}
            </button></template
          >
          <span v-else-if="current?.state === 'done'">{{
            tr('尝试降低检测阈值，或使用更清晰的画面。')
          }}</span>
          <span v-else-if="!current || pending(current)">{{
            tr('识别完成后，可在这里核对号码和检测分数。')
          }}</span>
        </div>
        <footer v-if="current?.state === 'done' && plates.length" class="result-options">
          <button
            class="button button--outline confirm-many"
            :disabled="!candidates.length || checking"
            @click="confirmAll"
          >
            <CheckCheck />{{
              candidates.length
                ? current.sample
                  ? tr('保存并确认 {0} 项', candidates.length)
                  : tr('确认 {0} 项', candidates.length)
                : tr('无待确认项')
            }}
          </button>
          <button
            class="button button--outline"
            :title="tr('导出 CSV')"
            @click="csv(entries([current]))"
          >
            <ArrowDownToLine />CSV
          </button>
        </footer>
      </section>
    </div>
    <section class="strip" v-show="!ui.focusDesk" :class="{ folded }" :aria-label="tr('素材栏')">
      <header class="row">
        <button :class="{ selected: demos }" :aria-pressed="demos" @click="showStrip(true)">
          <Images />{{ tr('示例素材') }}
        </button>
        <button
          v-if="ui.jobs.length"
          :class="{ selected: !demos }"
          @click="showStrip(false)"
          :aria-pressed="!demos"
        >
          <History />
          {{ railTitle }}
        </button>
        <span class="grow"></span>
        <span v-if="!folded" class="rail-index"
          >{{ railIndex ? railIndex + ' / ' : '' }}{{ railItems.length }}</span
        >
        <template v-if="(canBack || canNext) && !folded"
          ><button class="icon" :title="tr('向左滚动')" :disabled="!canBack" @click="slide(-1)">
            <ChevronLeft />
          </button>
          <button class="icon" :title="tr('向右滚动')" :disabled="!canNext" @click="slide(1)">
            <ChevronRight />
          </button> </template
        ><button
          class="icon fold-strip"
          :title="folded ? tr('展开素材栏 (G)') : tr('收起素材栏 (G)')"
          aria-controls="material-strip"
          :aria-expanded="!folded"
          @click="folded = !folded"
        >
          <ChevronDown />
        </button>
      </header>
      <div class="thumbnails" id="material-strip" v-show="!folded" ref="rail" @scroll="measure">
        <button
          v-for="r in railItems"
          :key="r.key"
          class="thumbnail"
          :aria-label="r.label"
          :class="{ current: r.active }"
          :aria-current="r.active || undefined"
          :title="r.label"
          @click="browse(r.key)"
        >
          <span class="thumb-img"
            ><img v-if="r.img" :src="r.img" alt="" loading="lazy" /><Picture v-else /><i
              v-if="r.kind === 'video'"
              ><Play fill="currentColor" /></i
          ></span>
          <span class="ellipsis">{{ r.label }}</span>
        </button>
        <button
          class="thumb-add"
          :title="tr('添加图片或视频')"
          @click="importFiles([])"
          :disabled="ui.uploading"
        >
          <Plus /><span>{{ tr('导入素材') }}</span>
        </button>
      </div>
    </section>
  </div>
</template>
