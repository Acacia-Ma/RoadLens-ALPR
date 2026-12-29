<script setup lang="ts">
import { sampleTitle, tr } from '../lib/i18n';

import ThresholdControl from './ThresholdControl.vue';
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue';
import {
  ArrowLeft,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Focus,
  LoaderCircle,
  ScanSearch,
  SunMedium,
  Undo2,
  Check,
  TriangleAlert,
  Clapperboard,
  Clock3,
  Images,
  SlidersHorizontal,
  BookmarkPlus,
} from '@lucide/vue';
import type { Profile, Segment, Box, Task, Plate } from '../lib/types';
import { api, displayNumber, percent } from '../lib/api';
import {
  copyProfile,
  focusStyle,
  methods,
  stamp,
  validFocus,
  previewAt,
  rangeFromTimes,
} from '../lib/profiles';
import { ui, warn, closeDialog } from '../lib/workspace';
import ProfilePicker from './ProfilePicker.vue';
import FrameStrip from './FrameStrip.vue';

type Source = {
  kind: 'video' | 'image';
  id: string;
  index: number;
  image: string;
  width: number;
  height: number;
  fps: number;
  frames: number;
};
type Run = { plates: Plate[]; threshold: number; passes: number; elapsed: number };
type Trial = { before: Run; after: Run; index: number; device: string; reused: boolean; cold: boolean };
type Side = 'after' | 'before';
const props = defineProps<{
  profile: Profile;
  segment?: Segment | null;
  file?: File;
  job?: Task;
  batch?: number;
}>();
const emit = defineEmits<{ accept: [options: Profile, segment: Segment | null] }>();
const fileTitle = computed(() => props.file?.name || sampleTitle(props.job));
const settings = ref(copyProfile(props.profile));
const src = shallowRef<Source>(),
  trial = shallowRef<Trial>();
const index = ref(0),
  first = ref(1),
  last = ref(1);
const editingTime = ref(false),
  from = ref(''),
  to = ref(''),
  timeError = ref('');
const timeInput = ref<HTMLInputElement>();
const showStrip = ref(false);
const opening = ref(false),
  seeking = ref(false),
  working = ref(false),
  message = ref('');
const active = ref<Side>('after'),
  hot = ref(-1);
const drawing = ref(false),
  rect = ref<Box>(),
  canvas = ref<HTMLElement>();
const frameCount = computed(() => src.value?.frames ?? 0);
const video = computed(() => src.value?.kind === 'video');
const selectable = computed(() => video.value && frameCount.value > 0);
const shown = computed(() => trial.value?.[active.value]);
const focus = computed(() => settings.value.plan.focus);
const overlay = computed(() => rect.value || focus.value);
const results = ref<HTMLElement>();
const segment = computed(() =>
  !selectable.value || (first.value === 1 && last.value === frameCount.value)
    ? null
    : { start: first.value - 1, end: last.value },
);
const valid = computed(
  () =>
    !selectable.value ||
    ([first.value, last.value].every((n) => Number.isInteger(n) && n >= 1 && n <= frameCount.value) &&
      first.value <= last.value),
);
const ready = computed(
  () =>
    src.value &&
    src.value.index === index.value &&
    !seeking.value &&
    !working.value &&
    !opening.value &&
    !rect.value,
);
const keepRange = computed(() =>
  valid.value && frameCount.value
    ? {
        left: (100 * (first.value - 1)) / frameCount.value + '%',
        width: (100 * (last.value - first.value + 1)) / frameCount.value + '%',
      }
    : undefined,
);
let disposed = false,
  timer = 0,
  seq = 0;
function close(id?: string) {
  if (!id) return;
  // Let the cleanup POST finish even when the browser is navigating away.
  void fetch('/api/previews/' + id + '/close', {
    method: 'POST',
    headers: { 'X-RoadLens': '1' },
    keepalive: true,
  }).catch(() => {});
}
function releaseOnExit(event: PageTransitionEvent) {
  if (!event.persisted) close(src.value?.id);
}
async function load() {
  if (opening.value || working.value) return;
  const previous = src.value;
  ++seq;
  clearTimeout(timer);
  seeking.value = false;
  opening.value = true;
  message.value = '';
  trial.value = undefined;
  close(previous?.id);
  src.value = undefined;
  try {
    const data = props.file ? new FormData() : { job: props.job!.id, index: ui.studioIndex };
    if (data instanceof FormData) data.set('file', props.file!);
    const item = await api<Source>('previews', data);
    if (disposed) {
      close(item.id);
      return;
    }
    src.value = item;
    index.value = item.index;
    if (!previous) {
      first.value = props.segment ? props.segment.start + 1 : 1;
      last.value = props.segment?.end ?? item.frames;
    }
    if (props.file && props.segment) jump(props.segment.start);
  } catch (e) {
    message.value = (e as Error).message;
  } finally {
    opening.value = false;
  }
}
function jump(i: number) {
  if (!src.value || !selectable.value || !Number.isInteger(i) || working.value) return;
  const n = Math.min(Math.max(i, 0), frameCount.value - 1);
  const ticket = ++seq;
  clearTimeout(timer);
  index.value = n;
  if (n === src.value.index) {
    seeking.value = false;
    return;
  }
  trial.value = undefined;
  message.value = '';
  seeking.value = true;
  const item = src.value;
  timer = window.setTimeout(async () => {
    try {
      const data = await api<Pick<Source, 'image' | 'index'>>('previews/' + item.id + '/frame', {
        index: n,
      });
      if (seq === ticket) src.value = { ...item, ...data };
    } catch (e) {
      if (seq === ticket) {
        message.value = (e as Error).message;
        index.value = item.index;
      }
    } finally {
      if (seq === ticket) seeking.value = false;
    }
  }, 125);
}
function setPoint(start: boolean) {
  if (!selectable.value) return;
  if (editingTime.value) {
    if (start) from.value = stamp(index.value, src.value!.fps);
    else to.value = stamp(index.value + 1, src.value!.fps);
    timeError.value = '';
    return;
  }
  const n = index.value + 1;
  if (start) {
    first.value = n;
    if (last.value < n) last.value = n;
  } else {
    last.value = n;
    if (first.value > n) first.value = n;
  }
}
function editTime() {
  if (!src.value) return;
  timeError.value = '';
  from.value = stamp(valid.value ? first.value - 1 : index.value, src.value.fps);
  to.value = stamp(valid.value ? last.value : frameCount.value, src.value.fps);
  editingTime.value = true;
  nextTick(() => timeInput.value?.select());
}
function locate(accept: boolean) {
  if (!src.value || working.value) return;
  const { fps, frames } = src.value;
  timeError.value = '';
  try {
    if (!accept) {
      jump(previewAt(from.value, frames, fps));
      return;
    }
    const { start, end } = rangeFromTimes(from.value, to.value, frames, fps);
    first.value = start + 1;
    last.value = end;
    editingTime.value = false;
    jump(start);
  } catch (e) {
    timeError.value = (e as Error).message;
  }
}
function keys(e: KeyboardEvent) {
  if (
    e.altKey ||
    e.metaKey ||
    e.ctrlKey ||
    !selectable.value ||
    working.value ||
    (e.target as HTMLElement)?.matches('input,textarea,select,[contenteditable]')
  )
    return;
  const step = e.shiftKey ? Math.round(src.value!.fps * 5) : 1;
  if (e.key === 'ArrowLeft') jump(index.value - step);
  else if (e.key === 'ArrowRight') jump(index.value + step);
  else if (e.key.toLowerCase() === 'i') setPoint(true);
  else if (e.key.toLowerCase() === 'o') setPoint(false);
  else return;
  e.preventDefault();
}
onMounted(() => {
  window.addEventListener('keydown', keys);
  window.addEventListener('pagehide', releaseOnExit);
  void load();
});
onBeforeUnmount(() => {
  disposed = true;
  seq++;
  clearTimeout(timer);
  close(src.value?.id);
  window.removeEventListener('keydown', keys);
  window.removeEventListener('pagehide', releaseOnExit);
});
watch(
  settings,
  () => {
    trial.value = undefined;
    hot.value = -1;
    active.value = 'after';
  },
  { deep: true, flush: 'sync' },
);
function point(e: PointerEvent): [number, number] {
  const box = canvas.value!.getBoundingClientRect();
  const scale = (x: number) => Math.max(0, Math.min(10000, Math.round(x * 10000)));
  return [scale((e.clientX - box.left) / box.width), scale((e.clientY - box.top) / box.height)];
}
let start: [number, number] | undefined;
function begin(e: PointerEvent) {
  if (e.button !== 0 || !e.isPrimary || !drawing.value || !ready.value) return;
  e.preventDefault();
  canvas.value!.setPointerCapture(e.pointerId);
  start = point(e);
  rect.value = [...start, ...start];
}
function move(e: PointerEvent) {
  if (!start || !e.isPrimary) return;
  const [x, y] = point(e);
  rect.value = [
    Math.min(x, start[0]),
    Math.min(y, start[1]),
    Math.max(x, start[0]),
    Math.max(y, start[1]),
  ];
}
function commit(e: PointerEvent) {
  if (!start || !e.isPrimary) return;
  move(e);
  start = undefined;
  if (validFocus(rect.value)) {
    settings.value.plan.focus = rect.value;
    drawing.value = false;
  } else warn(tr('区域过小，宽高均需达到画面的 5%'));
  rect.value = undefined;
}
function stopDraw() {
  start = undefined;
  rect.value = undefined;
  drawing.value = false;
}
function startDraw() {
  if (drawing.value) {
    stopDraw();
    return;
  }
  drawing.value = true;
  nextTick(() => canvas.value?.scrollIntoView({ block: 'nearest' }));
}
function pick(p: Profile) {
  stopDraw();
  settings.value = p;
}
function highlight(side: Side, idx = -1) {
  active.value = side;
  hot.value = idx;
}
async function compare() {
  if (!src.value || !ready.value) return;
  stopDraw();
  working.value = true;
  message.value = '';
  trial.value = undefined;
  try {
    const s = copyProfile(settings.value);
    const data = await api<Trial>('previews/' + src.value.id + '/compare', {
      index: index.value,
      threshold: s.threshold / 100,
      enhanced: s.enhanced,
      plan: s.plan,
    });
    if (!disposed) {
      trial.value = data;
      highlight('after');
      await nextTick();
      results.value?.scrollIntoView({ block: 'nearest' });
    }
  } catch (e) {
    message.value = (e as Error).message;
  } finally {
    working.value = false;
  }
}
function apply() {
  if (!src.value || !valid.value || !ready.value || drawing.value || editingTime.value) return;
  emit('accept', copyProfile(settings.value), segment.value);
  ui.tuning = false;
}
const sides = ['before', 'after'] as const;
function box(p: Plate) {
  const [x, y, r, b] = p.box!,
    item = src.value!;
  return {
    left: (x / item.width) * 100 + '%',
    top: (y / item.height) * 100 + '%',
    width: ((r - x) / item.width) * 100 + '%',
    height: ((b - y) / item.height) * 100 + '%',
  };
}
</script>

<template>
  <div class="studio">
    <div class="row studio-bar">
      <button class="link" @click="ui.dialog === 'calibrate' ? closeDialog() : (ui.tuning = false)">
        <ArrowLeft />{{ tr('返回') }}
      </button>
      <strong class="ellipsis" :title="fileTitle">{{ fileTitle }}</strong>
      <small v-if="src"
        >{{ src.width }} × {{ src.height }}
        {{ video ? ' · ' + Number(src.fps.toFixed(2)) + ' FPS' : '' }}</small
      >
    </div>
    <div v-if="opening" class="empty studio-loading">
      <LoaderCircle class="spin" />{{ tr('正在读取原始素材') }}
    </div>
    <div v-if="message" class="caution row" role="alert">
      <TriangleAlert /><span>{{ message }}</span
      ><button class="link" @click="load">{{ tr('重载素材') }}</button>
    </div>
    <div class="studio-grid" v-if="src">
      <div class="studio-left">
        <div class="studio-stage">
          <div
            ref="canvas"
            class="studio-canvas"
            :class="{ drawing }"
            :style="{
              width: 'min(100%, ' + (src.width / src.height) * 43 + 'dvh)',
              aspectRatio: src.width + '/' + src.height,
            }"
            @pointerdown="begin"
            @pointermove="move"
            @pointerup="commit"
            @pointercancel="stopDraw"
          >
            <img :src="src.image" :alt="tr('试算原始画面')" draggable="false" />
            <div v-if="overlay" class="studio-focus" :style="focusStyle(overlay)"></div>
            <template v-if="shown && !drawing">
              <button
                v-for="p in shown.plates"
                :key="p.idx"
                class="studio-hit"
                :class="{ hot: hot === p.idx }"
                :aria-label="tr('选择试算结果 {0}', p.idx + 1)"
                :style="box(p)"
                @click="hot = hot === p.idx ? -1 : p.idx"
              >
                <b
                  :class="{ below: p.box![1] / src.height < 0.16, flip: p.box![0] / src.width > 0.69 }"
                  >{{ displayNumber(p.number) || tr('未读出') }}</b
                >
              </button>
            </template>
          </div>
          <div v-if="drawing" class="studio-caption"><Focus />{{ tr('在画面上拖出重点区域') }}</div>
          <div v-else-if="shown" class="studio-caption">
            {{
              tr(
                '{0} · {1} 处',
                active === 'before' ? tr('标准方案') : tr('当前方案'),
                shown.plates.length,
              )
            }}
          </div>
          <div v-if="seeking" class="studio-seek"><LoaderCircle class="spin" /></div>
        </div>
        <div v-if="selectable" class="studio-film">
          <div class="row">
            <button
              class="icon"
              :title="tr('预览上一帧')"
              @click="jump(index - 1)"
              :disabled="index === 0 || working"
            >
              <ChevronLeft />
            </button>
            <div class="studio-track">
              <div v-if="keepRange && segment" :style="keepRange"></div>
              <input
                type="range"
                min="1"
                :max="frameCount"
                step="1"
                :value="index + 1"
                :aria-label="tr('原视频进度')"
                @input="jump(Number(($event.target as HTMLInputElement).value) - 1)"
                :disabled="working"
              />
            </div>
            <button
              class="icon"
              :title="tr('预览下一帧')"
              @click="jump(index + 1)"
              :disabled="index === frameCount - 1 || working"
            >
              <ChevronRight />
            </button>
            <span class="mono">{{ stamp(index, src.fps) }}</span>
          </div>
          <div class="row studio-steps">
            <label
              >{{ tr('原视频帧') }}
              <input
                class="input"
                type="number"
                min="1"
                :max="frameCount"
                :value="index + 1"
                :aria-label="tr('预览帧号')"
                @change="
                  jump(Number(($event.target as HTMLInputElement).value) - 1);
                  ($event.target as HTMLInputElement).value = String(index + 1);
                "
                :disabled="working"
              />
              / {{ frameCount }}</label
            >
            <span class="grow"></span>
            <button
              class="link"
              @click="showStrip = !showStrip"
              :aria-expanded="showStrip"
              :disabled="working"
            >
              <Images />{{ showStrip ? tr('收起速览') : tr('画面速览') }}
            </button>
            <button class="link" @click="setPoint(true)" :disabled="!ready">
              {{ tr('设为起点') }} <kbd class="kbd">I</kbd>
            </button>
            <button class="link" @click="setPoint(false)" :disabled="!ready">
              {{ tr('设为终点') }} <kbd class="kbd">O</kbd>
            </button>
          </div>
          <FrameStrip
            v-if="showStrip"
            :key="src.id"
            :source="src.id"
            :total="frameCount"
            :fps="src.fps"
            :current="index"
            :selection="valid ? segment : null"
            :disabled="working || !!rect"
            @jump="jump"
          />
          <div class="studio-range studio-time" v-if="editingTime">
            <div class="row">
              <strong><Clock3 />{{ tr('按时间选段') }}</strong>
              <button class="link" @click="editingTime = false">{{ tr('取消编辑') }}</button>
            </div>
            <div class="row" @input="timeError = ''">
              <label
                >{{ tr('从')
                }}<input
                  ref="timeInput"
                  class="input mono"
                  :aria-label="tr('选段开始时间')"
                  v-model="from"
                  maxlength="24"
                  placeholder="00:00.000"
                  @keydown.enter.prevent="locate(false)"
              /></label>
              <label
                >{{ tr('至')
                }}<input
                  class="input mono"
                  :aria-label="tr('选段结束时间')"
                  v-model="to"
                  maxlength="24"
                  :placeholder="stamp(frameCount, src.fps)"
                  @keydown.enter.prevent="locate(true)"
              /></label>
              <button class="link" @click="locate(false)" :disabled="working">
                {{ tr('预览起点') }}
              </button>
              <button class="button button--outline" @click="locate(true)" :disabled="working">
                {{ tr('采用时段') }}
              </button>
            </div>
            <small v-if="timeError" class="studio-error" role="alert">{{ timeError }}</small>
            <small>{{
              tr(
                '输入秒数、分:秒或时:分:秒，可精确到毫秒。结束时刻不计入，片尾为 {0}。',
                stamp(frameCount, src.fps),
              )
            }}</small>
          </div>
          <div class="studio-range" v-else>
            <div class="row">
              <strong><Clapperboard />{{ tr('识别范围') }}</strong>
              <button class="link" @click="editTime"><Clock3 />{{ tr('按时间选段') }}</button>
              <label
                >{{ tr('从') }}
                <input
                  class="input"
                  :aria-label="tr('选段起始帧')"
                  type="number"
                  min="1"
                  :max="frameCount"
                  step="1"
                  v-model.number="first"
              /></label>
              <label
                >{{ tr('至') }}
                <input
                  class="input"
                  :aria-label="tr('选段结束帧')"
                  type="number"
                  min="1"
                  :max="frameCount"
                  step="1"
                  v-model.number="last"
              /></label>
              <button
                class="link"
                @click="
                  first = 1;
                  last = frameCount;
                "
                :disabled="!segment"
              >
                {{ tr('恢复整段') }}
              </button>
            </div>
            <small v-if="!valid" class="studio-error">{{
              tr('请按顺序填写 1 至 {0} 的整数帧号，首尾帧均计入。', frameCount)
            }}</small>
            <small v-else-if="segment">{{
              tr(
                '仅分析 {0} 帧 · {1} 秒 · 自原片 {2} 开始。保留完整源视频。',
                last - first + 1,
                ((last - first + 1) / src.fps).toFixed(2),
                stamp(first - 1, src.fps),
              )
            }}</small>
            <small v-else>{{
              tr(
                '全片 {0} 帧 · {1} 秒。缩小范围可减少等待，首尾帧均计入。',
                frameCount,
                (frameCount / src.fps).toFixed(2),
              )
            }}</small>
          </div>
        </div>
        <small v-else-if="video">{{ tr('未读到总帧数，只支持在首帧试算并分析整段。') }}</small>
        <div v-if="trial" class="trial-pair" ref="results">
          <div
            class="trial-column"
            :class="{ active: active === side }"
            v-for="side in sides"
            :key="side"
          >
            <button class="trial-title" @click="highlight(side)">
              <span
                ><b
                  >{{ side === 'before' ? tr('标准方案') : tr('当前方案') }} ·
                  {{ Math.round(trial[side].threshold * 100) }}%</b
                >
                <small>{{
                  tr('{0} 次推理 · {1} ms', trial[side].passes, trial[side].elapsed)
                }}</small></span
              >
              <strong>{{ tr('{0} 处', trial[side].plates.length) }}</strong>
            </button>
            <div class="trial-rows">
              <button
                v-for="p in trial[side].plates"
                :key="p.idx"
                :class="{ chosen: side === active && p.idx === hot }"
                @click="highlight(side, p.idx)"
              >
                <img :src="p.crop" :alt="tr('试算裁图')" />
                <span
                  ><b>{{ displayNumber(p.number) || tr('未读出') }}</b>
                  <small>{{
                    tr(
                      '{0} · 检测 {1} · 文字 {2}',
                      methods[p.method || 'full'],
                      percent(p.score),
                      percent(p.ocr),
                    )
                  }}</small>
                </span>
              </button>
              <small v-if="!trial[side].plates.length">{{ tr('没有检出车牌') }}</small>
            </div>
          </div>
        </div>
        <small v-if="trial" class="trial-note">{{
          tr(
            '点击结果切换标注。{0}{1}分数和单次耗时仅供参考，{2}',
            trial.cold ? tr('标准耗时含首次加载。') : '',
            trial.reused ? tr('参数相同，复用标准结果。') : '',
            video ? tr('单帧不含多帧投票。') : tr('请检查误读和漏检。'),
          )
        }}</small>
      </div>
      <div class="studio-right">
        <fieldset :disabled="working">
          <h3><SlidersHorizontal />{{ tr('识别方案') }}</h3>
          <ProfilePicker :profile="settings" manage :video="video && !batch" @pick="pick" />
          <ThresholdControl id="trialConfidence" v-model="settings.threshold" />
          <div class="studio-feature">
            <label class="row"
              ><input type="checkbox" v-model="settings.plan.light" />{{ tr('暗光增强') }} <SunMedium
            /></label>
            <small>{{
              tr('对{0}提亮补扫，不改变原始画面。', focus ? tr('重点区域') : tr('全画面'))
            }}</small>
          </div>
          <div v-if="!video" class="studio-feature">
            <label class="row"
              ><input type="checkbox" v-model="settings.enhanced" />{{ tr('小车牌增强') }}</label
            >
            <small>{{ tr('照片分区识别，适合远景和高分辨率素材。') }}</small>
          </div>
          <div class="studio-feature">
            <div class="row">
              <button class="link" @click="startDraw" :aria-pressed="drawing">
                <Focus />{{ drawing ? tr('取消绘制') : focus ? tr('重画重点区域') : tr('画重点区域') }}
              </button>
              <button
                v-if="focus"
                class="link"
                @click="
                  stopDraw();
                  delete settings.plan.focus;
                "
              >
                <Undo2 />{{ tr('清除区域') }}
              </button>
            </div>
            <small v-if="focus">{{
              tr(
                '横向 {0}%–{1}% · 纵向 {2}%–{3}%',
                (focus[0] / 100).toFixed(1),
                (focus[2] / 100).toFixed(1),
                (focus[1] / 100).toFixed(1),
                (focus[3] / 100).toFixed(1),
              )
            }}</small>
            <small v-else>{{ tr('保留全画面检测，额外放大识别一处区域。') }}</small>
            <button
              v-if="!focus"
              class="link studio-center"
              @click="
                stopDraw();
                settings.plan.focus = [2500, 2500, 7500, 7500];
              "
            >
              {{ tr('选取画面中央') }}
            </button>
          </div>
        </fieldset>
        <button class="button button--primary" @click="compare" :disabled="!ready || drawing">
          <LoaderCircle class="spin" v-if="working" /><ScanSearch v-else />{{
            working ? tr('正在试算…') : trial ? tr('重新试算') : tr('试算对比')
          }}
        </button>
        <small
          >{{ tr('与标准 30% 阈值对比，只在本机试算当前画面，不会生成任务。') }}<BookmarkPlus />
          {{ tr('可保存为常用方案。') }}</small
        >
      </div>
    </div>
    <footer v-if="src">
      <small v-if="editingTime">{{ tr('请先采用时段，或取消编辑以保留原来的帧范围。') }}</small>
      <small v-else-if="ui.dialog === 'calibrate'">{{
        tr('应用后返回批量试算，使用本次设置比较已选照片。')
      }}</small>
      <small v-else-if="batch && batch > 1">{{
        tr('识别方案用于本批 {0} 份素材，选段只对当前视频生效。', batch)
      }}</small>
      <small v-else>{{ tr('应用后返回设置，点击「开始识别」才会创建任务。') }}</small>
      <button
        class="button button--primary"
        @click="apply"
        :disabled="!ready || !valid || drawing || editingTime"
      >
        <Check />{{ tr('应用设置') }}<ArrowRight />
      </button>
    </footer>
  </div>
</template>
