<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ref, computed, shallowRef, onMounted, onUnmounted, watch } from 'vue';
import {
  Play,
  Pause,
  ArrowLeft,
  ArrowRight,
  ArrowDown,
  ArrowUp,
  Download,
  Bookmark,
  LoaderCircle,
  RotateCcw,
} from '@lucide/vue';
import type { Task, CountLine, Frame } from '../lib/types';
import { api, asset, stamp, displayNumber, downloadCsv, crop, decision } from '../lib/api';
import { ui, closeDialog, notify, saveTask, warn } from '../lib/workspace';
import { crossings, paths, observedBoxes, trailPaths, type Crossing } from '../lib/crossings';
import Pager from './Pager.vue';
const props = defineProps<{ task: Task }>();
const t = props.task;
const w = t.width!,
  h = t.height!,
  fps = t.fps!,
  last = t.frames! - 1;
const axis = ref<CountLine['axis']>(t.counter?.axis || 'x');
const position = ref(t.counter?.position || 50);
const frame = ref(0);
const selected = ref(-1);
const clip = ref<HTMLVideoElement>();
const playing = ref(false);
const drawing = ref(false);
const loading = ref(true);
const busy = ref(false);
const showTrail = ref(true);
const error = ref('');
const page = ref(1);
const data = shallowRef<Frame[]>([]);
const tracks = computed(() => paths(data.value, t.plates));
const isX = computed(() => axis.value === 'x');
const length = computed(() => (isX.value ? w : h));
const line = computed(() => (length.value * position.value) / 100);
const crossingsAll = computed(() =>
  crossings(tracks.value, t.plates, axis.value, line.value, Math.max(2, length.value * 0.004), fps),
);
const forward = computed(() => crossingsAll.value.filter((r) => r.forward).length);
const events = computed(() => crossingsAll.value.slice((page.value - 1) * 6, page.value * 6));
const dir = (f: boolean) => (isX.value ? (f ? tr('向右') : tr('向左')) : f ? tr('向下') : tr('向上'));
const pathsSvg = computed(() => trailPaths(tracks.value, t.plates, 240));
const boxes = computed(() => observedBoxes(data.value[frame.value], t.plates, frame.value));
watch([axis, position], () => {
  page.value = 1;
  selected.value = -1;
});
let raf = 0;
function tick() {
  if (!clip.value) return;
  frame.value = Math.max(0, Math.min(last, Math.floor(clip.value.currentTime * fps + 0.0001)));
  if (playing.value) raf = requestAnimationFrame(tick);
}
function run() {
  playing.value = true;
  cancelAnimationFrame(raf);
  tick();
}
function pause() {
  playing.value = false;
  cancelAnimationFrame(raf);
}
function seek(n: number) {
  if (!clip.value) return;
  clip.value.pause();
  frame.value = n;
  clip.value.currentTime = (n + 0.15) / fps;
}
function locate(e: Crossing) {
  selected.value = e.plate.idx;
  seek(e.frame);
}
function move(e: PointerEvent) {
  if (!drawing.value || !e.isPrimary) return;
  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
  const frac = isX.value ? (e.clientX - rect.left) / rect.width : (e.clientY - rect.top) / rect.height;
  position.value = Math.min(99, Math.max(1, Math.round(frac * 100)));
}
function start(e: PointerEvent) {
  if (e.button !== 0 || !e.isPrimary) return;
  drawing.value = true;
  (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  move(e);
}
function end() {
  drawing.value = false;
}
async function load() {
  error.value = '';
  loading.value = true;
  try {
    const frames = await api<Frame[]>('jobs/' + t.id + '/assets/timeline.json');
    if (frames.length !== t.frames) throw Error(tr('检测轨迹与视频长度不符'));
    data.value = frames;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
async function keep() {
  busy.value = true;
  try {
    await saveTask(t, undefined, {
      axis: axis.value,
      position: position.value,
      version: t.counter?.version || 0,
    });
    if (ui.dialog === 'count' && ui.target?.id === t.id) closeDialog();
    notify(t.sample ? tr('示例与计数线已保存') : tr('计数线已保存'));
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
function download() {
  downloadCsv(tr('过线计数-{0}', t.id.slice(0, 8)), [
    [
      tr('文件'),
      tr('计数线方向'),
      tr('位置百分比'),
      tr('轨迹编号'),
      tr('车牌号'),
      tr('通过方向'),
      tr('时间（秒）'),
      tr('视频帧（从 1 起）'),
      tr('复核状态'),
    ],
    ...crossingsAll.value.map((e) => [
      t.name,
      isX.value ? tr('竖线') : tr('横线'),
      position.value,
      e.plate.idx + 1,
      e.plate.number,
      dir(e.forward),
      e.at.toFixed(4),
      e.frame + 1,
      decision[e.plate.decision],
    ]),
  ]);
}
onMounted(load);
onUnmounted(() => {
  pause();
});
</script>
<template>
  <div class="count-layout">
    <div class="count-left">
      <div
        class="count-media"
        :class="{ 'count-y': !isX }"
        :style="{ aspectRatio: w + '/' + h, maxWidth: 'min(100%,' + (46 * w) / h + 'vh)' }"
        @pointerdown.prevent="start"
        @pointermove="move"
        @pointerup="end"
        @pointercancel="end"
      >
        <video
          :src="asset(t, 'view.mp4')"
          muted
          playsinline
          preload="auto"
          ref="clip"
          @play="run"
          @pause="pause"
          @ended="pause"
          @error="error = tr('视频暂时无法解码')"
        ></video>
        <svg :viewBox="'0 0 ' + w + ' ' + h" :aria-label="tr('轨迹与计数线')">
          <g v-if="showTrail">
            <path
              v-for="s in pathsSvg"
              :key="s.idx"
              :d="s.d"
              fill="none"
              :stroke="s.idx === selected ? '#ffdf8f' : '#51e2d5'"
              stroke-opacity=".86"
              stroke-width="2.5"
              vector-effect="non-scaling-stroke"
            />
          </g>
          <g v-for="[idx, x, y, r, b] in boxes" :key="idx" fill="none" stroke="#58efdc" stroke-width="2">
            <rect :x="x" :y="y" :width="r - x" :height="b - y" vector-effect="non-scaling-stroke" />
            <circle
              :cx="(x + r) / 2"
              :cy="(y + b) / 2"
              :r="w * 0.006"
              fill="#58efdc"
              stroke="#102326"
              stroke-width="1"
              vector-effect="non-scaling-stroke"
            />
          </g>
          <line
            v-for="(color, i) in ['#18202b', '#ff743c']"
            :key="color"
            :x1="isX ? line : 0"
            :y1="isX ? 0 : line"
            :x2="isX ? line : w"
            :y2="isX ? h : line"
            :stroke="color"
            :stroke-width="i ? 3 : 5"
            vector-effect="non-scaling-stroke"
          />
        </svg>
        <span
          class="count-knob"
          :style="isX ? { left: position + '%', top: '12px' } : { left: '12px', top: position + '%' }"
          >{{ position }}%</span
        >
      </div>
      <div class="row count-player">
        <button class="icon" :title="tr('播放或暂停')" @click="playing ? clip?.pause() : clip?.play()">
          <Pause v-if="playing" /><Play v-else />
        </button>
        <small class="mono">{{ stamp(frame / fps, true) }}</small>
        <input
          :aria-label="tr('计数视频帧')"
          type="range"
          :min="0"
          :max="last"
          :value="frame"
          @input="seek(Number(($event.target as HTMLInputElement).value))"
        />
        <small class="mono">{{ frame + 1 }} / {{ last + 1 }}</small>
      </div>
      <div class="line-controls">
        <div class="row">
          <div class="tabs">
            <button :class="{ on: isX }" @click="axis = 'x'">{{ tr('竖线') }}</button><button
              :class="{ on: !isX }"
              @click="axis = 'y'"
            >
              {{ tr('横线') }}
            </button>
          </div>
          <label class="row"><input type="checkbox" v-model="showTrail" />{{ tr('显示轨迹') }}</label>
          <span class="grow"></span>
          <button class="icon" :title="tr('居中计数线')" @click="position = 50"><RotateCcw /></button>
        </div>
        <div class="row">
          <label for="line-pos">{{ tr('计数线位置') }}</label><input
            id="line-pos"
            type="range"
            min="1"
            max="99"
            v-model.number="position"
          /><strong>{{ position }}%</strong>
        </div>
      </div>
      <small>{{
        tr(
          '在画面上拖动橙线，建议选择固定机位。以车牌框中心穿越为准，每条轨迹只计首次通过。忽略项已排除，漏检、轨迹断开或镜头移动会影响计数。',
        )
      }}</small>
    </div>
    <div class="count-right">
      <div class="cross-stats">
        <div>
          <small>{{ tr('总计') }}</small><strong>{{ crossingsAll.length }}</strong>
        </div>
        <div>
          <small><component :is="isX ? ArrowLeft : ArrowUp" />{{ dir(false) }}</small
          ><strong>{{ crossingsAll.length - forward }}</strong>
        </div>
        <div>
          <small><component :is="isX ? ArrowRight : ArrowDown" />{{ dir(true) }}</small
          ><strong>{{ forward }}</strong>
        </div>
      </div>
      <div v-if="error" class="empty">
        <p>{{ error }}</p>
        <button class="link" @click="load">{{ tr('重试') }}</button>
      </div>
      <div v-else-if="loading" class="empty"><LoaderCircle class="spin" />{{ tr('载入轨迹') }}</div>
      <div v-else-if="!events.length" class="empty">{{ tr('未发现穿越这条线的车牌轨迹') }}</div>
      <div class="event-list" v-else>
        <small>{{ tr('点击记录可定位到过线帧') }}</small>
        <button
          v-for="e in events"
          :key="e.plate.idx"
          :class="{ on: selected === e.plate.idx }"
          @click="locate(e)"
        >
          <img class="visit-crop" :src="crop(e.plate)" alt="" />
          <span class="grow"
            ><strong>{{ displayNumber(e.plate.number) }}</strong
            ><small>{{ tr('{0} · 第 {1} 帧', stamp(e.at, true), e.frame + 1) }}</small></span
          >
          <span class="tag">{{ dir(e.forward) }}</span>
        </button>
        <Pager v-if="crossingsAll.length > 6" v-model="page" :size="6" :total="crossingsAll.length" />
      </div>
    </div>
  </div>
  <footer>
    <button class="button button--outline" :disabled="!events.length" @click="download">
      <Download />{{ tr('导出 CSV') }}</button
    ><button class="button button--primary" :disabled="busy || loading || !!error" @click="keep">
      <Bookmark />{{ t.sample ? tr('保存示例与计数线') : tr('保存计数线') }}
    </button>
  </footer>
</template>
