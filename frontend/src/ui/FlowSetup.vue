<script setup lang="ts">
import { tr } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import { computed, ref, watch } from 'vue';
import {
  Film,
  Play,
  SlidersHorizontal,
  ArrowUpRight,
  Plus,
  ChevronsRight,
  CheckCheck,
  CalendarDays,
} from '@lucide/vue';
import { asset, date, searchJob, stamp } from '../lib/api';
import { borrowed, defaultLine, lineText, type Rule } from '../lib/flow';
import { localDay, gates } from '../lib/traffic';
import type { Task, CountLine } from '../lib/types';
import { colors } from '../lib/zones';
import { importFiles, openJob } from '../lib/workspace';
import Pager from './Pager.vue';

const props = defineProps<{ videos: Task[] }>();
const emit = defineEmits<{ run: [jobs: Task[], rule: Rule]; demo: [] }>();
const selection = defineModel<string[]>({ required: true });
const size = 8;
const q = ref(''),
  station = ref(''),
  from = ref(''),
  until = ref(''),
  clock = ref(false),
  page = ref(1);
const focus = ref(''),
  mode = ref<'own' | 'line' | 'borrow'>('own');
const shared = ref(''),
  line = ref<CountLine>({ ...defaultLine });
const stations = computed(() =>
  Array.from(
    new Set(props.videos.map((t) => t.context?.station).filter((s): s is string => !!s)),
  ).sort(),
);
const eligible = computed(() => props.videos.filter((t) => !!t.zones?.items.length || t.counter));
const source = computed(() => eligible.value.find((t) => t.id === shared.value));
const rule = computed<Rule>(() =>
  mode.value === 'own'
    ? {}
    : mode.value === 'line'
      ? { line: line.value }
      : source.value
        ? borrowed(source.value)
        : {},
);
const badDates = computed(() => !!from.value && !!until.value && from.value > until.value);
const filtered = computed(() =>
  props.videos.filter((t) => {
    const day = t.context?.captured == null ? '' : localDay(t.context.captured);
    return (
      (!station.value || station.value === t.context?.station) &&
      searchJob(t, q.value) &&
      (!from.value || day >= from.value) &&
      (!until.value || (day && day <= until.value)) &&
      (!clock.value || !!day)
    );
  }),
);
const chosen = computed(() => new Set(selection.value));
const tasks = computed(() => props.videos.filter((t) => chosen.value.has(t.id)));
const checked = computed(() => filtered.value.filter((t) => chosen.value.has(t.id)).length);
const rows = computed(() => filtered.value.slice((page.value - 1) * size, page.value * size));
const active = computed(
  () =>
    props.videos.find((t) => t.id === focus.value) ||
    tasks.value[0] ||
    filtered.value[0] ||
    props.videos[0],
);
const sampleLine = computed(() => rule.value.line || active.value?.counter || defaultLine);
const sampleZones = computed(() => rule.value.zones ?? active.value?.zones?.items ?? []);
const duration = computed(() => tasks.value.reduce((n, t) => n + t.frames! / t.fps!, 0));
const withZones = computed(
  () => tasks.value.filter((t) => (rule.value.zones ?? t.zones?.items)?.length).length,
);
const mismatch = computed(() => {
  const s = source.value;
  return (
    mode.value === 'borrow' &&
    s &&
    tasks.value.some((t) => Math.abs((s.width! * t.height!) / (t.width! * s.height!) - 1) > 0.01)
  );
});
watch(
  eligible,
  (items) => {
    if (!items.some((t) => t.id === shared.value)) shared.value = items[0]?.id || '';
  },
  { immediate: true },
);
watch([q, station, from, until, clock], () => {
  page.value = 1;
});
watch(
  () => props.videos,
  (items) => {
    const ids = new Set(items.map((t) => t.id));
    if (selection.value.some((id) => !ids.has(id)))
      selection.value = selection.value.filter((id) => ids.has(id));
  },
);
function toggleAll() {
  const ids = new Set(filtered.value.map((t) => t.id));
  selection.value =
    checked.value === ids.size
      ? selection.value.filter((id) => !ids.has(id))
      : [...new Set([...selection.value, ...ids])];
}
function clear() {
  q.value = station.value = from.value = until.value = '';
  clock.value = false;
}
</script>
<template>
  <div v-if="!videos.length" class="card flow-intro">
    <div class="flow-cover">
      <img :src="'/api/examples/clip?thumb=1'" :alt="tr('道路行车示例')" /><i></i
      ><span><Film />{{ tr('内置示例 · 道路行车') }}</span>
    </div>
    <div>
      <h2>{{ tr('从视频里找到过线和停留事件') }}</h2>
      <p>
        {{
          tr(
            '选择已完成的视频，统计各时段的过线方向和区域停留。点击一条记录可定位原帧，或剪辑前后画面。',
          )
        }}
      </p>
      <div class="row">
        <button class="button button--primary" @click="emit('demo')"><Play />{{ tr('分析示例') }}</button
        ><button class="button button--outline" @click="importFiles([])">
          <Plus />{{ tr('导入视频') }}
        </button>
      </div>
      <small>{{ tr('首次运行需要在本机识别示例。试用不会添加正式任务。') }}</small>
    </div>
  </div>
  <div v-else class="flow-grid">
    <section class="card flow-library">
      <div class="row flow-caption">
        <Film />
        <h2>{{ tr('选择视频') }}</h2>
        <small class="grow">{{ tr('{0} 段可用', videos.length) }}</small>
        <button class="link" @click="emit('demo')"><Play />{{ tr('分析示例') }}</button>
      </div>
      <div class="flow-search row">
        <SearchField
          v-model="q"
          :placeholder="tr('搜索视频、车牌或点位')"
          :aria-label="tr('搜索分析视频')"
        />
        <select :aria-label="tr('视频点位')" v-model="station">
          <option value="">{{ tr('全部点位') }}</option>
          <option v-for="s in stations" :key="s">{{ s }}</option>
        </select>
      </div>
      <div class="row flow-date">
        <span class="row"><CalendarDays />{{ tr('拍摄日期') }}</span>
        <input class="input" type="date" :aria-label="tr('拍摄起始日期')" v-model="from" />{{ tr('至')
        }}<input class="input" type="date" :aria-label="tr('拍摄截止日期')" v-model="until" />
        <label class="row"><input type="checkbox" v-model="clock" />{{ tr('仅有拍摄时间') }}</label>
        <button v-if="q || station || from || until || clock" class="link" @click="clear">
          {{ tr('重置') }}
        </button>
      </div>
      <div class="row flow-select">
        <label class="row"
          ><input
            type="checkbox"
            :aria-label="tr('全选筛选视频')"
            :checked="!!filtered.length && checked === filtered.length"
            :indeterminate="!!checked && checked < filtered.length"
            :disabled="!filtered.length"
            @change="toggleAll"
          />{{ tr('全选筛选结果 ({0})', filtered.length) }}</label
        >
        <span class="grow"></span
        ><small v-if="tasks.length > checked">{{ tr('另有 {0} 段已选', tasks.length - checked) }}</small>
        <button class="link" :disabled="!selection.length" @click="selection = []">
          {{ tr('清空所选') }}
        </button>
      </div>
      <div v-if="!filtered.length" class="empty">
        <Film /><strong>{{ badDates ? tr('请检查起止日期') : tr('没有符合条件的视频') }}</strong
        ><button class="link" @click="clear">{{ tr('重置筛选') }}</button>
      </div>
      <div
        class="flow-video"
        v-for="t in rows"
        :class="{ selected: chosen.has(t.id), active: t.id === active?.id }"
        :key="t.id"
      >
        <label class="row"
          ><input
            type="checkbox"
            :value="t.id"
            :aria-label="tr('选择视频 {0}', t.name)"
            v-model="selection"
            @change="focus = t.id"
          />
          <span class="flow-thumb"
            ><img :src="asset(t, 'thumb.jpg')" alt="" loading="lazy" /><small>{{
              stamp(t.frames! / t.fps!, true)
            }}</small></span
          >
        </label>
        <button class="flow-vname" :title="tr('预览 {0}', t.name)" @click="focus = t.id">
          <strong class="ellipsis">{{ t.name }}</strong><small class="ellipsis"
            >{{ t.context?.station || tr('未填点位')
            }}{{
              t.context?.direction && t.context.direction !== 'unknown'
                ? ' · ' + gates[t.context.direction]
                : ''
            }}　{{
              t.context?.captured == null ? tr('未填拍摄时间') : date(t.context.captured, true)
            }}</small
          >
          <small class="ellipsis">{{
            tr(
              '{0} 条有效轨迹　{1}　{2} 个区域',
              t.plates.filter((p) => p.decision !== 'ignored').length,
              t.counter ? lineText(t.counter) : tr('默认中线'),
              t.zones?.items.length || 0,
            )
          }}</small>
        </button>
        <button class="icon" :title="tr('回到视频设置计数线和区域')" @click="openJob(t)">
          <ArrowUpRight />
        </button>
      </div>
      <Pager v-if="filtered.length > size" v-model="page" :total="filtered.length" :size="size" />
    </section>
    <section class="card flow-config">
      <div class="row flow-caption">
        <SlidersHorizontal />
        <h2>{{ tr('分析规则') }}</h2>
        <span class="grow"></span><small>{{ tr('仅应用于本次') }}</small>
      </div>
      <div class="flow-tabs">
        <button :aria-pressed="mode === 'own'" @click="mode = 'own'">{{ tr('各段设置') }}</button>
        <button :aria-pressed="mode === 'line'" @click="mode = 'line'">{{ tr('统一计数线') }}</button>
        <button :aria-pressed="mode === 'borrow'" @click="mode = 'borrow'">{{ tr('套用规则') }}</button>
      </div>
      <p v-if="mode === 'own'">
        {{ tr('沿用各段保存的计数线和区域。未设置计数线时，使用画面竖直中线。') }}
      </p>
      <template v-if="mode === 'line'">
        <div class="flow-axis row">
          <select :aria-label="tr('统一计数线方向')" v-model="line.axis">
            <option value="x">{{ tr('竖线') }}</option>
            <option value="y">{{ tr('横线') }}</option>
          </select>
          <input
            type="range"
            v-model.number="line.position"
            min="1"
            max="99"
            :aria-label="tr('统一计数线位置')"
          /><b>{{ line.position }}%</b>
        </div>
        <p>{{ tr('所有视频使用这条线，区域仍沿用各段设置。') }}</p>
      </template>
      <template v-if="mode === 'borrow'">
        <select
          class="flow-borrow"
          :aria-label="tr('规则来源视频')"
          v-model="shared"
          v-if="eligible.length"
        >
          <option v-for="t in eligible" :key="t.id" :value="t.id">
            {{
              tr(
                '{0} · {1} · {2} 个区域 · {3}',
                t.name,
                t.context?.station || date(t.created),
                t.zones?.items.length || 0,
                t.id.slice(0, 6),
              )
            }}
          </option>
        </select>
        <p v-if="!source">{{ tr('没有已保存的规则。请先在工作台为视频设置计数线或区域。') }}</p>
        <p v-else>{{ tr('按画面比例套用此视频的计数线和区域。建议选择同一固定机位的录像。') }}</p>
        <p class="flow-warn" v-if="mismatch">{{ tr('所选画面宽高比不同，请逐段预览核对位置。') }}</p>
      </template>
      <template v-if="active">
        <div class="flow-preview">
          <img
            :src="asset(active, 'thumb.jpg')"
            :style="{ aspectRatio: active.width + '/' + active.height }"
            :alt="tr('分析规则预览')"
          />
          <svg viewBox="0 0 10000 10000" preserveAspectRatio="none" aria-hidden="true">
            <polygon
              v-for="(z, i) in sampleZones"
              :key="i"
              :points="z.points.map((p) => p.join(',')).join(' ')"
              :stroke="colors[i]"
              :fill="colors[i]"
              fill-opacity=".18"
              stroke-width="1.5"
              vector-effect="non-scaling-stroke"
            />
            <line
              :x1="sampleLine.axis === 'x' ? sampleLine.position * 100 : 0"
              :x2="sampleLine.axis === 'x' ? sampleLine.position * 100 : 10000"
              :y1="sampleLine.axis === 'y' ? sampleLine.position * 100 : 0"
              :y2="sampleLine.axis === 'y' ? sampleLine.position * 100 : 10000"
              stroke="white"
              stroke-width="2"
              stroke-dasharray="5 3"
              vector-effect="non-scaling-stroke"
            />
          </svg>
        </div>
        <div class="flow-ref row">
          <span class="ellipsis">{{ active.name }}</span><small>{{ lineText(sampleLine) }}</small>
        </div>
        <div class="flow-zone-chips" v-if="sampleZones.length">
          <span v-for="(z, i) in sampleZones" :key="i"
            ><i :style="{ background: colors[i] }"></i>{{ z.name }} ≥ {{ z.limit / 10 }} s</span
          >
        </div>
      </template>
      <div class="flow-choice row">
        <CheckCheck /><strong>{{ tr('已选 {0} 段', tasks.length) }}</strong
        ><span class="grow"></span
        ><small>{{ tr('{0} · {1} 段含区域', stamp(duration, true), withZones) }}</small>
      </div>
      <p class="flow-warn" v-if="tasks.length > 100">
        {{ tr('每次最多分析 100 段视频，请缩小范围。') }}
      </p>
      <button
        class="button button--primary"
        :disabled="!tasks.length || tasks.length > 100 || (mode === 'borrow' && !source)"
        @click="emit('run', tasks, rule)"
      >
        {{ tr('开始分析') }}<ChevronsRight />
      </button>
      <small>{{ tr('直接读取已有的识别轨迹，不重新推理。') }}</small>
    </section>
  </div>
</template>
