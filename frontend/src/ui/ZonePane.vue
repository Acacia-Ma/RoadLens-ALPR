<script setup lang="ts">
import { sampleTitle, tr } from '../lib/i18n';

import { ask } from '../lib/confirmation';
import { ref, computed, onMounted, onUnmounted, shallowRef, watch } from 'vue';
import {
  Bookmark,
  Layers,
  Download,
  Pause,
  Play,
  Plus,
  Trash2,
  PencilLine,
  Route,
  Flame,
  Check,
  LoaderCircle,
  X,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
  MapPin,
} from '@lucide/vue';
import { api, asset, crop, stamp, displayNumber, downloadCsv, decision } from '../lib/api';
import type { Frame, Task, Zone, Vertex } from '../lib/types';
import { ui, notify, warn, syncSavedTask, closeDialog } from '../lib/workspace';
import { paths, observedBoxes, trailPaths } from '../lib/crossings';
import { visits, colors, validShape, paintHeat, freshZone, type Segment } from '../lib/zones';
import Pager from './Pager.vue';
import ZoneReference from './ZoneReference.vue';
const props = defineProps<{ task: Task }>();
const t = props.task,
  w = t.width!,
  h = t.height!,
  fps = t.fps!,
  last = t.frames! - 1;
const active = ref(0),
  video = ref<HTMLVideoElement>(),
  stage = ref<HTMLElement>(),
  heat = ref<HTMLCanvasElement>();
const playing = ref(false),
  frame = ref(0),
  focus = ref<Segment | null>(null),
  page = ref(1);
const trail = ref(true),
  density = ref(false),
  onlyLate = ref(false);
const error = ref(''),
  busy = ref(false),
  loading = ref(true);
const frames = shallowRef<Frame[]>([]),
  tracks = computed(() => paths(frames.value, t.plates));
const legacy = t.plates.some(
  (p) => p.gaps == null && p.hits !== undefined && p.hits !== p.last! - p.first! + 1,
);
const zones = ref<Zone[]>(
  t.zones?.items.length ? JSON.parse(JSON.stringify(t.zones.items)) : [freshZone(0, [])],
);
const zone = computed(() => zones.value[active.value]);
const saved = JSON.stringify(zones.value);
const showReference = ref(false);
const previous = ref<{ items: Zone[]; active: number }>();
const sources = computed(() => {
  const station = t.context?.station;
  const rank = (j: Task) =>
    Number(!!station && station === j.context?.station) * 2 +
    Number(!!t.inbox && t.inbox.folder === j.inbox?.folder);
  return ui.jobs
    .filter((j) => j.id !== t.id && j.kind === 'video' && j.state === 'done' && j.zones?.items.length)
    .sort((a, b) => rank(b) - rank(a) || b.created - a.created);
});
function applyReference(items: Zone[]) {
  if (busy.value || drawing.value) return;
  previous.value = { items: zones.value, active: active.value };
  active.value = 0;
  zones.value = items;
  showReference.value = false;
  onlyLate.value = false;
}
function rollbackReference() {
  if (!previous.value || busy.value || drawing.value) return;
  zones.value = previous.value.items;
  active.value = previous.value.active;
  previous.value = undefined;
}
const selectedColor = computed(() => colors[active.value]);
const draft = ref<Vertex[] | null>(null),
  drawing = computed(() => draft.value !== null);
const dragging = ref<number | null>(null),
  ghost = ref<Vertex[] | null>(null);
const coordinates = computed(() => ghost.value || draft.value || zone.value?.points || []);
const issue = computed(() => {
  const names = new Set<string>();
  for (const [i, item] of zones.value.entries()) {
    if (!item.name.trim() || names.has(item.name.trim())) return tr('请填写不同的区域名称');
    names.add(item.name.trim());
    if (!validShape(item.points)) return tr('区域 {0} 太小或有交叉，请调整角点', i + 1);
    if (!Number.isInteger(item.limit) || item.limit < 1 || item.limit > 36000)
      return tr('停留时限为 0.1 至 3600 秒');
  }
  return '';
});
const invalidShape = computed(() => coordinates.value.length >= 3 && !validShape(coordinates.value));
const all = computed(() => zones.value.map((z) => visits(tracks.value, t.plates, w, h, fps, z)));
const rows = computed(() => all.value[active.value] || []);
const total = computed(() => all.value.reduce((n, r) => n + r.length, 0));
const unique = computed(() => new Set(rows.value.map((r) => r.plate.idx)).size);
const delayed = computed(() => rows.value.filter((r) => r.late));
const filtered = computed(() => (onlyLate.value ? delayed.value : rows.value));
const visible = computed(() => filtered.value.slice((page.value - 1) * 4, page.value * 4));
const segments = computed(() => trailPaths(tracks.value, t.plates, 400));
const boxes = computed(() => observedBoxes(frames.value[frame.value], t.plates, frame.value));
const position = (p: Vertex) => ({ left: p[0] / 100 + '%', top: p[1] / 100 + '%' });
const svgPoints = (list: Vertex[]) => list.map((p) => p.join(',')).join(' ');
const mid = (i: number): Vertex => {
  const pts = coordinates.value,
    a = pts[i],
    b = pts[(i + 1) % pts.length];
  return [Math.round((a[0] + b[0]) / 2), Math.round((a[1] + b[1]) / 2)];
};
function addZone() {
  if (drawing.value || zones.value.length >= 6) return;
  zones.value.push(freshZone(zones.value.length, zones.value));
  active.value = zones.value.length - 1;
}
async function removeZone() {
  const target = zone.value;
  if (
    !target ||
    !(await ask({
      tone: 'danger',
      title: tr('移除区域？'),
      message: tr('区域“{0}”将从当前配置中移除，保存后生效。', target.name),
      action: tr('移除区域'),
    })) ||
    zone.value !== target
  )
    return;
  zones.value.splice(active.value, 1);
  active.value = Math.max(0, active.value - 1);
}
function limit(e: Event) {
  const value = (e.target as HTMLInputElement).valueAsNumber;
  zone.value.limit = Number.isFinite(value) ? Math.round(value * 10) : 0;
}
function coord(e: PointerEvent): Vertex {
  const r = stage.value!.getBoundingClientRect();
  return [
    clamp((10000 * (e.clientX - r.left)) / r.width),
    clamp((10000 * (e.clientY - r.top)) / r.height),
  ];
}
function clamp(x: number) {
  return Math.max(0, Math.min(10000, Math.round(x)));
}
function append(e: PointerEvent) {
  if (!draft.value || !e.isPrimary || e.button !== 0 || draft.value.length >= 12) return;
  draft.value.push(coord(e));
}
function finish() {
  if (draft.value && validShape(draft.value)) {
    zone.value.points = draft.value;
    draft.value = null;
  }
}
function grab(e: PointerEvent, i: number) {
  if (!e.isPrimary || e.button !== 0) return;
  video.value?.pause();
  dragging.value = i;
  ghost.value = [...coordinates.value];
  (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
}
function move(e: PointerEvent) {
  if (dragging.value === null || !ghost.value || !e.isPrimary) return;
  ghost.value[dragging.value] = coord(e);
}
function release(e: PointerEvent) {
  if (!e.isPrimary || !ghost.value) return;
  if (e.type === 'pointerup') {
    if (draft.value) draft.value = ghost.value;
    else zone.value.points = ghost.value;
  }
  dragging.value = null;
  ghost.value = null;
}
function vertexKey(e: KeyboardEvent, i: number) {
  const list = draft.value || zone.value.points;
  const [x, y] = list[i];
  const unit = e.shiftKey ? 100 : 10;
  const moves: Record<string, number[]> = {
    ArrowRight: [unit, 0],
    ArrowLeft: [-unit, 0],
    ArrowUp: [0, -unit],
    ArrowDown: [0, unit],
  };
  if (e.key === 'Delete' || e.key === 'Backspace') {
    e.preventDefault();
    if (list.length > 3 || draft.value) list.splice(i, 1);
    return;
  }
  if (moves[e.key]) {
    e.preventDefault();
    list[i] = [clamp(x + moves[e.key][0]), clamp(y + moves[e.key][1])];
  }
}
let animation = 0,
  until = -1;
function seek(n: number) {
  const v = video.value;
  if (!v) return;
  v.pause();
  until = -1;
  frame.value = Math.max(0, Math.min(last, n));
  v.currentTime = (frame.value + 0.12) / fps;
}
function tick() {
  const v = video.value;
  if (!v || v.paused) return;
  const n = Math.min(last, Math.floor(v.currentTime * fps + 0.0001));
  if (until >= 0 && n >= until) {
    seek(until);
    return;
  }
  frame.value = n;
  animation = requestAnimationFrame(tick);
}
function play() {
  playing.value = true;
  cancelAnimationFrame(animation);
  tick();
}
function pause() {
  playing.value = false;
  cancelAnimationFrame(animation);
}
function toggle() {
  if (playing.value) video.value?.pause();
  else {
    until = -1;
    if (frame.value >= last) seek(0);
    video.value?.play().catch(warn);
  }
}
function locate(row: Segment, replay = false) {
  focus.value = row;
  seek(row.first);
  if (replay && video.value) {
    until = row.last;
    video.value.play().catch(warn);
  }
}
function csv() {
  const rows: unknown[][] = [
    [
      tr('文件名'),
      tr('区域'),
      tr('时限（秒）'),
      tr('轨迹编号'),
      tr('车牌号'),
      tr('复核状态'),
      tr('首帧'),
      tr('末帧'),
      tr('起始（秒）'),
      tr('结束（秒，不含）'),
      tr('停留（秒）'),
      tr('命中帧数'),
      tr('状态'),
    ],
  ];
  all.value.forEach((list, i) => {
    const z = zones.value[i];
    for (const e of list)
      rows.push([
        t.name,
        z.name.trim(),
        z.limit / 10,
        e.plate.idx + 1,
        e.plate.number,
        decision[e.plate.decision],
        e.first + 1,
        e.last + 1,
        (e.first / fps).toFixed(4),
        ((e.last + 1) / fps).toFixed(4),
        e.duration.toFixed(4),
        e.hits,
        e.late ? tr('已达时限') : tr('时限内'),
      ]);
  });
  downloadCsv(tr('区域分析-{0}', t.id.slice(0, 8)), rows);
}
async function keep() {
  if (busy.value || issue.value || drawing.value) return;
  busy.value = true;
  try {
    const job = await api<Task>(
      'jobs/' + t.id,
      { save: !!t.sample, zones: { items: zones.value, version: t.zones?.version || 0 } },
      'PATCH',
    );
    await syncSavedTask(t, job);
    if (ui.dialog === 'zones' && ui.target?.id === t.id) closeDialog();
    notify(t.sample ? tr('已保存示例和分析区域') : tr('已保存分析区域'));
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
async function load() {
  loading.value = true;
  error.value = '';
  try {
    const data = await api<Frame[]>('jobs/' + t.id + '/assets/timeline.json');
    if (data.length !== t.frames) throw Error(tr('视频与轨迹长度不一致'));
    frames.value = data;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
watch([rows, onlyLate], () => {
  page.value = 1;
  focus.value = null;
  until = -1;
});
watch(
  [density, tracks, heat],
  () => {
    if (heat.value && density.value) paintHeat(heat.value, tracks.value, t.plates, w, h);
  },
  { flush: 'post' },
);
onMounted(load);
onUnmounted(() => {
  cancelAnimationFrame(animation);
  video.value?.pause();
});
</script>
<template>
  <div v-if="error" class="caution row">
    {{ error }}<button class="link" @click="load">{{ tr('重新加载') }}</button>
  </div>
  <div class="zone-shell">
    <div class="zone-left">
      <div class="zone-top row">
        <span class="ellipsis">{{ sampleTitle(t) }}</span>
        <button
          v-if="sources.length"
          class="chip"
          :aria-expanded="showReference"
          :title="tr('套用其他视频的区域')"
          :disabled="busy || drawing"
          @click="
            showReference = !showReference;
            video?.pause();
          "
        >
          <Layers />{{ tr('套用区域') }}
        </button>
        <button class="chip" :aria-pressed="trail" @click="trail = !trail">
          <Route />{{ tr('轨迹') }}
        </button>
        <button class="chip" :aria-pressed="density" @click="density = !density">
          <Flame />{{ tr('热力') }}
        </button>
      </div>
      <ZoneReference
        v-if="showReference && sources.length && !drawing"
        :target="t"
        :sources="sources"
        @apply="applyReference"
        @cancel="showReference = false"
      />
      <div class="row zone-rollback" v-else-if="previous && !drawing">
        <small>{{ tr('已套用，保存前可继续修改。') }}</small>
        <button class="link" :disabled="busy" @click="rollbackReference">
          <RotateCcw />{{ tr('撤销套用') }}
        </button>
      </div>
      <div class="zone-player">
        <div
          class="zone-media"
          ref="stage"
          :class="{ drawing }"
          :style="{ aspectRatio: w + '/' + h, maxWidth: Math.round((51 * w) / h) + 'dvh' }"
          @pointerdown="append"
        >
          <video
            ref="video"
            muted
            playsinline
            preload="auto"
            :src="asset(t, 'view.mp4')"
            @play="play"
            @pause="pause"
            @ended="frame = last"
            @error="error = tr('播放文件加载失败')"
          ></video>
          <canvas ref="heat" v-show="density"></canvas>
          <svg :viewBox="'0 0 ' + w + ' ' + h" preserveAspectRatio="none" aria-hidden="true">
            <template v-if="trail">
              <path
                v-for="line in segments"
                :key="line.idx"
                fill="none"
                :d="line.d"
                :stroke="focus?.plate.idx === line.idx ? '#fff' : '#43f5ec'"
                stroke-linejoin="round"
                stroke-width="2.5"
                vector-effect="non-scaling-stroke"
              />
            </template>
            <g v-for="[idx, x, y, r, b] in boxes" :key="idx">
              <rect
                :x="x"
                :y="y"
                :width="r - x"
                :height="b - y"
                stroke-width="1.5"
                stroke="white"
                fill="none"
                vector-effect="non-scaling-stroke"
              />
              <circle
                :cx="(x + r) / 2"
                :cy="(y + b) / 2"
                :r="w * 0.005"
                fill="#46fff6"
                stroke="#253039"
                vector-effect="non-scaling-stroke"
              />
            </g>
          </svg>
          <svg viewBox="0 0 10000 10000" preserveAspectRatio="none" aria-hidden="true">
            <template v-for="(area, i) in zones" :key="i">
              <polygon
                v-if="i !== active"
                :points="svgPoints(area.points)"
                :stroke="colors[i]"
                :fill="colors[i]"
                fill-opacity=".1"
                stroke-dasharray="5 4"
                stroke-width="2"
                vector-effect="non-scaling-stroke"
              />
            </template>
            <polygon
              v-if="zone"
              :points="svgPoints(coordinates)"
              :fill="selectedColor"
              fill-opacity=".19"
              :stroke="invalidShape ? '#ff4048' : selectedColor"
              stroke-width="2.5"
              vector-effect="non-scaling-stroke"
            />
          </svg>
          <template v-if="zone">
            <template v-if="!drawing && dragging === null && coordinates.length < 12">
              <button
                v-for="(_, i) in coordinates"
                :key="i"
                class="zone-mid"
                :style="position(mid(i))"
                :aria-label="tr('在第 {0} 条边加点', i + 1)"
                :title="tr('添加角点')"
                @click="zone.points.splice(i + 1, 0, mid(i))"
              >
                <Plus />
              </button>
            </template>
            <button
              v-for="(v, i) in coordinates"
              :key="i"
              class="zone-vertex"
              :style="{ ...position(v), background: selectedColor }"
              :aria-label="tr('区域角点 {0}', i + 1)"
              :title="tr('拖动或方向键调整，Delete 删除')"
              @keydown="vertexKey($event, i)"
              @pointerdown.stop="grab($event, i)"
              @pointermove="move"
              @pointerup="release"
              @pointercancel="release"
            ></button>
          </template>
        </div>
        <div class="zone-controls row">
          <button :title="playing ? tr('暂停回放') : tr('播放视频')" @click="toggle">
            <Pause v-if="playing" /><Play v-else />
          </button>
          <button :title="tr('区域上一帧')" @click="seek(frame - 1)" :disabled="!frame">
            <ChevronLeft />
          </button>
          <button :title="tr('区域下一帧')" @click="seek(frame + 1)" :disabled="frame === last">
            <ChevronRight />
          </button>
          <span class="mono">{{ stamp(frame / fps, true) }}</span>
          <input
            type="range"
            min="0"
            :max="last"
            :value="frame"
            :aria-label="tr('区域视频帧')"
            @input="seek(Number(($event.target as HTMLInputElement).value))"
          />
          <span class="mono">{{ frame + 1 }} / {{ last + 1 }}</span>
        </div>
      </div>
      <div v-if="density" class="row zone-key">
        <span>{{ tr('稀疏') }}</span><i></i><span>{{ tr('密集') }}</span
        ><small>{{ tr('全片车牌中心出现频次') }}</small>
      </div>
      <div class="row zone-tools" v-if="zone">
        <template v-if="drawing">
          <strong>{{ tr('已选 {0} / 12 点', coordinates.length) }}</strong>
          <button class="link" :disabled="!coordinates.length" @click="draft?.pop()">
            <RotateCcw />{{ tr('撤回') }}
          </button>
          <button class="link" @click="draft = null"><X />{{ tr('取消') }}</button>
          <button class="button button--outline" @click="finish" :disabled="!validShape(coordinates)">
            <Check />{{ tr('完成绘制') }}
          </button>
        </template>
        <template v-else>
          <label
            >{{ tr('名称')
            }}<input class="input" v-model="zone.name" maxlength="24" :aria-label="tr('区域名称')"
          /></label>
          <label
            >{{ tr('停留时限')
            }}<input
              class="input"
              type="number"
              :aria-label="tr('区域停留时限')"
              min=".1"
              max="3600"
              step=".1"
              :value="zone.limit / 10"
              @change="limit"
            />{{ tr('秒') }}</label
          >
          <button
            class="button button--outline"
            @click="
              video?.pause();
              showReference = false;
              draft = [];
            "
          >
            <PencilLine />{{ tr('重新绘制') }}
          </button>
          <button :title="tr('移除当前区域')" class="icon" @click="removeZone"><Trash2 /></button>
        </template>
      </div>
      <small class="caution" v-if="issue || invalidShape">{{
        invalidShape ? tr('区域过小或边界交叉，请重新调整') : issue
      }}</small>
      <small v-else-if="zone">{{
        drawing
          ? tr('在画面中依次点击 3 至 12 个位置，完成绘制后更新分析。')
          : tr('拖动角点调整区域，点边上的 + 加点。选中角点后可用方向键微调，按 Delete 删除。')
      }}</small>
    </div>
    <section class="zone-right">
      <div class="zone-tabs row">
        <button
          class="zone-pill"
          v-for="(z, i) in zones"
          :key="i"
          :class="{ chosen: i === active }"
          :disabled="drawing"
          @click="active = i"
        >
          <i :style="{ background: colors[i] }"></i
          ><span class="ellipsis">{{ z.name || tr('未命名') }}</span>
        </button>
        <button class="zone-add" @click="addZone" :disabled="drawing || zones.length >= 6">
          <Plus />{{ tr('添加区域') }}
        </button>
      </div>
      <div v-if="!zone" class="empty">
        <MapPin /><b>{{ tr('还没有区域') }}</b
        ><span>{{ tr('添加一个区域开始分析停留。') }}</span>
      </div>
      <div v-else-if="loading" class="empty"><LoaderCircle class="spin" />{{ tr('读取轨迹…') }}</div>
      <template v-else>
        <div class="zone-summary">
          <div>
            <span>{{ tr('命中轨迹') }}</span><b>{{ unique }}</b>
          </div>
          <div>
            <span>{{ tr('停留片段') }}</span><b>{{ rows.length }}</b>
          </div>
          <div>
            <span>{{ tr('已达时限') }}</span><b>{{ delayed.length }}</b>
          </div>
        </div>
        <div class="row zone-filter">
          <strong>{{ tr('片段回放') }}</strong><label class="row"
            ><input type="checkbox" v-model="onlyLate" />{{ tr('仅达时限') }}</label
          >
        </div>
        <div v-if="!filtered.length" class="empty zone-blank">
          <Route /><span>{{ onlyLate ? tr('没有达到时限的片段') : tr('当前区域未发现连续轨迹') }}</span>
        </div>
        <template v-else>
          <div
            v-for="item in visible"
            :key="item.plate.idx + '-' + item.first"
            class="zone-row"
            :class="{ picked: focus === item }"
          >
            <button class="zone-at" :title="tr('定位片段首帧')" @click="locate(item)">
              <img :src="crop(item.plate)" alt="" />
              <span
                ><b>{{ displayNumber(item.plate.number) || tr('未读出') }}</b
                ><small class="mono">{{ tr('{0} 起', stamp(item.first / fps, true)) }}</small></span
              >
              <span class="zone-length"
                ><strong>{{ tr('{0} 秒', item.duration.toFixed(2)) }}</strong
                ><small :class="{ late: item.late }">{{
                  item.late ? tr('已达时限') : tr('时限内')
                }}</small></span
              >
            </button>
            <button class="icon" :title="tr('回放停留片段')" @click="locate(item, true)">
              <Play />
            </button>
          </div>
          <Pager v-model="page" :total="filtered.length" :size="4" />
        </template>
      </template>
    </section>
  </div>
  <footer class="zone-footer">
    <small>{{
      tr(
        '{0}区域可重叠，分别统计。{1}',
        legacy
          ? tr('旧轨迹可能包含插值帧，建议重新识别。')
          : tr('按车牌中心连续命中估算，短暂漏检最多衔接 1 帧。'),
        t.sample ? tr('保存时将同时保存示例。') : '',
      )
    }}</small>
    <button class="button button--outline" @click="csv" :disabled="!total || !!issue || drawing">
      <Download />{{ tr('全部区域 CSV') }}
    </button>
    <button
      class="button button--primary"
      @click="keep"
      :disabled="
        busy ||
        !!issue ||
        drawing ||
        loading ||
        !!error ||
        (!zones.length && !t.zones?.items.length) ||
        (!!t.zones && saved === JSON.stringify(zones) && !!t.zones.items.length)
      "
    >
      <Bookmark />{{ tr('保存区域') }}
    </button>
  </footer>
</template>
