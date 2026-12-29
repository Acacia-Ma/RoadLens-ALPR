<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, onMounted, onUnmounted, ref, toRef, watch } from 'vue';
import {
  ChevronRight,
  ArrowDownToLine,
  CalendarDays,
  ChevronLeft,
  Image,
  Video,
  Camera,
  X,
  MousePointerClick,
  ChartColumn,
  Table2,
} from '@lucide/vue';
import { ui, filterLibrary, navigate } from '../lib/workspace';
import { csv, date, downloadCsv, displayNumber, entries, percent, plateColors, types } from '../lib/api';
import ToggleField from '../ui/ToggleField.vue';
import type { Task } from '../lib/types';
import {
  midnight,
  daySeries,
  countScale,
  taskMetrics,
  previousPeriod,
  metricChange,
} from '../lib/statistics';
import FirstTask from '../ui/FirstTask.vue';
import EmptyArt from '../ui/EmptyArt.vue';

const days = toRef(ui, 'statDays');
const today = ref(midnight(Date.now()));
let clock: number;
onMounted(() => {
  clock = window.setInterval(() => {
    today.value = midnight(Date.now());
  }, 60000);
});
onUnmounted(() => clearInterval(clock));
const selected = toRef(ui, 'statDay');
const timeline = computed(() => daySeries(ui.jobs, days.value, today.value));
if (!timeline.value.some((day) => day.date === selected.value)) selected.value = undefined;
const focusDay = ref(
  selected.value == null ? days.value - 1 : timeline.value.findIndex((d) => d.date === selected.value),
);
watch([days, today], () => {
  selected.value = undefined;
  focusDay.value = days.value - 1;
});
const chosen = computed(() => timeline.value.find((r) => r.date === selected.value));
const periodLabel = computed(() => timeline.value[0].name + ' – ' + timeline.value[days.value - 1].name);
const chosenIndex = computed(() => timeline.value.findIndex((d) => d.date === selected.value));
function stepDay(offset: number) {
  const i = chosenIndex.value + offset;
  if (i < 0 || i >= timeline.value.length) return;
  selected.value = timeline.value[i].date;
  focusDay.value = i;
}
function inspectRecords(number = '', color = '', source?: Task['kind']) {
  const from = chosen.value?.date ?? timeline.value[0].date;
  const end = chosen.value?.date ?? timeline.value[days.value - 1].date;
  const next = new Date(end);
  next.setDate(next.getDate() + 1);
  filterLibrary({
    from,
    until: next.getTime(),
    label: chosen.value?.label ?? periodLabel.value,
    number,
    color,
    source,
  });
}
const hasPeriod = computed(() => timeline.value.some((d) => d.tasks.length));
const ticks = computed(() =>
  countScale(Math.max(...timeline.value.flatMap((d) => [d.tasks.length, d.records]))),
);
const tasks = computed(
  () =>
    chosen.value?.tasks ??
    timeline.value
      .slice()
      .reverse()
      .flatMap((r) => r.tasks),
);
const all = computed(() => entries(tasks.value));
const items = computed(() => all.value.filter((e) => e.plate.decision !== 'ignored'));
const metrics = computed(() => taskMetrics(tasks.value));
const counts = computed(() => [...metrics.value.numbers].sort((a, b) => b[1] - a[1]).slice(0, 6));
const previous = computed(() =>
  ui.statCompare
    ? previousPeriod(
        ui.jobs,
        chosen.value?.date ?? timeline.value[0].date,
        chosen.value ? 1 : days.value,
      )
    : null,
);
const daily = computed(() =>
  timeline.value.map((d) => {
    const { count, records, numbers, pending, reviewRate } = taskMetrics(d.tasks);
    return {
      date: d.date,
      name: d.name,
      label: d.label,
      count,
      records,
      distinct: numbers.size,
      pending,
      reviewRate,
    };
  }),
);
const recentDays = computed(() => daily.value.slice().reverse());
const activeDate = ref<number>();
const detailScroll = ref<HTMLElement>();
watch(
  [selected, days, () => ui.statDetail],
  () => {
    activeDate.value = undefined;
    if (!ui.statDetail) return;
    const table = detailScroll.value;
    if (!table) return;
    const row = table.querySelector<HTMLTableRowElement>('tr.picked');
    if (!row) table.scrollTop = 0;
    else table.scrollTop = row.offsetTop - (table.clientHeight - row.clientHeight) / 2;
  },
  { flush: 'post' },
);
function exportSummary() {
  const rows = daily.value;
  const iso = (time: number) => date(time, true).slice(0, 10);
  downloadCsv(tr('每日汇总_{0}', iso(rows[0].date)) + '_' + iso(rows[rows.length - 1].date), [
    [tr('日期'), tr('完成任务'), tr('有效车牌记录'), tr('不同车牌号'), tr('待复核'), tr('已复核比例')],
    ...rows.map((r) => [
      iso(r.date),
      r.count,
      r.records,
      r.distinct,
      r.pending,
      r.reviewRate == null ? '' : percent(r.reviewRate),
    ]),
  ]);
}
const cards = computed(() => {
  const { count, records, numbers, pending, reviewRate } = metrics.value;
  const before = previous.value;
  return [
    {
      label: tr('完成任务'),
      key: 'count' as const,
      value: count,
      detail: chosen.value?.label ?? tr('日均 {0} 项', (count / days.value).toFixed(1)),
      change: before && metricChange(count, before.count, tr('项')),
    },
    {
      label: tr('有效车牌记录'),
      key: 'records' as const,
      value: records,
      detail: count ? tr('每项 {0} 条', (records / count).toFixed(1)) : tr('仅含有效读数'),
      change: before && metricChange(records, before.records, tr('条')),
    },
    {
      label: tr('不同车牌号'),
      key: 'distinct' as const,
      value: numbers.size,
      detail: tr('重复出现 {0} 个', [...numbers.values()].filter((n) => n > 1).length),
      change: before && metricChange(numbers.size, before.numbers.size, tr('个')),
    },
    {
      label: tr('已复核比例'),
      key: 'reviewRate' as const,
      value: reviewRate == null ? '—' : percent(reviewRate),
      detail: tr('待复核 {0} 条', pending),
      change: before && metricChange(reviewRate, before.reviewRate, '个百分点'),
    },
  ].map((card) => {
    const field = card.key;
    const max = field === 'reviewRate' ? 1 : Math.max(...daily.value.map((r) => r[field]), 1);
    const bars =
      chosen.value || !hasPeriod.value
        ? []
        : daily.value.map((row) => {
            const value = row[field];
            return { date: row.date, value, height: value == null ? '' : (value / max) * 100 + '%' };
          });
    return { ...card, bars };
  });
});
const sourceIcons = { image: Image, video: Video, camera: Camera };
const sources = computed(() =>
  (Object.keys(types) as (keyof typeof types)[]).map((key) => {
    const n = tasks.value.filter((j) => j.kind === key).length;
    return {
      key,
      name: types[key],
      icon: sourceIcons[key],
      n,
      ratio: tasks.value.length ? n / tasks.value.length : 0,
    };
  }),
);
const colors = computed(() => {
  const map = new Map<string, number>();
  for (const { plate: p } of items.value) map.set(p.color, (map.get(p.color) ?? 0) + 1);
  let offset = 0;
  return [...map.entries()]
    .sort((a, b) => b[1] - a[1])
    .map(([name, n]) => {
      const ratio = n / items.value.length;
      const arc = { name, n, ratio, offset, color: plateColors[name] || plateColors.未知 };
      offset += ratio;
      return arc;
    });
});
const focusedColor = ref('');
const hoveredColor = ref('');
watch([selected, days], () => {
  focusedColor.value = hoveredColor.value = '';
});
const highlighted = computed(() =>
  colors.value.find((c) => c.name === (hoveredColor.value || focusedColor.value)),
);
const sectors = computed(() =>
  colors.value
    .map((c) => {
      const tone =
        highlighted.value && c !== highlighted.value
          ? 'color-mix(in srgb, ' + c.color + ' 30%, var(--panel))'
          : c.color;
      return tone + ' ' + c.offset * 100 + '% ' + (c.offset + c.ratio) * 100 + '%';
    })
    .join(','),
);
function chooseRow(event: MouseEvent, i: number) {
  const row = event.currentTarget as HTMLTableRowElement;
  const range = window.getSelection();
  if (event.detail && range && !range.isCollapsed && row.contains(range.anchorNode)) return;
  row.querySelector('button')?.focus({ preventScroll: true });
  focusDay.value = days.value - 1 - i;
  const day = recentDays.value[i]?.date;
  selected.value = selected.value === day ? undefined : day;
}
function dayKey(e: KeyboardEvent, i: number) {
  if (e.key === 'Escape') {
    selected.value = undefined;
    return;
  }
  let next = i;
  if (e.key === 'ArrowLeft' || (ui.statDetail && e.key === 'ArrowUp')) next = i - 1;
  else if (e.key === 'ArrowRight' || (ui.statDetail && e.key === 'ArrowDown')) next = i + 1;
  else if (e.key === 'Home') next = 0;
  else if (e.key === 'End') next = days.value - 1;
  else return;
  e.preventDefault();
  const position = Math.max(0, Math.min(days.value - 1, next));
  focusDay.value = ui.statDetail ? days.value - 1 - position : position;
  const target = e.currentTarget as HTMLElement;
  const group = ui.statDetail ? target.closest('tbody') : target.parentElement;
  const buttons = group?.querySelectorAll<HTMLButtonElement>('button');
  const button = buttons?.[position];
  button?.focus({ preventScroll: true });
  if (ui.statDetail) button?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}
</script>
<template>
  <section class="statistics">
    <header class="page-controls row">
      <div class="tabs date-tabs" role="group" :aria-label="tr('统计时段')">
        <button
          v-for="d in [7, 14, 30]"
          :key="d"
          :class="{ on: days === d }"
          :aria-pressed="days === d"
          @click="
            days = d;
            selected = undefined;
          "
        >
          {{ tr('近 {0} 天', d) }}
        </button>
      </div>
      <small v-if="!chosen" class="period-label"><CalendarDays />{{ periodLabel }}</small>
      <div v-else class="row day-controls">
        <button class="icon" :title="tr('前一天')" :disabled="chosenIndex === 0" @click="stepDay(-1)">
          <ChevronLeft />
        </button>
        <button class="day-reset" @click="selected = undefined" :title="tr('清除单日筛选')">
          {{ chosen.label }}<X />
        </button>
        <button
          class="icon"
          :title="tr('后一天')"
          :disabled="chosenIndex >= days - 1"
          @click="stepDay(1)"
        >
          <ChevronRight />
        </button>
      </div>
      <span class="grow"></span>
      <ToggleField class="stat-compare" v-model="ui.statCompare">{{
        chosen ? tr('对比前一天') : tr('对比上期')
      }}</ToggleField>
      <button class="button button--outline" :disabled="!items.length" @click="csv(items)">
        <ArrowDownToLine />{{ chosen ? tr('导出当天记录') : tr('导出有效记录') }}
      </button>
    </header>
    <div class="kpis stat-cards metric-band" aria-live="polite">
      <div class="card" v-for="c in cards" :key="c.label">
        <div class="row">
          {{ c.label }}
          <div class="metric-series" aria-hidden="true" v-if="c.bars.length" :class="c.key">
            <i
              v-for="b in c.bars"
              :key="b.date"
              :class="{ hot: activeDate === b.date, missing: b.value == null }"
              :style="{ height: b.height }"
            />
          </div>
        </div>
        <div class="metric">
          <strong>{{ c.value }}</strong><small>{{ c.detail }}</small>
        </div>
        <div class="comparison" v-if="previous">
          <small>{{ tr('较 {0}', previous.name) }}</small>
          <span>{{ c.change }}</span>
        </div>
      </div>
    </div>
    <FirstTask v-if="!ui.jobs.length && !chosen" class="card" page="stats" />
    <div v-else-if="!hasPeriod" class="card empty page-empty">
      <EmptyArt kind="chart" /><strong>{{ tr('本时段暂无完成的任务') }}</strong>
      <span>{{ tr('保存示例或完成识别后，可查看每日任务量、车牌分布和复核进度。') }}</span>
      <button class="button button--outline" @click="navigate('desk')">
        {{ tr('前往识别工作台') }}
      </button>
    </div>
    <template v-else>
      <div class="charts">
        <section class="card trend">
          <div class="row daily-title">
            <h2>{{ tr('识别趋势') }}</h2>
            <span class="grow"></span>
            <template v-if="!ui.statDetail">
              <small class="legend">{{ tr('任务') }}</small>
              <small class="legend records">{{ tr('记录') }}</small>
            </template>
            <button
              v-else
              class="link summary-download"
              @click="exportSummary"
              :title="tr('导出本时段全部 {0} 天的汇总', days)"
            >
              <ArrowDownToLine />{{ tr('导出 {0} 天', days) }}
            </button>
            <div role="group" class="view-toggle" :aria-label="tr('识别趋势显示方式')">
              <button
                class="icon"
                :title="tr('趋势图')"
                :aria-pressed="!ui.statDetail"
                @click="ui.statDetail = false"
              >
                <ChartColumn />
              </button>
              <button
                class="icon"
                :title="tr('每日明细')"
                :aria-pressed="ui.statDetail"
                @click="ui.statDetail = true"
              >
                <Table2 />
              </button>
            </div>
          </div>
          <div class="daily-table" v-if="ui.statDetail" ref="detailScroll" :key="days">
            <table :aria-label="tr('每日识别明细')">
              <thead>
                <tr>
                  <th scope="col">{{ tr('日期') }}</th>
                  <th scope="col">{{ tr('任务') }}</th>
                  <th scope="col">{{ tr('记录') }}</th>
                  <th scope="col" class="unique">{{ tr('不同号码') }}</th>
                  <th scope="col">{{ tr('待复核') }}</th>
                  <th scope="col">{{ tr('已复核') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(r, i) in recentDays"
                  :key="r.date"
                  :class="{ picked: selected === r.date }"
                  @click="chooseRow($event, i)"
                  @pointerenter="activeDate = r.date"
                  @pointerleave="activeDate = undefined"
                >
                  <th scope="row">
                    <button
                      :aria-pressed="selected === r.date"
                      :aria-label="
                        tr(
                          '{0}，完成 {1} 个任务，{2} 条有效记录，{3} 条待复核',
                          r.label,
                          r.count,
                          r.records,
                          r.pending,
                        )
                      "
                      :tabindex="focusDay === days - 1 - i ? 0 : -1"
                      @focus="
                        focusDay = days - 1 - i;
                        activeDate = r.date;
                      "
                      @blur="activeDate = undefined"
                      @keydown="dayKey($event, i)"
                    >
                      {{ r.name }}
                    </button>
                  </th>
                  <td>{{ r.count }}</td>
                  <td>{{ r.records }}</td>
                  <td class="unique">{{ r.distinct }}</td>
                  <td>{{ r.pending }}</td>
                  <td>{{ r.reviewRate == null ? '—' : percent(r.reviewRate) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div
            v-else
            class="stat-plot"
            role="group"
            :aria-label="tr('每日识别趋势，使用左右方向键浏览，按回车筛选')"
          >
            <div class="graph-grid" aria-hidden="true">
              <i v-for="t in ticks" :key="t"
                ><span>{{ t }}</span></i
              >
            </div>
            <button
              class="bin"
              v-for="(d, i) in timeline"
              :key="d.date"
              :style="{ '--tip-shift': (-(i + 0.5) / days) * 100 + '%' }"
              :tabindex="focusDay === i ? 0 : -1"
              @focus="
                focusDay = i;
                activeDate = d.date;
              "
              @blur="activeDate = undefined"
              @pointerenter="activeDate = d.date"
              @pointerleave="activeDate = undefined"
              @keydown="dayKey($event, i)"
              :aria-pressed="selected === d.date"
              :aria-label="
                tr('{0}，完成 {1} 个任务，{2} 条有效记录', d.label, d.tasks.length, d.records)
              "
              @click="selected = selected === d.date ? undefined : d.date"
            >
              <span class="column" aria-hidden="true">
                <i :style="{ height: (100 * d.tasks.length) / ticks[0] + '%' }"></i>
                <i :style="{ height: (100 * d.records) / ticks[0] + '%' }"></i>
              </span>
              <small v-if="days === 7 || (days === 14 && i % 2 === 1) || (days === 30 && i % 5 === 4)">{{
                d.name
              }}</small>
              <span class="tip">{{
                tr('{0} · {1} 个任务 · {2} 条记录', d.name, d.tasks.length, d.records)
              }}</span>
            </button>
          </div>
          <small class="chart-hint"
            ><MousePointerClick />{{
              chosen
                ? tr('已筛选 {0}，再次点击可查看全部日期', chosen.label)
                : tr('选择日期可查看当天的数据')
            }}</small
          >
        </section>
        <section class="card breakdown">
          <h2>{{ tr('车牌颜色') }}</h2>
          <div class="colors row" v-if="items.length">
            <div class="ring" :style="{ background: 'conic-gradient(' + sectors + ')' }">
              <div>
                <strong>{{ highlighted?.n ?? items.length }}</strong><small>{{
                  highlighted ? tr(highlighted.name) : tr('有效记录')
                }}</small>
              </div>
            </div>
            <div class="legend-list">
              <button
                v-for="c in colors"
                :key="c.name"
                @pointerenter="hoveredColor = c.name"
                @pointerleave="hoveredColor = ''"
                @focus="focusedColor = c.name"
                @blur="focusedColor = ''"
                @click="inspectRecords('', c.name)"
                :title="tr('查看当前时段此颜色的有效记录')"
              >
                <i :style="{ background: c.color }"></i>{{ tr(c.name) }}<b>{{ c.n }}</b
                ><small>{{ percent(c.ratio) }}</small>
              </button>
            </div>
          </div>
          <div class="empty" v-else>{{ tr('暂无有效车牌') }}</div>
        </section>
        <section class="card ranking">
          <div class="row">
            <h2>{{ tr('高频号码') }}</h2>
            <span class="grow"></span><small>{{ tr('按记录数排序') }}</small>
          </div>
          <button
            class="rank"
            v-for="([number, n], i) in counts"
            :key="number"
            @click="inspectRecords(number)"
            :title="tr('查看当前时段此号码的有效记录')"
          >
            <small>{{ i + 1 }}</small><strong>{{ displayNumber(number) }}</strong>
            <span class="meter"><b :style="{ width: (n / counts[0][1]) * 100 + '%' }"></b></span>
            <span>{{ tr('{0} 次', n) }}</span><ChevronRight />
          </button>
          <div class="empty" v-if="!counts.length">{{ tr('暂无有效号码') }}</div>
        </section>
        <section class="card channel-list">
          <div class="row">
            <h2>{{ tr('任务来源') }}</h2>
            <span class="grow"></span><small>{{ tr('按完成任务数') }}</small>
          </div>
          <button
            v-for="s in sources"
            :key="s.key"
            class="source-bar"
            :class="s.key"
            :disabled="!s.n"
            :title="tr('查看当前时段{0}的有效车牌记录', s.name)"
            @click="inspectRecords('', '', s.key)"
          >
            <div class="row">
              <i><component :is="s.icon" /></i>{{ s.name }}<span class="grow"></span>
              <strong>{{ tr('{0} 项', s.n) }}</strong><small>{{
                tasks.length ? percent(s.ratio) : '—'
              }}</small
              ><ChevronRight />
            </div>
            <div class="meter"><b :style="{ width: percent(s.ratio) }"></b></div>
          </button>
        </section>
      </div>
      <small class="stat-note">{{
        tr(
          '按任务创建日期统计，包含今天。有效记录排除已忽略项，视频按轨迹计数。点击颜色、号码或来源可查看当前时段内的匹配记录。',
        )
      }}</small>
    </template>
  </section>
</template>
