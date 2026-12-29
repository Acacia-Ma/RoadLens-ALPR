<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { ZoomIn, ZoomOut, Scan, Hand, Maximize, Focus, RotateCcw } from '@lucide/vue';
import { asset } from '../lib/api';
import type { Task } from '../lib/types';

const props = defineProps<{ task: Task; idx: number; modelValue: number[][]; busy: boolean }>();
const emit = defineEmits<{ 'update:modelValue': [number[][]]; moving: [boolean] }>();
const viewport = ref<HTMLDivElement>();
const width = props.task.width!,
  height = props.task.height!;
const space = ref([0, 0]);
const fit = computed(() => Math.min(space.value[0] / width, space.value[1] / height));
const zoom = ref(1);
const scale = computed(() => fit.value * zoom.value);
const offset = ref([0, 0]);
const current = ref<number[][] | null>(null);
const region = computed(() => current.value || props.modelValue);
const hand = ref(false);
const loaded = ref(false);
const selected = ref(-1);
const corners = computed(() => [tr('左上'), tr('右上'), tr('右下'), tr('左下')]);
const axes = [width, height];
const drag = ref<{
  action: 'draw' | 'move' | 'pan' | 'corner';
  id: number;
  origin: number[];
  points: number[][];
  previous: number[];
  corner: number;
} | null>(null);
const limit = (x: number, max: number) => Math.max(0, Math.min(x, max));
const view = computed(() =>
  axes.map((n, i) => (space.value[i] - n * scale.value) / 2 + offset.value[i]),
);
const style = computed(() => ({
  left: view.value[0] + 'px',
  top: view.value[1] + 'px',
  width: width * scale.value + 'px',
  height: height * scale.value + 'px',
}));
const existing = computed(() =>
  props.task.plates.filter((p) => p.idx !== props.idx && p.box && p.decision !== 'ignored'),
);
function clamp() {
  offset.value = offset.value.map((v, i) => {
    const room = Math.max(0, (axes[i] * scale.value - space.value[i]) / 2);
    return Math.max(-room, Math.min(v, room));
  });
}
function zoomTo(value: number, anchor = space.value.map((v) => v / 2)) {
  if (drag.value) return;
  const next = Math.max(1, Math.min(24, value)),
    ratio = next / zoom.value;
  offset.value = offset.value.map((v, i) => v * ratio + (anchor[i] - space.value[i] / 2) * (1 - ratio));
  zoom.value = next;
  clamp();
}
function focus() {
  if (region.value.length !== 4 || !fit.value || drag.value) return;
  const bounds = axes.map((_, i) => {
    const coords = region.value.map((p) => p[i]);
    return [Math.min(...coords), Math.max(...coords)];
  });
  zoom.value = Math.min(
    24,
    Math.max(
      1,
      Math.min(...bounds.map(([l, r], i) => space.value[i] / (Math.max(12, r - l) * 2.1 * fit.value))),
    ),
  );
  offset.value = bounds.map(([l, r], i) => ((axes[i] - l - r) * scale.value) / 2);
  clamp();
}
function cursor(e: MouseEvent) {
  const rect = viewport.value!.getBoundingClientRect();
  return [e.clientX - rect.left, e.clientY - rect.top];
}
function pixels(pos: number[]) {
  return pos.map((v, i) => Math.round(limit((v - view.value[i]) / scale.value, axes[i])));
}
function rect(a: number[], b: number[]) {
  const x = Math.min(a[0], b[0]),
    y = Math.min(a[1], b[1]),
    r = Math.max(a[0], b[0]),
    z = Math.max(a[1], b[1]);
  return [
    [x, y],
    [r, y],
    [r, z],
    [x, z],
  ];
}
function begin(e: PointerEvent) {
  if (!loaded.value || props.busy || drag.value || e.button > 1) return;
  const target = e.target as HTMLElement;
  const corner = Number(target.dataset.corner ?? -1);
  const origin = cursor(e);
  const action =
    hand.value || e.button === 1 || e.altKey
      ? 'pan'
      : corner >= 0
        ? 'corner'
        : target.dataset.move
          ? 'move'
          : 'draw';
  if (
    action === 'draw' &&
    origin.some((x, i) => x < view.value[i] || x > view.value[i] + axes[i] * scale.value)
  )
    return;
  if (action === 'corner') target.focus({ preventScroll: true });
  e.preventDefault();
  viewport.value!.setPointerCapture(e.pointerId);
  selected.value = corner;
  drag.value = {
    action,
    id: e.pointerId,
    origin,
    points: props.modelValue,
    previous: [...offset.value],
    corner,
  };
  if (action !== 'pan') emit('moving', true);
}
function move(e: PointerEvent) {
  const s = drag.value;
  if (!s || s.id !== e.pointerId) return;
  const pos = cursor(e);
  const delta = pos.map((v, i) => v - s.origin[i]);
  if (s.action === 'pan') {
    offset.value = delta.map((v, i) => v + s.previous[i]);
    clamp();
    return;
  }
  if (s.action === 'draw') {
    current.value = rect(pixels(s.origin), pixels(pos));
    return;
  }
  const shift = delta.map((v) => Math.round(v / scale.value));
  if (s.action === 'move') {
    const constrained = shift.map((v, i) => {
      const all = s.points.map((p) => p[i]);
      return Math.max(-Math.min(...all), Math.min(v, axes[i] - Math.max(...all)));
    });
    current.value = s.points.map((p) => p.map((v, i) => v + constrained[i]));
  } else
    current.value = s.points.map((p, k) =>
      k !== s.corner ? p : p.map((v, i) => limit(v + shift[i], axes[i])),
    );
}
function end(e: PointerEvent, cancel = false) {
  const s = drag.value;
  if (!s || s.id !== e.pointerId) return;
  if (!cancel) move(e);
  if (
    current.value &&
    !cancel &&
    (s.action !== 'draw' || Math.hypot(...cursor(e).map((x, i) => x - s.origin[i])) > 3)
  ) {
    emit('update:modelValue', current.value);
  }
  current.value = null;
  drag.value = null;
  if (s.action !== 'pan') emit('moving', false);
}
function adjust(e: KeyboardEvent, k: number) {
  const mapping: Record<string, number[]> = {
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0],
    ArrowUp: [0, -1],
    ArrowDown: [0, 1],
  };
  const delta = mapping[e.key];
  if (!delta || props.busy || drag.value) return;
  e.stopPropagation();
  e.preventDefault();
  emit(
    'update:modelValue',
    props.modelValue.map((p, j) =>
      k !== j ? p : p.map((v, i) => limit(v + (e.shiftKey ? 5 : 1) * delta[i], axes[i])),
    ),
  );
}
function reset() {
  zoomTo(1);
  offset.value = [0, 0];
  hand.value = false;
  selected.value = -1;
}
defineExpose({ focus, reset });
let observer: ResizeObserver;
onMounted(() => {
  let first = true;
  observer = new ResizeObserver(([e]) => {
    const { width: w, height: h } = e.contentRect;
    const oldFit = fit.value;
    space.value = [w, h];
    if (oldFit && fit.value) offset.value = offset.value.map((v) => (v * fit.value) / oldFit);
    if (first && w && h) {
      first = false;
      if (props.modelValue.length) focus();
    }
    clamp();
  });
  observer.observe(viewport.value!);
});
onUnmounted(() => observer.disconnect());
watch(
  () => props.idx,
  () => {
    selected.value = -1;
    hand.value = false;
  },
);
</script>
<template>
  <div class="region-editor">
    <div
      class="region-stage"
      :class="{ pan: hand, grabbing: drag?.action === 'pan' }"
      ref="viewport"
      @pointerdown="begin"
      @pointermove="move"
      @pointerup="end($event)"
      @pointercancel="end($event, true)"
      @lostpointercapture="end($event, true)"
      @wheel.prevent="zoomTo(zoom * ($event.deltaY < 0 ? 1.22 : 1 / 1.22), cursor($event))"
      @contextmenu.prevent
    >
      <div class="region-photo" :style="style">
        <img
          :src="asset(task, 'view.jpg')"
          :alt="tr('待框选的原图')"
          draggable="false"
          @load="loaded = true"
        />
        <svg :viewBox="'0 0 ' + width + ' ' + height" preserveAspectRatio="none" aria-hidden="true">
          <rect
            v-for="p in existing"
            :key="p.idx"
            :x="p.box![0]"
            :y="p.box![1]"
            :width="p.box![2] - p.box![0]"
            :height="p.box![3] - p.box![1]"
            vector-effect="non-scaling-stroke"
          />
          <polygon
            v-if="region.length"
            :points="region.map((p) => p.join(',')).join(' ')"
            vector-effect="non-scaling-stroke"
            data-move="1"
          />
        </svg>
        <button
          v-for="(p, i) in region"
          :key="i"
          :data-corner="i"
          :aria-label="tr('{0}角', corners[i])"
          :title="tr('{0}角，方向键微调', corners[i])"
          class="corner-pin"
          :class="{ active: selected === i }"
          :style="{ left: (p[0] * 100) / width + '%', top: (p[1] * 100) / height + '%' }"
          @focus="selected = i"
          @keydown="adjust($event, i)"
        ></button>
      </div>
      <span class="region-guide" v-if="!region.length && !drag && !hand">{{
        tr('沿车牌边缘拖出矩形')
      }}</span>
    </div>
    <div class="region-tools row">
      <button :title="tr('框选与调整')" :aria-pressed="!hand" @click="hand = false">
        <Scan /><span>{{ tr('框选') }}</span>
      </button>
      <button :title="tr('平移画面')" :aria-pressed="hand" @click="hand = !hand">
        <Hand /><span>{{ tr('平移') }}</span>
      </button>
      <span class="grow"></span>
      <button :title="tr('缩小图片')" :disabled="zoom <= 1" @click="zoomTo(zoom / 1.5)">
        <ZoomOut />
      </button>
      <span class="mono">{{ Math.round(zoom * 100) }}%</span>
      <button :title="tr('放大图片')" :disabled="zoom >= 24" @click="zoomTo(zoom * 1.5)">
        <ZoomIn />
      </button>
      <button :title="tr('适应图片')" @click="reset"><Maximize /></button>
      <button :title="tr('放大选区')" :disabled="!region.length" @click="focus"><Focus /></button>
      <button
        :title="tr('清空选区')"
        :disabled="!region.length || busy"
        @click="
          emit('update:modelValue', []);
          reset();
        "
      >
        <RotateCcw />
      </button>
    </div>
  </div>
</template>
