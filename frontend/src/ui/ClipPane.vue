<script setup lang="ts">
import { sampleTitle, tr } from '../lib/i18n';

import { ask } from '../lib/confirmation';
import { computed, ref, onMounted, onBeforeUnmount, shallowRef } from 'vue';
import {
  Download,
  Play,
  Pause,
  StepBack,
  StepForward,
  RotateCcw,
  LoaderCircle,
  Shield,
  ScanLine,
  Scissors,
  Undo2,
  SquareDashed,
  Flag,
} from '@lucide/vue';
import type { Box, Frame, Task, ClipPreview } from '../lib/types';
import { asset, api, render, stamp } from '../lib/api';
import { ui, closeDialog, notify, warn } from '../lib/workspace';
import { useMasks } from '../lib/useMasks';
import Marks from './Marks.vue';
const props = defineProps<{ task: Task; selection: ClipPreview }>();
const t = props.task,
  s = props.selection,
  w = t.width!,
  h = t.height!,
  fps = t.fps!,
  length = t.frames!;
const movie = ref<HTMLVideoElement>(),
  timeline = shallowRef<Frame[]>([]);
const failure = ref(''),
  mode = ref<'redacted' | 'annotated'>('redacted');
const first = ref(s.start + 1),
  last = ref(s.end),
  cursor = ref(s.at),
  playing = ref(false),
  ready = ref(false),
  saving = ref(false);
const shields = ref<Box[]>([]);
const { all, down, move, finish, clear } = useMasks(
  shields,
  w,
  h,
  () => saving.value || mode.value !== 'redacted',
);
const loaded = computed(() => ready.value && timeline.value.length === length && !failure.value);
const valid = computed(
  () =>
    Number.isInteger(first.value) &&
    Number.isInteger(last.value) &&
    first.value >= 1 &&
    last.value <= length &&
    first.value <= last.value,
);
const visible = computed(() => cursor.value >= first.value - 1 && cursor.value < last.value);
const duration = computed(() => (valid.value ? (last.value - first.value + 1) / fps : 0));
const style = computed(() =>
  valid.value
    ? {
        left: ((first.value - 1) / length) * 100 + '%',
        width: ((last.value - first.value + 1) / length) * 100 + '%',
      }
    : { display: 'none' },
);
const time = (n: number) => stamp(n / fps, true);
let raf = 0;
function pause() {
  movie.value?.pause();
  playing.value = false;
  cancelAnimationFrame(raf);
}
function position(n: number) {
  cursor.value = Math.min(length - 1, Math.max(0, n));
  if (movie.value && ready.value) movie.value.currentTime = (cursor.value + 0.15) / fps;
}
function seek(n: number) {
  pause();
  position(n);
}
function captureStart() {
  pause();
  first.value = cursor.value + 1;
  if (!valid.value) last.value = first.value;
}
function captureEnd() {
  pause();
  last.value = cursor.value + 1;
  if (!valid.value) first.value = last.value;
}
function tick() {
  const v = movie.value;
  if (!v || v.paused || !playing.value) return;
  const frame = Math.min(length - 1, Math.floor(v.currentTime * fps + 0.0001));
  if (!valid.value || frame >= last.value - 1) {
    seek(valid.value ? last.value - 1 : frame);
    return;
  }
  cursor.value = frame;
  raf = requestAnimationFrame(tick);
}
function toggle() {
  if (playing.value) {
    pause();
    return;
  }
  if (!movie.value || !valid.value || !loaded.value) return;
  if (first.value === last.value) {
    seek(first.value - 1);
    return;
  }
  if (!visible.value || cursor.value === last.value - 1 || cursor.value === s.at)
    position(first.value - 1);
  void movie.value
    .play()
    .then(() => {
      if (!movie.value || movie.value.paused) return;
      playing.value = true;
      cancelAnimationFrame(raf);
      tick();
    })
    .catch((e) => {
      if (e.name !== 'AbortError') warn(e);
    });
}
function reset() {
  first.value = s.start + 1;
  last.value = s.end;
  seek(s.at);
}
function boundary(start: boolean) {
  pause();
  if (valid.value) position(start ? first.value - 1 : last.value - 1);
}
function key(e: KeyboardEvent) {
  if (
    ui.dialog !== 'clip' ||
    e.ctrlKey ||
    e.metaKey ||
    e.altKey ||
    e.isComposing ||
    !loaded.value ||
    (e.target as HTMLElement)?.matches('input:not([type=range]),textarea,select')
  )
    return;
  if (e.code === 'KeyI' && !saving.value) captureStart();
  else if (e.code === 'KeyO' && !saving.value) captureEnd();
  else if (e.code === 'Comma' || e.code === 'ArrowLeft') seek(cursor.value - 1);
  else if (e.code === 'Period' || e.code === 'ArrowRight') seek(cursor.value + 1);
  else if (e.code === 'Space' && !(e.target as HTMLElement)?.closest('button')) toggle();
  else return;
  e.preventDefault();
}
function maskDown(e: PointerEvent) {
  if (mode.value === 'redacted') {
    pause();
    down(e);
  }
}
async function save() {
  if (!valid.value || !loaded.value || saving.value) return;
  pause();
  if (
    mode.value === 'annotated' &&
    !(await ask({
      tone: 'privacy',
      title: tr('下载标注片段？'),
      message: tr('标注片段会显示原始画面和车牌号码。如需隐藏号码，请返回选择遮挡片段。'),
      detail: tr('{0} · 第 {1}–{2} 帧', sampleTitle(t), first.value, last.value),
      action: tr('下载片段'),
    }))
  )
    return;
  saving.value = true;
  try {
    const track = s.tracks?.[0];
    const plate = track && t.plates[track[0]];
    const checks =
      plate && first.value <= plate.last! + 1 && last.value > plate.first! ? s.tracks : undefined;
    await render(t, mode.value, mode.value === 'redacted' ? shields.value : [], {
      start: first.value - 1,
      end: last.value,
      tracks: checks,
    });
    if (ui.dialog === 'clip' && ui.excerpt === s) closeDialog();
    notify(tr('片段已导出'));
  } catch (e) {
    warn(e);
  } finally {
    saving.value = false;
  }
}
onMounted(async () => {
  window.addEventListener('keydown', key);
  try {
    const data = await api<Frame[]>('jobs/' + t.id + '/assets/timeline.json');
    if (data.length !== length) throw Error(tr('轨迹长度与视频不一致'));
    timeline.value = data;
  } catch (e) {
    failure.value = (e as Error).message;
  }
});
onBeforeUnmount(() => {
  pause();
  window.removeEventListener('keydown', key);
});
</script>
<template>
  <div class="clip-head row">
    <strong class="ellipsis">{{ sampleTitle(t) }}</strong>
    <small>{{ tr('{0} 帧 · {1} FPS', length, Number(fps.toFixed(3))) }}</small>
  </div>
  <div class="clip-shell">
    <section class="clip-left">
      <div class="clip-player">
        <div
          class="clip-media"
          :class="{ painting: mode === 'redacted' }"
          :style="{ width: 'min(100%,' + (45 * w) / h + 'dvh)', aspectRatio: w + '/' + h }"
          @pointerdown.prevent="maskDown"
          @pointermove="move"
          @pointerup="finish"
          @pointercancel="clear"
        >
          <video
            ref="movie"
            :src="asset(t, 'view.mp4')"
            muted
            playsinline
            preload="auto"
            @loadedmetadata="
              ready = true;
              position(s.at);
            "
            @error="failure = tr('无法打开视频，请检查原任务')"
            @ended="seek(valid ? last - 1 : length - 1)"
          ></video>
          <Marks
            v-if="loaded"
            :width="w"
            :height="h"
            :plates="t.plates"
            :locations="timeline[cursor] || []"
            :mode="mode"
            :selected="-1"
          />
          <svg v-if="s.line || s.zone" viewBox="0 0 10000 10000" preserveAspectRatio="none">
            <polygon
              v-if="s.zone"
              :points="s.zone.points.map((p) => p.join(',')).join(' ')"
              fill="#ff793d19"
              stroke="#ff793d"
              stroke-width="2"
              vector-effect="non-scaling-stroke"
            />
            <line
              v-if="s.line"
              :x1="s.line.axis === 'x' ? s.line.position * 100 : 0"
              :x2="s.line.axis === 'x' ? s.line.position * 100 : 10000"
              :y1="s.line.axis === 'y' ? s.line.position * 100 : 0"
              :y2="s.line.axis === 'y' ? s.line.position * 100 : 10000"
              stroke="#ff7b39"
              stroke-dasharray="6 3"
              stroke-width="2"
              vector-effect="non-scaling-stroke"
            />
          </svg>
          <template v-if="mode === 'redacted'">
            <i
              v-for="([x, y, r, b], i) in all"
              :key="i"
              :style="{
                left: (x / w) * 100 + '%',
                top: (y / h) * 100 + '%',
                width: ((r - x) / w) * 100 + '%',
                height: ((b - y) / h) * 100 + '%',
              }"
            ></i>
          </template>
          <span v-if="!loaded" class="clip-cover">{{ failure || tr('正在加载画面与轨迹…') }}</span>
        </div>
        <div class="clip-controls">
          <div class="clip-track">
            <div class="clip-rail">
              <span :style="style"></span><i :style="{ left: ((s.at + 0.5) / length) * 100 + '%' }"></i>
            </div>
            <input
              type="range"
              min="0"
              :max="length - 1"
              :value="cursor"
              :aria-label="tr('剪辑播放位置')"
              @input="seek(Number(($event.target as HTMLInputElement).value))"
            />
          </div>
          <div class="row">
            <button
              class="icon"
              :title="playing ? tr('暂停片段') : tr('预览选段')"
              @click="toggle"
              :disabled="!loaded || !valid"
            >
              <Pause v-if="playing" /><Play v-else />
            </button>
            <button class="icon" :title="tr('剪辑上一帧')" @click="seek(cursor - 1)" :disabled="!cursor">
              <StepBack />
            </button>
            <button
              class="icon"
              :title="tr('剪辑下一帧')"
              @click="seek(cursor + 1)"
              :disabled="cursor === length - 1"
            >
              <StepForward />
            </button>
            <span class="mono clip-now" :class="{ outside: !visible }">{{
              tr('第 {0} 帧', cursor + 1)
            }}</span>
            <span class="grow"></span>
            <span class="mono clip-clock">{{ time(cursor) }} / {{ time(length) }}</span>
          </div>
        </div>
      </div>
      <div class="clip-hint row">
        <button class="link" @click="seek(s.at)"><Flag />{{ s.caption || tr('回到初始位置') }}</button
        ><small v-if="s.line || s.zone">{{ tr('参考线仅在预览中显示') }}</small
        ><small v-else>{{ tr('← → 逐帧调整 · I 起点 · O 终点') }}</small>
      </div>
    </section>
    <section class="clip-options">
      <div class="row">
        <h2 class="row"><Scissors />{{ tr('剪辑范围') }}</h2>
        <span class="grow"></span
        ><button class="link" @click="reset" :disabled="saving">
          <RotateCcw />{{ tr('重置范围') }}
        </button>
      </div>
      <div class="clip-bounds">
        <label
          >{{ tr('起始帧')
          }}<input
            class="input"
            type="number"
            min="1"
            :max="length"
            :aria-label="tr('剪辑起始帧')"
            v-model.number="first"
            @input="pause"
            @change="boundary(true)"
            :disabled="saving"
        /></label>
        <label
          >{{ tr('结束帧')
          }}<input
            class="input"
            type="number"
            min="1"
            :max="length"
            :aria-label="tr('剪辑结束帧')"
            v-model.number="last"
            @input="pause"
            @change="boundary(false)"
            :disabled="saving"
        /></label>
        <button class="button button--outline" @click="captureStart" :disabled="saving">
          {{ tr('设为起点') }} <kbd class="kbd">I</kbd>
        </button>
        <button class="button button--outline" @click="captureEnd" :disabled="saving">
          {{ tr('设为终点') }} <kbd class="kbd">O</kbd>
        </button>
      </div>
      <div v-if="valid" class="clip-length row">
        <strong>{{ tr('{0} 秒', duration.toFixed(2)) }}</strong><small>{{
          tr('共 {0} 帧 · 包含首尾帧', last - first + 1)
        }}</small>
      </div>
      <small v-else class="caution">{{
        tr('请输入 1 至 {0} 的整数，起始帧不能大于结束帧。', length)
      }}</small>
      <div class="clip-output row">
        <button :aria-pressed="mode === 'redacted'" :disabled="saving" @click="mode = 'redacted'">
          <Shield />{{ tr('遮挡片段') }}
        </button>
        <button :aria-pressed="mode === 'annotated'" :disabled="saving" @click="mode = 'annotated'">
          <ScanLine />{{ tr('标注片段') }}
        </button>
      </div>
      <template v-if="mode === 'redacted'">
        <div class="clip-manual row">
          <SquareDashed />{{ tr('补充遮挡 ({0})', shields.length) }}<span class="grow"></span
          ><button class="link" :disabled="!shields.length || saving" @click="shields.pop()">
            <Undo2 />{{ tr('撤销') }}
          </button>
        </div>
        <small>{{
          tr('拖动画面补画矩形，固定遮挡整个片段。已检测框包含忽略项，分享前仍需逐帧检查是否漏检。')
        }}</small>
      </template>
      <small v-else class="caution">{{ tr('保留原始画面，显示当前复核号码。不会应用遮挡框。') }}</small>
      <button class="button button--primary" :disabled="!loaded || !valid || saving" @click="save">
        <LoaderCircle class="spin" v-if="saving" /><Download v-else />{{
          saving ? tr('正在生成…') : tr('下载片段 MP4')
        }}
      </button>
      <small class="clip-foot">{{ tr('无声 H.264 · 保留视频帧率') }}</small>
    </section>
  </div>
</template>
