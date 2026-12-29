<script setup lang="ts">
import { tr, systemText } from '../lib/i18n';

import { computed, ref, watch, onMounted, onUnmounted, nextTick } from 'vue';
import {
  Minus,
  Plus,
  Maximize2,
  Minimize2,
  Scan,
  Play,
  Pause,
  LoaderCircle,
  RotateCcw,
  TriangleAlert,
  Image as Picture,
  ScanLine,
  Shield,
  Camera,
  StepBack,
  StepForward,
  Scissors,
} from '@lucide/vue';
import { asset, api, pending, stamp } from '../lib/api';
import { cancel, engine, retry, ui, warn, modal, openClip } from '../lib/workspace';
import type { Frame, Task, Mode } from '../lib/types';
import Marks from './Marks.vue';
const props = defineProps<{ job: Task | null; example?: string; selected: number; hovered?: number }>();
const emit = defineEmits<{ pick: [idx: number]; highlight: [idx: number] }>();
const modes = computed(
  () =>
    [
      ['original', tr('原图'), Picture],
      ['annotated', tr('标注'), ScanLine],
      ['redacted', tr('遮挡'), Shield],
    ] as const,
);
const container = ref<HTMLElement>();
const stage = ref<HTMLElement>();
const video = ref<HTMLVideoElement>();
const width = ref(0),
  height = ref(0);
const zoom = ref(1),
  left = ref(0),
  top = ref(0);
const fullscreen = ref(false),
  playing = ref(false),
  time = ref(0);
const frames = ref<Frame[] | null>(null);
const failed = ref('');
const isVideo = computed(() => props.job?.kind === 'video');
const ready = computed(() => props.job?.state === 'done');
const source = computed(() => {
  const job = props.job;
  if (ui.mode === 'redacted' && !ready.value) return '';
  if (job && ready.value) return asset(job, isVideo.value ? 'view.mp4' : 'view.jpg');
  if (
    props.example &&
    !isVideo.value &&
    ui.system?.examples.find((e) => e.id === props.example)?.kind === 'image'
  )
    return '/api/examples/' + props.example;
  return '';
});
const fps = computed(() => props.job?.fps || 25);
const speed = ref(1);
const lastFrame = computed(() => Math.max(0, (props.job?.frames ?? 1) - 1));
const frameIndex = computed(() =>
  Math.min(lastFrame.value, Math.max(0, Math.floor(time.value * fps.value + 0.0001))),
);
function stepTo(n: number) {
  video.value?.pause();
  seek((Math.min(lastFrame.value, Math.max(0, n)) + 0.15) / fps.value);
}
watch(speed, (rate) => {
  if (video.value) video.value.playbackRate = rate;
});
async function startClip() {
  if (!video.value || !props.job || !ready.value || failed.value || !frames.value) return;
  const job = props.job,
    at = frameIndex.value,
    extra = Math.round(fps.value * 2);
  stepTo(at);
  if (fullscreen.value) await toggleFull();
  if (props.job?.id === job.id)
    openClip(job, {
      start: Math.max(0, at - extra),
      end: Math.min(lastFrame.value + 1, at + extra + 1),
      at,
    });
}
async function takeFrame() {
  if (!video.value || !props.job || !ready.value || failed.value || ui.mode === 'redacted') return;
  const job = props.job;
  ui.snapshotFrame = frameIndex.value;
  stepTo(ui.snapshotFrame);
  if (fullscreen.value) await toggleFull();
  if (props.job?.id === job.id) modal('frame', job);
}
const current = computed(() =>
  isVideo.value
    ? frames.value?.[Math.min(frameIndex.value, (frames.value?.length || 1) - 1)] || []
    : undefined,
);
const size = computed(() => {
  const w = props.job?.width || 16,
    h = props.job?.height || 9;
  const scale = Math.min(width.value / w, height.value / h);
  return { w: w * scale, h: h * scale };
});
const position = computed(() => ({
  width: size.value.w + 'px',
  height: size.value.h + 'px',
  transform: 'translate(' + left.value + 'px,' + top.value + 'px) scale(' + zoom.value + ')',
  '--inv': 1 / zoom.value,
}));
const waiting = computed(() => !failed.value && (ui.loading || !props.job || pending(props.job)));
const paused = computed(() => !!(ui.schedule.paused && props.job && pending(props.job)));
const waitingText = computed(() => {
  if (isVideo.value && ready.value && !frames.value) return tr('正在载入视频轨迹');
  if (props.job?.state === 'cancelling') return tr('正在停止');
  if (paused.value && props.job)
    return ui.schedule.held === props.job.id ? tr('识别已暂停') : tr('队列已暂停');
  if (props.job?.state === 'queued') return tr('已排队，等待识别');
  if (engine.value?.state === 'loading') return tr('正在加载 YOLO26 模型，首次启动需要一些时间');
  if (isVideo.value && props.job?.total)
    return tr('正在分析视频 · {0} / {1} 帧', props.job.processed, props.job.total);
  return tr('正在识别');
});
let observer: ResizeObserver;
let anchor: { x: number; y: number } | null = null;
let callback = 0;
let videoCallback = 0;

function clamp() {
  const dx = Math.max(0, (size.value.w * zoom.value - width.value) / 2);
  const dy = Math.max(0, (size.value.h * zoom.value - height.value) / 2);
  left.value = Math.min(dx, Math.max(-dx, left.value));
  top.value = Math.min(dy, Math.max(-dy, top.value));
}
// Retain the scene coordinate under the cursor. Toolbar zoom uses the viewport centre.
function scale(value: number, at?: MouseEvent) {
  const next = Math.min(5, Math.max(1, value));
  const ratio = next / zoom.value;
  const rect = stage.value?.getBoundingClientRect();
  const x = at && rect ? at.clientX - rect.left - rect.width / 2 : 0;
  const y = at && rect ? at.clientY - rect.top - rect.height / 2 : 0;
  left.value = x + (left.value - x) * ratio;
  top.value = y + (top.value - y) * ratio;
  zoom.value = next;
  clamp();
}
function doubleClick(e: MouseEvent) {
  if (!isVideo.value && ready.value && !(e.target as Element).closest('button')) {
    if (zoom.value > 1) reset();
    else scale(2.5, e);
  }
}
function reset() {
  scale(1);
  left.value = 0;
  top.value = 0;
}
function pointerDown(e: PointerEvent) {
  if (!e.isPrimary || e.button !== 0 || zoom.value <= 1 || (e.target as Element).closest('button'))
    return;
  anchor = { x: e.clientX - left.value, y: e.clientY - top.value };
  stage.value?.setPointerCapture(e.pointerId);
}
function pointerMove(e: PointerEvent) {
  if (!anchor || !e.isPrimary) return;
  left.value = e.clientX - anchor.x;
  top.value = e.clientY - anchor.y;
  clamp();
}
function wheel(e: WheelEvent) {
  if (e.ctrlKey || e.metaKey || fullscreen.value) {
    e.preventDefault();
    if (e.deltaY) scale(zoom.value + (e.deltaY < 0 ? 0.25 : -0.25), e);
  }
}
function goToPlate(idx: number) {
  const p = props.job?.plates[idx];
  if (!p) return;
  if (video.value && typeof p.frame === 'number') {
    video.value.pause();
    seek((p.frame + 0.15) / fps.value);
  }
  const track = current.value?.find((row) => row[0] === idx);
  const box = track ? track.slice(1) : p.box;
  if (box && zoom.value > 1) {
    const [x, y, r, b] = box;
    left.value = (0.5 - (x + r) / (2 * (props.job?.width || 1))) * size.value.w * zoom.value;
    top.value = (0.5 - (y + b) / (2 * (props.job?.height || 1))) * size.value.h * zoom.value;
    clamp();
  }
}
function zoomToPlate(idx: number) {
  if (!ready.value || !props.job?.plates[idx]) return;
  if (props.selected === idx && zoom.value > 1) {
    reset();
    return;
  }
  scale(3);
  goToPlate(idx);
  const bounds = stage.value?.getBoundingClientRect();
  if (bounds && (bounds.top < 48 || bounds.bottom > window.innerHeight))
    stage.value?.scrollIntoView({ block: 'center' });
}
function seek(value: number) {
  if (!video.value || !Number.isFinite(value)) return;
  time.value = value;
  video.value.currentTime = value;
}
function compare(frame: number) {
  if (video.value) {
    video.value.pause();
    ui.mode = 'original';
    seek((frame + 0.15) / fps.value);
  }
}
function toggleVideo() {
  const media = video.value;
  if (!media) return;
  if (media.paused) media.play().catch(() => warn(tr('无法播放，请检查浏览器的视频解码支持')));
  else media.pause();
}
function syncFrame() {
  const media = video.value;
  if (!media) return;
  if (typeof media.requestVideoFrameCallback === 'function') {
    if (videoCallback) media.cancelVideoFrameCallback(videoCallback);
    videoCallback = media.requestVideoFrameCallback((_, info) => {
      videoCallback = 0;
      if (media !== video.value || media.paused) return;
      time.value = info.mediaTime;
      syncFrame();
    });
  } else update();
}
function update() {
  const media = video.value;
  if (!media) return;
  cancelAnimationFrame(callback);
  time.value = media.currentTime;
  if (!media.paused && typeof media.requestVideoFrameCallback !== 'function')
    callback = requestAnimationFrame(update);
}
function start() {
  playing.value = true;
  cancelAnimationFrame(callback);
  syncFrame();
}
function stop() {
  playing.value = false;
  cancelAnimationFrame(callback);
  if (videoCallback) video.value?.cancelVideoFrameCallback(videoCallback);
  videoCallback = 0;
  update();
}
function loaded() {
  if (video.value) video.value.playbackRate = speed.value;
  if (ui.page === 'desk' && ui.initialFrame >= 0 && ui.initialFrame <= lastFrame.value)
    stepTo(ui.initialFrame);
  else if (props.selected >= 0) goToPlate(props.selected);
}
async function toggleFull() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else if (container.value?.requestFullscreen) await container.value.requestFullscreen();
    else fullscreen.value = !fullscreen.value;
  } catch {
    fullscreen.value = !fullscreen.value;
  }
}
function syncFull() {
  fullscreen.value = document.fullscreenElement === container.value;
}
watch(
  () => ui.dialog,
  (kind) => {
    if (!kind) return;
    video.value?.pause();
    if (!document.fullscreenElement) fullscreen.value = false;
  },
);
function setMode(mode: Mode) {
  ui.mode = mode;
}
function keyboard(e: KeyboardEvent) {
  if (
    ui.dialog ||
    ui.sidebar ||
    e.isComposing ||
    e.keyCode === 229 ||
    e.ctrlKey ||
    e.metaKey ||
    e.altKey ||
    (e.target as Element)?.matches('input,textarea,select')
  )
    return;
  if (e.key === 'Escape' && fullscreen.value) {
    e.preventDefault();
    if (document.fullscreenElement === container.value) void toggleFull();
    else fullscreen.value = false;
  }
  if (isVideo.value && ready.value) {
    if (e.code === 'Comma' || e.code === 'Period') {
      e.preventDefault();
      stepTo(frameIndex.value + (e.code === 'Comma' ? -1 : 1));
    }
    if (e.key.toLowerCase() === 's' && ui.mode !== 'redacted') void takeFrame();
    if (e.key.toLowerCase() === 'x' && !e.repeat) void startClip();
  }
  if (e.key.toLowerCase() === 'f' && !ready.value) return;
  if (e.key === '+' || e.key === '=') scale(zoom.value + 0.25);
  if (e.key === '-') scale(zoom.value - 0.25);
  if (e.key === '0') reset();
  if (e.key.toLowerCase() === 'f' && !e.repeat) void toggleFull();
  if (e.code === 'Space' && !(e.target as Element)?.closest('button,a')) {
    e.preventDefault();
    if (isVideo.value) toggleVideo();
    else if (ui.mode !== 'redacted') setMode(ui.mode === 'original' ? 'annotated' : 'original');
  }
}
async function loadTimeline() {
  failed.value = '';
  if (!props.job || !ready.value || !isVideo.value) return;
  try {
    const data = await api<Frame[]>('jobs/' + props.job.id + '/assets/timeline.json');
    if (data.length !== props.job.frames) throw Error(tr('视频轨迹不完整'));
    frames.value = data;
  } catch (e) {
    failed.value = (e as Error).message;
  }
}
watch(() => props.job?.state, loadTimeline, { immediate: true });
onMounted(() => {
  observer = new ResizeObserver(([entry]) => {
    const before = size.value;
    width.value = entry.contentRect.width;
    height.value = entry.contentRect.height;
    if (zoom.value > 1 && before.w && before.h) {
      left.value *= size.value.w / before.w;
      top.value *= size.value.h / before.h;
    }
    clamp();
  });
  if (stage.value) observer.observe(stage.value);
  document.addEventListener('fullscreenchange', syncFull);
  window.addEventListener('keydown', keyboard);
  nextTick(reset);
});
onUnmounted(() => {
  cancelAnimationFrame(callback);
  if (videoCallback) video.value?.cancelVideoFrameCallback(videoCallback);
  observer?.disconnect();
  document.removeEventListener('fullscreenchange', syncFull);
  window.removeEventListener('keydown', keyboard);
});
function currentSourceIndex() {
  video.value?.pause();
  return (props.job?.segment?.start || 0) + Math.max(0, frameIndex.value);
}
defineExpose({ goToPlate, compare, currentSourceIndex, fullscreen, zoomToPlate });
</script>

<template>
  <section class="viewer" ref="container" :class="{ fullscreen, video: isVideo }">
    <div
      ref="stage"
      class="viewport"
      :class="{ pan: zoom > 1 }"
      @pointerdown="pointerDown"
      @pointermove="pointerMove"
      @pointerup="anchor = null"
      @pointercancel="anchor = null"
      @lostpointercapture="anchor = null"
      @dblclick="doubleClick"
      @wheel="wheel"
    >
      <div v-if="source && !failed && (!isVideo || frames)" class="scene" :style="position">
        <video
          v-if="isVideo"
          ref="video"
          :src="source"
          playsinline
          muted
          preload="auto"
          disablepictureinpicture
          @loadedmetadata="loaded"
          @click="zoom === 1 && toggleVideo()"
          @play="start"
          @pause="stop"
          @seeked="update"
          @error="failed = tr('浏览器无法播放此视频')"
        ></video>
        <img
          v-else
          :src="source"
          :alt="tr('车牌识别画面')"
          draggable="false"
          @error="failed = tr('图片加载失败')"
        />
        <Marks
          v-if="job && ready"
          :plates="job.plates"
          :locations="current"
          :width="job.width!"
          :height="job.height!"
          :mode="ui.mode"
          :selected="selected"
          :hovered="hovered"
          @highlight="emit('highlight', $event)"
          @pick="emit('pick', $event)"
        />
      </div>
      <div v-if="failed || job?.state === 'failed' || job?.state === 'cancelled'" class="cover">
        <TriangleAlert /><strong>{{ systemText(failed || job?.error) || tr('任务已取消') }}</strong>
        <button v-if="job" class="button" @click="retry(job).catch(warn)">
          <RotateCcw />{{ tr('重新识别') }}
        </button>
      </div>
      <div v-else-if="waiting || (isVideo && !frames)" class="cover pending">
        <i class="wait-symbol" aria-hidden="true"
          ><Pause v-if="paused" /><LoaderCircle v-else class="spin"
        /></i>
        <span role="status">{{ waitingText }}</span>
        <progress
          v-if="job?.total && !ready"
          :aria-label="tr('任务进度')"
          :value="job.processed"
          :max="job.total"
        ></progress>
        <button class="button" v-if="job && !job.sample" @click="cancel(job)">
          {{ tr('取消任务') }}
        </button>
      </div>
      <span v-else-if="ui.mode === 'redacted'" class="mask-note"
        ><Shield />{{ tr('仅遮挡已检测区域') }}</span
      >
    </div>
    <div v-if="isVideo && ready" class="transport">
      <button class="icon" :title="playing ? tr('暂停') : tr('播放')" @click="toggleVideo">
        <Pause v-if="playing" /><Play v-else />
      </button>
      <span>{{ stamp(time) }}</span>
      <div class="seek">
        <input
          type="range"
          :max="job?.duration"
          min="0"
          :step="1 / fps"
          :value="time"
          :aria-label="tr('播放进度')"
          @input="seek(Number(($event.target as HTMLInputElement).value))"
        />
        <i
          v-for="p in job?.plates"
          :key="p.idx"
          :style="{ left: ((p.at || 0) / (job?.duration || 1)) * 100 + '%' }"
        ></i>
      </div>
      <span>{{ stamp(job?.duration) }}</span>
      <div class="frame-transport row">
        <button
          class="icon"
          :title="tr('上一帧')"
          :disabled="!frameIndex"
          @click="stepTo(frameIndex - 1)"
        >
          <StepBack />
        </button>
        <span class="frame-index">{{ tr('第 {0} 帧', frameIndex + 1) }}</span>
        <button
          class="icon"
          :title="tr('下一帧')"
          :disabled="frameIndex >= lastFrame"
          @click="stepTo(frameIndex + 1)"
        >
          <StepForward />
        </button>
        <select v-model="speed" :aria-label="tr('播放倍速')">
          <option v-for="rate in [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2]" :key="rate" :value="rate">
            {{ rate }}×
          </option>
        </select>
        <button
          class="frame-take"
          :title="ui.mode === 'redacted' ? tr('切换到原片或标注模式后可截帧') : tr('视频截帧')"
          :disabled="ui.mode === 'redacted' || !frames || !!failed"
          @click="takeFrame"
        >
          <Camera /><span>{{ tr('截帧') }}</span>
        </button>
        <button
          class="frame-clip"
          :title="tr('剪辑片段')"
          :disabled="!frames || !!failed"
          @click="startClip"
        >
          <Scissors /><span>{{ tr('剪辑') }}</span>
        </button>
      </div>
    </div>
    <div class="view-tools">
      <div class="mode-switch" role="group" :aria-label="tr('画面显示模式')">
        <button
          v-for="[id, name, icon] in modes"
          :key="id"
          :class="{ active: ui.mode === id }"
          :aria-pressed="ui.mode === id"
          :disabled="!ready"
          @click="setMode(id)"
        >
          <component :is="icon" />{{ isVideo && id === 'original' ? tr('原片') : name }}
        </button>
      </div>
      <span class="grow"></span>
      <button class="icon" :title="tr('缩小 (-)')" :disabled="zoom === 1" @click="scale(zoom - 0.25)">
        <Minus />
      </button>
      <button class="zoom mono" :title="tr('重置比例')" @click="reset">
        {{ Math.round(zoom * 100) }}%
      </button>
      <button class="icon" :title="tr('放大 (+)')" :disabled="zoom === 5" @click="scale(zoom + 0.25)">
        <Plus />
      </button>
      <span class="tool-separator"></span>
      <button class="icon fit" :title="tr('适应画面 (0)')" @click="reset"><Scan /></button>
      <button
        class="icon"
        :title="fullscreen ? tr('退出全屏 (F)') : tr('全屏 (F)')"
        :aria-pressed="fullscreen"
        @click="toggleFull"
      >
        <Minimize2 v-if="fullscreen" /><Maximize2 v-else />
      </button>
    </div>
  </section>
</template>
