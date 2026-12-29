<script setup lang="ts">
import { tr, systemText } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import { ask } from '../lib/confirmation';
import { computed, ref, watch } from 'vue';
import {
  ArrowLeft,
  ArrowLeftRight,
  Scissors,
  Film,
  Clock3,
  FileText,
  FileDown,
  MapPin,
  Timer,
  TriangleAlert,
  ArrowUpRight,
  Archive,
  Shield,
  TableProperties,
  ChartNoAxesColumn,
  CheckCheck,
  CarFront,
} from '@lucide/vue';
import type { Task, Bundle } from '../lib/types';
import {
  asset,
  api,
  date,
  displayNumber,
  includesText,
  decision,
  stamp,
  downloadCsv,
  saveBlob,
} from '../lib/api';
import { openClip, navigate, ui, warn, poll } from '../lib/workspace';
import {
  summarize,
  hourly,
  byTime,
  cautions,
  overlaps,
  lineText,
  clipList,
  eventClip,
  localInstant,
  type Analysis,
  type FlowEvent,
  type FlowIssue,
} from '../lib/flow';
import { flowCsv, report } from '../lib/flowReport';
import printStyle from '../styles/report.css?raw';
import Pager from './Pager.vue';
import FlowGroups from './FlowGroups.vue';
import { defaultGrouping, groupLabel, type Grouping, type GroupRow } from '../lib/flowGroups';
const summary = ref(false);
const grouping = ref<Grouping>({ ...defaultGrouping });
const focusGroup = ref<{ keys: Set<string>; title: string }>();
function drill(g: GroupRow) {
  focusGroup.value = { keys: new Set(g.keys), title: groupLabel(g) };
  summary.value = false;
}
function toggleSummary() {
  focusGroup.value = undefined;
  summary.value = !summary.value;
}
const props = defineProps<{
  rows: Analysis[];
  tasks: Map<string, Task>;
  issues: FlowIssue[];
  demo: boolean;
}>();
defineEmits<{ reset: [] }>();
const sources = computed(() => new Map(props.rows.map((r) => [r.id, r])));
const source = (e: FlowEvent) => sources.value.get(e.id)!;
const totalTime = computed(() => props.rows.reduce((s, r) => s + r.frames / r.fps, 0));
const events = computed(() => props.rows.flatMap((r) => r.events).sort(byTime));
const totals = computed(() => summarize(events.value));
const notices = computed(() => cautions(props.rows));
const dupes = computed(() => overlaps(props.rows));
const chart = computed(() => hourly(events.value));
const peak = computed(() => Math.max(1, ...chart.value.map((h) => h.line + h.zone)));
const haveClock = computed(() => events.value.length > totals.value.missing);
const grouped = computed(() => props.rows.map((r) => ({ r, s: summarize(r.events) })));
// Keep the filter value independent of translated direction names. Zone
// names belong to the user even when they also name a compass direction.
const labelKey = (e: FlowEvent) => e.kind + ':' + (e.filterKey ?? e.label);
const labelOf = (e: FlowEvent) =>
  e.kind === 'line' ? tr('过线 · {0}', tr(e.label)) : tr('区域 · {0}', e.label);
const labels = computed(() => new Map(events.value.map((e) => [labelKey(e), labelOf(e)])));
const category = ref(''),
  hour = ref(-1),
  file = ref(''),
  text = ref(''),
  label = ref(''),
  status = ref('');
const hide = ref(true),
  padding = ref(1),
  merge = ref(true),
  sending = ref(false),
  mode = ref('redacted');
const page = ref(1),
  size = 10;
const selected = ref(new Set<string>());
const hourLabel = (h: number) => String(h).padStart(2, '0') + ':00';
const matched = computed(() =>
  events.value.filter(
    (e) =>
      (!category.value || e.kind === category.value || (category.value === 'late' && e.late)) &&
      (hour.value === -1 ||
        (e.when === null ? hour.value === -2 : new Date(e.when).getHours() === hour.value)) &&
      (!file.value || e.id === file.value) &&
      (!label.value || labelKey(e) === label.value) &&
      (!status.value || status.value === e.decision) &&
      (!text.value || includesText(e.number, text.value)),
  ),
);
const filtered = computed(() =>
  focusGroup.value ? matched.value.filter((e) => focusGroup.value!.keys.has(e.key)) : matched.value,
);
const visible = computed(() => filtered.value.slice((page.value - 1) * size, page.value * size));
const picked = computed(() => filtered.value.filter((e) => selected.value.has(e.key)));
const clips = computed(() => clipList(picked.value, props.rows, padding.value, merge.value));
const tooMany = computed(
  () => clips.value.length > 100 || clips.value.some((c) => c.tracks.length > 100),
);
const limited = computed(
  () =>
    !!(
      focusGroup.value ||
      category.value ||
      hour.value !== -1 ||
      file.value ||
      text.value ||
      label.value ||
      status.value
    ),
);
const categories = computed(() => [
  ['line', tr('过线')],
  ['zone', tr('区域停留')],
  ['late', tr('达到阈值')],
]);
const scope = computed(() => {
  const tags: string[] = [];
  if (focusGroup.value) tags.push(focusGroup.value.title);
  if (file.value)
    tags.push(
      tr('视频 V{0}', String(props.rows.findIndex((r) => r.id === file.value) + 1).padStart(2, '0')),
    );
  if (hour.value !== -1)
    tags.push(hour.value === -2 ? tr('未填拍摄时间') : tr('{0} 时段', hourLabel(hour.value)));
  if (category.value) tags.push(categories.value.find((c) => c[0] === category.value)![1]);
  if (label.value) tags.push(labels.value.get(label.value) ?? '');
  if (text.value) tags.push(hide.value ? tr('已按号码筛选') : tr('包含 {0}', text.value));
  if (status.value) tags.push(decision[status.value as keyof typeof decision]);
  return tags.join(' · ') || tr('全部事件');
});
function resetFilters() {
  focusGroup.value = undefined;
  category.value = file.value = text.value = label.value = status.value = '';
  hour.value = -1;
}
watch([category, hour, file, text, label, status], () => {
  focusGroup.value = undefined;
});
watch([category, hour, file, text, label, status, focusGroup], () => {
  page.value = 1;
  selected.value.clear();
});
function selectAll() {
  selected.value =
    selected.value.size === filtered.value.length
      ? new Set()
      : new Set(filtered.value.map((e) => e.key));
}
function view(e: FlowEvent) {
  const task = props.tasks.get(e.id)!;
  navigate('desk', (task.sample ? 'example/' + task.sample : 'task/' + e.id) + '?f=' + e.first);
}
function clip(e: FlowEvent) {
  const r = source(e);
  const { start, end, tracks } = eventClip(e, r, padding.value);
  openClip(props.tasks.get(e.id)!, {
    start,
    end,
    tracks,
    at: e.first,
    caption: labelOf(e),
    line: e.kind === 'line' ? r.line : undefined,
    zone: e.zone != null ? r.zones[e.zone] : undefined,
  });
}
async function bundle() {
  if (sending.value || !clips.value.length || tooMany.value || props.demo || ui.bundle) return;
  const selection = clips.value;
  const index = flowCsv(picked.value, props.rows, selection);
  if (
    mode.value === 'annotated' &&
    !(await ask({
      tone: 'privacy',
      title: tr('打包 {0} 个标注片段？', selection.length),
      message: tr('这些片段会保留可辨认的车牌和原始画面。请确认分享范围。'),
      action: tr('继续打包'),
    }))
  )
    return;
  if (ui.bundle || sending.value) return;
  sending.value = true;
  try {
    const result = await api<Bundle>('bundles/clips', {
      mode: mode.value,
      clips: selection.map(({ id, start, end, tracks }) => ({ id, start, end, tracks })),
    });
    ui.clipIndex = { id: result.id, rows: index };
    ui.bundle = result;
    void poll();
  } catch (e) {
    warn(e);
  } finally {
    sending.value = false;
  }
}
function downloadReport() {
  saveBlob(
    new Blob(
      [
        report(
          props.rows,
          filtered.value,
          props.issues,
          hide.value,
          scope.value,
          grouping.value,
          printStyle,
        ),
      ],
      {
        type: 'text/html;charset=utf-8',
      },
    ),
    tr('车流分析{0}', hide.value ? tr('-编号版') : '') + '.html',
  );
}
</script>
<template>
  <div class="flow-summary row">
    <button class="button button--outline" @click="$emit('reset')">
      <ArrowLeft />{{ tr('修改范围') }}
    </button>
    <strong>{{ tr('{0} 段视频', rows.length) }}</strong><span class="mono">{{
      stamp(totalTime, true)
    }}</span
    ><span class="grow"></span>
    <label class="row" :title="tr('仅对 HTML 报告生效。保留点位、区域和时间。')"
      ><input type="checkbox" v-model="hide" />{{ tr('报告隐藏号码和文件名') }}</label
    >
    <button
      class="button button--outline"
      :title="tr('导出当前筛选范围，可离线打印')"
      @click="downloadReport"
    >
      <FileText />{{ tr('导出报告') }}
    </button>
  </div>
  <div class="flow-metrics metric-band">
    <button
      class="card"
      :aria-pressed="category === 'line'"
      @click="category = category === 'line' ? '' : 'line'"
    >
      <span><ArrowLeftRight />{{ tr('过线次数') }}</span
      ><b>{{ totals.crossings }}</b
      ><small>{{ tr('每条轨迹首次过线') }}</small>
    </button>
    <div class="card">
      <span><CarFront />{{ tr('不同过线号码') }}</span
      ><b>{{ totals.numbers }}</b
      ><small>{{ tr('按非空号码去重') }}</small>
    </div>
    <button
      class="card"
      :aria-pressed="category === 'zone'"
      @click="category = category === 'zone' ? '' : 'zone'"
    >
      <span><MapPin />{{ tr('区域停留') }}</span
      ><b>{{ totals.visits }}</b
      ><small>{{ tr('按区域、进入次数计') }}</small>
    </button>
    <button
      class="card"
      :aria-pressed="category === 'late'"
      @click="category = category === 'late' ? '' : 'late'"
    >
      <span><Timer />{{ tr('达到停留阈值') }}</span
      ><b>{{ totals.late }}</b
      ><small>{{ tr('按各区域阈值判定') }}</small>
    </button>
  </div>
  <div v-if="notices.length || issues.length" class="flow-notice">
    <TriangleAlert />
    <div>
      <span v-for="n in notices" :key="n">{{ n }} </span>
      <details v-if="issues.length">
        <summary>{{ tr('有 {0} 段未纳入统计', issues.length) }}</summary>
        <p v-for="i in issues" :key="i.id">{{ i.name }} · {{ systemText(i.error) }}</p>
      </details>
    </div>
  </div>
  <div class="flow-analysis" :class="{ solo: !haveClock }">
    <section v-if="haveClock" class="card flow-hours">
      <div class="row flow-caption">
        <ChartNoAxesColumn />
        <h2>{{ tr('小时分布') }}</h2>
        <span class="grow"></span> <small><i></i>{{ tr('过线') }}</small
        ><small><i></i>{{ tr('停留') }}</small>
      </div>
      <div class="flow-hist">
        <button
          v-for="(h, i) in chart"
          :key="i"
          :aria-pressed="hour === i"
          :disabled="!(h.zone + h.line)"
          :aria-label="tr('{0} 过线 {1} 停留 {2}', hourLabel(i), h.line, h.zone)"
          :title="tr('{0} · 过线 {1} 次 · 停留 {2} 次', hourLabel(i), h.line, h.zone)"
          @click="hour = hour === i ? -1 : i"
        >
          <span v-if="h.line + h.zone">{{ h.line + h.zone }}</span><i
            class="zones"
            :style="{ height: (85 * h.zone) / peak + '%' }"
          ></i
          ><i :style="{ height: (85 * h.line) / peak + '%' }"></i>
          <small>{{ String(i).padStart(2, '0') }}</small>
        </button>
      </div>
      <small>{{ tr('按事件开始时间汇总本地小时。选择柱形可筛选明细。') }}</small>
    </section>
    <section class="card flow-sources">
      <div class="row flow-caption">
        <Film />
        <h2>{{ tr('分段统计') }}</h2>
        <span class="grow"></span><small>{{ tr('过线 / 停留 / 达阈值') }}</small>
      </div>
      <div class="flow-source-list">
        <button
          v-for="({ r, s }, i) in grouped"
          :key="r.id"
          :aria-pressed="file === r.id"
          @click="file = file === r.id ? '' : r.id"
          :title="r.name + ' · ' + lineText(r.line) + ' · ' + r.zones.length + tr(' 个区域')"
        >
          <span class="mono">V{{ String(i + 1).padStart(2, '0') }}</span>
          <span class="flow-source-title">
            <strong class="ellipsis">{{ r.name }}</strong>
            <small class="ellipsis"
              >{{ r.station || tr('未填点位') }} ·
              {{ r.captured === null ? tr('未填拍摄时间') : date(r.captured) }} ·
              {{ lineText(r.line) }}</small
            >
          </span>
          <TriangleAlert class="flow-warn" v-if="dupes.has(r.id)" :aria-label="tr('时段重叠')" />
          <b>{{ s.crossings }}</b><b>{{ s.visits }}</b
          ><b>{{ s.late }}</b>
        </button>
      </div>
    </section>
  </div>
  <section class="card flow-detail">
    <div class="flow-caption row">
      <Clock3 />
      <h2>{{ summary ? tr('分组汇总') : tr('事件明细') }}</h2>
      <span class="chip">{{ filtered.length }} / {{ events.length }}</span
      ><span class="grow"></span>
      <button class="link" v-if="limited" @click="resetFilters">{{ tr('清除筛选') }}</button>
      <button v-if="events.length" class="button button--outline" @click="toggleSummary">
        <TableProperties />{{ summary ? tr('事件明细') : focusGroup ? tr('返回汇总') : tr('分组汇总') }}
      </button>
      <button
        class="button button--outline"
        :disabled="!filtered.length"
        :title="tr('包含实际车牌号、视频文件名和时间')"
        @click="downloadCsv(tr('车流事件'), flowCsv(filtered, rows))"
      >
        <FileDown />{{ tr('明细 CSV') }}
      </button>
    </div>
    <div class="row flow-filter">
      <SearchField v-model="text" :aria-label="tr('筛选事件车牌')" :placeholder="tr('搜索车牌号')" />
      <select :aria-label="tr('事件类型')" v-model="category">
        <option value="">{{ tr('全部事件') }}</option>
        <option v-for="[v, n] of categories" :key="v" :value="v">{{ n }}</option>
      </select>
      <select :aria-label="tr('过线方向和区域')" v-model="label">
        <option value="">{{ tr('方向和区域') }}</option>
        <option v-for="[key, n] in labels" :key="key" :value="key">{{ n }}</option>
      </select>
      <select :aria-label="tr('事件来源')" v-model="file">
        <option value="">{{ tr('全部视频') }}</option>
        <option v-for="(r, i) in rows" :key="r.id" :value="r.id">
          V{{ String(i + 1).padStart(2, '0') }} · {{ r.name }}
        </option>
      </select>
      <select :aria-label="tr('事件小时')" v-model="hour">
        <option :value="-1">{{ tr('全部时段') }}</option>
        <option v-if="totals.missing" :value="-2">{{ tr('缺拍摄时间') }}</option>
        <option v-for="(_, i) of chart" :key="i" :value="i" :disabled="!(_.line + _.zone)">
          {{ hourLabel(i) }} – {{ String(i).padStart(2, '0') }}:59
        </option>
      </select>
      <select :aria-label="tr('事件复核状态')" v-model="status">
        <option value="">{{ tr('复核状态') }}</option>
        <option value="pending">{{ tr('待复核') }}</option>
        <option value="confirmed">{{ tr('已确认') }}</option>
        <option value="corrected">{{ tr('已修正') }}</option>
      </select>
    </div>
    <div v-if="focusGroup" class="flow-drill row">
      <span>{{ focusGroup.title }}</span><button class="link" @click="focusGroup = undefined">
        {{ tr('取消限定') }}
      </button>
    </div>
    <div v-if="!filtered.length" class="empty">
      <Film /><strong>{{
        events.length ? tr('没有匹配的事件') : tr('没有检测到过线或区域停留')
      }}</strong>
      <button v-if="limited" class="link" @click="resetFilters">{{ tr('查看所有事件') }}</button>
      <span v-else>{{ tr('可调整计数线或在工作台设置区域后重新分析。') }}</span>
    </div>
    <FlowGroups
      v-else-if="summary"
      v-model="grouping"
      :sources="rows"
      :events="matched"
      @choose="drill"
    />
    <template v-else>
      <div class="flow-select row">
        <label class="row"
          ><input
            type="checkbox"
            :checked="selected.size === filtered.length"
            :indeterminate="selected.size > 0 && selected.size < filtered.length"
            @change="selectAll"
            :aria-label="tr('全选筛选事件')"
          />{{ tr('全选 {0} 条', filtered.length) }}</label
        >
        <span class="grow"></span>
        <label class="row"
          >{{ tr('前后各留')
          }}<select :aria-label="tr('片段前后秒数')" v-model.number="padding">
            <option v-for="s in [0, 0.5, 1, 2, 3, 5, 10]" :key="s" :value="s">
              {{ tr('{0} 秒', s) }}
            </option>
          </select></label
        >
      </div>
      <div v-if="selected.size" class="flow-batch">
        <div class="row">
          <strong class="row"
            ><CheckCheck />{{ tr('{0} 条 · {1} 段', picked.length, clips.length) }}</strong
          >
          <label class="row"><input type="checkbox" v-model="merge" />{{ tr('合并重叠片段') }}</label>
          <span class="grow"></span>
          <select :aria-label="tr('批量片段类型')" v-model="mode">
            <option value="redacted">{{ tr('遮挡片段') }}</option>
            <option value="annotated">{{ tr('标注片段') }}</option>
          </select>
          <button
            class="button button--outline"
            @click="downloadCsv(tr('片段对照'), flowCsv(picked, rows, clips))"
            :title="tr('包含车牌、文件名和时间')"
          >
            <FileDown />{{ tr('对照 CSV') }}
          </button>
          <button
            class="button button--primary"
            @click="bundle"
            :disabled="sending || !!ui.bundle || demo || tooMany"
          >
            <Archive />{{ tr('打包片段') }}
          </button>
        </div>
        <small v-if="demo || tooMany || ui.bundle" class="flow-warn">{{
          demo
            ? tr('保存示例后可批量打包。')
            : tooMany
              ? tr('每次最多 100 个片段，每段最多 100 条所选轨迹。请减少选择或关闭合并。')
              : tr('请先下载或关闭当前导出。')
        }}</small>
        <small v-else
          ><Shield />{{
            tr(
              '{0}ZIP 只含编号视频，CSV 另含车牌和文件名。',
              mode === 'redacted'
                ? tr('按检测框自动遮挡，分享前请检查漏检。')
                : tr('保留原始画面和车牌。'),
            )
          }}</small
        >
      </div>
      <div v-for="e of visible" class="flow-item" :key="e.key">
        <label
          ><input
            type="checkbox"
            v-model="selected"
            :value="e.key"
            :aria-label="tr('选择事件 {0}', e.kind === 'line' ? tr(e.label) : e.label) + ' ' + e.number"
        /></label>
        <button class="flow-origin" @click="view(e)" :title="source(e).name">
          <img :src="asset(e.id, 'thumb.jpg')" alt="" />
          <span
            ><strong class="ellipsis">{{ source(e).name }}</strong
            ><small class="ellipsis"
              >{{ source(e).station || tr('未填点位') }} · #{{ e.idx + 1 }}</small
            ></span
          >
        </button>
        <span class="flow-number"
          ><strong class="ellipsis">{{ displayNumber(e.number) }}</strong
          ><small>{{ decision[e.decision] }}</small></span
        >
        <span class="flow-kind">
          <strong class="ellipsis" :class="e.kind">{{ labelOf(e) }}</strong>
          <small :class="{ 'flow-warn': e.late }">{{
            e.kind === 'zone'
              ? e.duration.toFixed(2) + ' s' + (e.late ? tr(' · 达阈值') : '')
              : lineText(source(e).line)
          }}</small>
        </span>
        <span class="flow-moment"
          ><strong class="mono" :title="localInstant(e.when)">{{
            e.when == null ? tr('无拍摄时间') : localInstant(e.when).slice(5, -4)
          }}</strong>
          <small class="mono">{{
            tr('{0} · 第 {1} 帧', stamp(e.first / source(e).fps, true), e.first + 1)
          }}</small></span
        >
        <div class="flow-actions row">
          <button class="link" @click="view(e)"><ArrowUpRight />{{ tr('原帧') }}</button>
          <button @click="clip(e)" class="button button--outline"><Scissors />{{ tr('剪辑') }}</button>
        </div>
      </div>
      <Pager v-if="filtered.length > size" v-model="page" :total="filtered.length" :size="size" />
    </template>
  </section>
  <small class="flow-foot">{{
    tr(
      '统计基于车牌中心轨迹，已忽略项不计。过线与停留可能来自同一辆车，重叠区域分别计数。CSV 包含车牌、时间和源文件名。',
    )
  }}</small>
</template>
