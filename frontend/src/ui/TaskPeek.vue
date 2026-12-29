<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, onMounted, onUnmounted, ref, shallowRef, watch, nextTick } from 'vue';
import {
  ArrowUpRight,
  Camera,
  ChevronLeft,
  ChevronRight,
  FileImage,
  Film,
  RotateCcw,
  Scan,
  X,
} from '@lucide/vue';
import { api, asset, crop, date, decision, displayNumber, plateColors, stamp, types } from '../lib/api';
import { ui, openJob, closeDialog, type TaskListState } from '../lib/workspace';
import type { Task, Frame } from '../lib/types';
import Marks from './Marks.vue';

const props = defineProps<{ list: TaskListState }>();
const order = computed(() => {
  const jobs = new Map(ui.jobs.filter((job) => job.state === 'done').map((job) => [job.id, job]));
  return props.list.ids.map((id) => jobs.get(id)).filter((job): job is Task => !!job);
});
const active = ref(props.list.opened);
const index = computed(() => order.value.findIndex((j) => j.id === active.value));
const current = computed(() => order.value[index.value]);
const loaded = shallowRef<Task>();
const frames = shallowRef<Frame[]>();
const selected = ref(-1);
const hovered = ref(-1);
const failure = ref('');
const attempt = ref(0);
const showLabels = ref(true);
const masked = computed(() => ui.mode === 'redacted');
const rail = ref<HTMLElement>();
const dialog = ref<HTMLElement>();

// Keep the list order as opened, even as queued jobs arrive. A task moved to
// the recycle bin in another window disappears without losing the next item.
watch(order, (items, previous) => {
  if (!current.value && items.length) {
    const before = previous.findIndex((j) => j.id === active.value);
    active.value = items[Math.max(0, Math.min(before, items.length - 1))].id;
  }
});
const version = computed(() => {
  const t = current.value;
  return t && [t.id, ...t.plates.map((p) => p.version)].join('/');
});
watch(
  [version, attempt],
  async (_, __, onCleanup) => {
    const job = current.value;
    loaded.value = undefined;
    frames.value = undefined;
    selected.value = hovered.value = -1;
    failure.value = '';
    if (!job) return;
    const controller = new AbortController();
    const signal = controller.signal;
    onCleanup(() => controller.abort());
    const path = 'jobs/' + job.id;
    try {
      const [detail, tracks] = await Promise.all([
        api<Task>(path, undefined, 'GET', signal),
        job.kind === 'video'
          ? api<Frame[]>(path + '/assets/timeline.json', undefined, 'GET', signal)
          : undefined,
      ]);
      if (signal.aborted) return;
      if (detail.state !== 'done' || detail.id !== job.id) throw Error(tr('该任务暂时不可预览'));
      if (detail.kind === 'video' && (!tracks || !tracks.length || tracks.length !== detail.frames))
        throw Error(tr('视频轨迹不完整'));
      if (detail.kind !== 'video' && detail.plates.some((p) => !p.box)) throw Error(tr('车牌坐标缺失'));
      frames.value = tracks;
      if (tracks) selected.value = detail.plates.find((p) => p.decision !== 'ignored')?.idx ?? -1;
      loaded.value = detail;
    } catch (e) {
      if (!signal.aborted) failure.value = (e as Error).message;
    }
  },
  { immediate: true },
);
const valid = computed(() => loaded.value?.plates.filter((p) => p.decision !== 'ignored') ?? []);
const video = computed(() => current.value?.kind === 'video');
const frame = computed(() => loaded.value?.plates[selected.value]?.frame ?? 0);
const source = computed(() => {
  const t = loaded.value;
  if (!t) return '';
  return video.value ? '/api/jobs/' + t.id + '/frames/' + frame.value + '.jpg' : asset(t, 'view.jpg');
});
function change(step: number) {
  const next = order.value[index.value + step];
  if (!next) return;
  active.value = next.id;
  dialog.value?.closest<HTMLElement>('[role="dialog"]')?.focus({ preventScroll: true });
}
let gesture: { id: number; x: number; y: number } | undefined;
function startSwipe(e: PointerEvent) {
  gesture = undefined;
  if (e.pointerType !== 'touch' || !e.isPrimary || (e.target as Element).closest('button')) return;
  gesture = { id: e.pointerId, x: e.clientX, y: e.clientY };
}
function finishSwipe(e: PointerEvent) {
  const start = gesture;
  gesture = undefined;
  if (!start || e.pointerId !== start.id) return;
  const dx = e.clientX - start.x;
  if (Math.abs(dx) >= 48 && Math.abs(dx) > Math.abs(e.clientY - start.y) * 1.5) change(dx < 0 ? 1 : -1);
}
async function select(idx: number) {
  selected.value = idx === selected.value && !video.value ? -1 : idx;
  await nextTick();
  rail.value
    ?.querySelector<HTMLElement>('[aria-pressed="true"]')
    ?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}
function open() {
  const task = current.value;
  if (!task) return;
  ui.taskList = { ...props.list, current: task.id };
  openJob(task, selected.value);
}
function shortcuts(e: KeyboardEvent) {
  if (
    e.defaultPrevented ||
    e.isComposing ||
    e.altKey ||
    e.ctrlKey ||
    e.metaKey ||
    e.shiftKey ||
    ui.dialog !== 'peek'
  )
    return;
  const isButton = e.target instanceof Element && e.target.closest('button');
  if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
    e.preventDefault();
    change(e.key === 'ArrowLeft' ? -1 : 1);
  } else if (!isButton && (e.key === 'Enter' || e.key === ' ')) {
    e.preventDefault();
    if (!e.repeat) e.key === 'Enter' ? open() : closeDialog();
  }
}
onMounted(() => window.addEventListener('keydown', shortcuts));
onUnmounted(() => window.removeEventListener('keydown', shortcuts));
</script>

<template>
  <div class="task-peek" ref="dialog">
    <header class="peek-top row">
      <i class="dialog-symbol"
        ><Film v-if="video" /><Camera v-else-if="current?.kind === 'camera'" /><FileImage v-else
      /></i>
      <div class="peek-title grow" aria-live="polite" aria-atomic="true">
        <h2 class="ellipsis" :title="current?.name">{{ current?.name || tr('快速预览') }}</h2>
        <small v-if="current" class="ellipsis"
          >{{ types[current.kind] }} · {{ current.width }} × {{ current.height
          }}<span> · {{ date(current.created) }}</span></small
        >
      </div>
      <div role="group" :aria-label="tr('切换预览任务')" class="peek-steps row" v-if="order.length > 1">
        <button
          class="icon"
          :aria-label="tr('上一项')"
          :title="tr('上一项 (←)')"
          :disabled="index <= 0"
          @click="change(-1)"
        >
          <ChevronLeft />
        </button>
        <span>{{ index + 1 }} <i>/</i> {{ order.length }}</span>
        <button
          class="icon"
          :aria-label="tr('下一项')"
          :title="tr('下一项 (→)')"
          :disabled="index >= order.length - 1"
          @click="change(1)"
        >
          <ChevronRight />
        </button>
      </div>
      <button class="icon" :title="tr('关闭')" @click="closeDialog"><X /></button>
    </header>
    <div
      class="peek-stage"
      @pointerdown="startSwipe"
      @pointerup="finishSwipe"
      @pointercancel="gesture = undefined"
      :aria-busy="!!current && !failure && !loaded"
    >
      <span v-if="!current">{{ tr('没有可预览的已完成任务') }}</span>
      <div v-else-if="failure" class="peek-error" role="alert">
        <span>{{ failure }}</span>
        <button class="button button--outline" @click="attempt++"><RotateCcw />{{ tr('重试') }}</button>
      </div>
      <div
        v-else-if="loaded"
        class="peek-media"
        :key="source"
        :style="{ '--ratio': (loaded.width || 1) / (loaded.height || 1) }"
      >
        <img
          :src="source"
          draggable="false"
          :alt="tr('任务预览')"
          @error="failure = tr('无法载入预览画面')"
        />
        <Marks
          :plates="loaded.plates"
          :width="loaded.width!"
          :height="loaded.height!"
          :locations="frames?.[frame]"
          :mode="masked ? 'redacted' : showLabels ? 'annotated' : 'original'"
          :selected="selected"
          :hovered="hovered"
          @pick="select"
          @highlight="hovered = $event"
        />
      </div>
      <span v-else role="status">{{ tr('正在载入画面…') }}</span>
      <span class="peek-time" v-if="video && loaded && !failure">
        <Film />{{ tr('第 {0} 帧 · {1}', frame + 1, stamp(frame / (loaded.fps || 25), true)) }}
      </span>
      <button
        class="peek-marks"
        v-if="!masked && valid.length && !failure"
        :aria-pressed="showLabels"
        :title="showLabels ? tr('隐藏标注') : tr('显示标注')"
        @click="showLabels = !showLabels"
      >
        <Scan />{{ tr('标注') }}
      </button>
    </div>
    <div v-if="current" class="peek-bottom">
      <div class="peek-results" ref="rail" :aria-label="tr('有效车牌')">
        <small v-if="masked">{{ tr('仅遮挡已检测区域') }}</small>
        <template v-else-if="valid.length">
          <button
            v-for="plate in valid"
            :key="plate.idx"
            :class="{ 'is-hovered': hovered === plate.idx }"
            :aria-pressed="selected === plate.idx"
            :title="video ? tr('查看该车牌的代表帧') : tr('在画面中定位')"
            @click="select(plate.idx)"
            @pointerenter="hovered = plate.idx"
            @pointerleave="hovered = -1"
          >
            <img :src="crop(plate)" loading="lazy" alt="" />
            <span
              ><strong>{{ displayNumber(plate.number) }}</strong>
              <small
                ><i :style="{ background: plateColors[plate.color] }" />{{ tr(plate.color) }} ·
                {{ decision[plate.decision] }}</small
              ></span
            >
          </button>
        </template>
        <small v-else-if="loaded">{{ tr('无有效车牌') }}</small>
      </div>
      <button class="button button--primary" :title="tr('打开工作台 (Enter)')" @click="open">
        {{ tr('打开工作台') }} <ArrowUpRight />
      </button>
    </div>
  </div>
</template>
