<script setup lang="ts">
import { readPreference, savePreference } from '../lib/preferences';
import { tr } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import EmptyArt from '../ui/EmptyArt.vue';
import { computed, ref, watch, onMounted, onUnmounted } from 'vue';
import {
  CalendarClock,
  Clock3,
  CircleParking,
  TriangleAlert,
  Download,
  ArrowUpRight,
  MapPin,
  RotateCcw,
  CarFront,
} from '@lucide/vue';
import { ui, stations, openJob, showVehicle, batchDialog } from '../lib/workspace';
import { date, displayNumber, downloadCsv, crop, decision } from '../lib/api';
import { elapsed, inputTime, type Passage } from '../lib/traffic';
import { parking, parkingNotes, checkParking, type Parked } from '../lib/parking';
import { matcher } from '../lib/lookup';
import Pager from '../ui/Pager.vue';
const props = defineProps<{ events: Passage[]; initial: string }>();
const emit = defineEmits<{ events: [] }>();
const now = ref(Date.now()),
  time = ref(''),
  station = ref(''),
  q = ref(props.initial);
const tab = ref<'all' | 'late' | 'review'>('all');
const page = ref(1),
  size = 10,
  selected = ref<number | null>(null);
const cached = Number(readPreference('lens.duration'));
const limit = ref<number | ''>(Number.isInteger(cached) && cached > 0 && cached <= 10080 ? cached : 120);
const invalidLimit = computed(
  () => !Number.isInteger(limit.value) || Number(limit.value) < 1 || Number(limit.value) > 10080,
);
const cutoff = computed(() => (time.value ? new Date(time.value).getTime() : now.value));
const future = computed(() => !Number.isFinite(cutoff.value) || cutoff.value > now.value);
const snapshot = computed(() => parking(props.events, cutoff.value, station.value));
const series = computed(() => snapshot.value.series);
const high = computed(() => Math.max(1, ...series.value.map((s) => s.count)));
const visiblePoint = computed(() => series.value[selected.value ?? 24]);
const omitted = computed(
  () =>
    props.events.filter((e) => !e.pairable && (!station.value || e.station === station.value)).length,
);
const late = (row: Parked) =>
  !row.conflict && !invalidLimit.value && row.duration >= Number(limit.value) * 60000;
const list = computed(() => snapshot.value.rows);
const delayed = computed(() => list.value.filter(late));
const review = computed(() => [...list.value.filter(checkParking), ...snapshot.value.uncertain]);
const rows = computed(() => {
  const match = matcher(q.value, 'part');
  const source =
    tab.value === 'review' ? review.value : tab.value === 'late' ? delayed.value : list.value;
  return source.filter((r) => match(r.entry.plate.number)).sort((a, b) => b.duration - a.duration);
});
const table = computed(() => rows.value.slice((page.value - 1) * size, page.value * size));
const cards = computed(
  () =>
    [
      {
        name: tr('估计在场'),
        value: list.value.length,
        icon: CircleParking,
        tab: 'all',
        tiny: tr('按最新入口去重'),
      },
      {
        name: tr('已达时限'),
        value: invalidLimit.value ? '—' : delayed.value.length,
        icon: Clock3,
        tab: 'late',
        tiny: invalidLimit.value ? tr('请检查时限') : tr('至少 {0} 分钟', limit.value),
      },
      {
        name: tr('待核对'),
        value: review.value.length,
        icon: TriangleAlert,
        tab: 'review',
        tiny: tr('方向、号码和连续入口'),
      },
    ] as const,
);
const label = computed(() => cards.value.find((c) => c.tab === tab.value)!.name);
watch([station, q, time, tab, limit], () => {
  page.value = 1;
  selected.value = null;
});
watch(limit, () => {
  if (!invalidLimit.value) savePreference('lens.duration', String(limit.value));
});
let clock: number;
const tick = () => (now.value = Date.now());
onMounted(() => {
  clock = window.setInterval(tick, 15000);
  document.addEventListener('visibilitychange', tick);
});
onUnmounted(() => {
  clearInterval(clock);
  document.removeEventListener('visibilitychange', tick);
});
function download() {
  downloadCsv(tr('在场看板-{0}', label.value) + '-' + Date.now(), [
    [
      tr('快照时间'),
      tr('车牌号'),
      tr('点位'),
      tr('最近事件时间'),
      tr('状态'),
      tr('停留秒数'),
      tr('时限分钟'),
      tr('已达时限'),
      tr('复核状态'),
      tr('核对提示'),
      tr('入场时分组'),
      tr('任务 ID'),
    ],
    ...rows.value.map((r) => [
      date(cutoff.value, true),
      r.entry.plate.number,
      r.entry.station,
      date(r.entry.at, true),
      r.conflict ? tr('同时进出，已排除') : tr('估计在场'),
      r.conflict ? '' : Math.floor(r.duration / 1000),
      invalidLimit.value ? '' : limit.value,
      r.conflict || invalidLimit.value ? '' : late(r) ? tr('是') : tr('否'),
      decision[r.entry.plate.decision],
      parkingNotes(r).join(tr('、')),
      tr(r.entry.group),
      r.entry.job.id,
    ]),
  ]);
}
function pick(at: number) {
  time.value = inputTime(at);
}
function reset() {
  tick();
  time.value = '';
}
</script>
<template>
  <div class="parking">
    <div class="card parking-controls row">
      <select v-model="station" :aria-label="tr('看板点位')">
        <option value="">{{ tr('全部点位') }}</option>
        <option v-for="s in stations" :key="s">{{ s }}</option>
      </select>
      <label class="row snap-time"
        ><CalendarClock />{{ tr('截至') }}
        <input
          class="input"
          v-model="time"
          :aria-label="tr('查看历史时刻')"
          type="datetime-local"
          step="1"
          :max="inputTime(now)"
          @focus="tick"
        />
      </label>
      <button v-if="time" class="link" @click="reset"><RotateCcw />{{ tr('回到当前') }}</button>
      <small v-else class="park-live"
        ><i class="led ok"></i>{{ tr('当前 · {0}', date(now, true).slice(11)) }}</small
      >
      <span class="grow"></span>
      <label class="row"
        ><Clock3 />{{ tr('停留时限')
        }}<input
          class="input"
          type="number"
          :aria-label="tr('停留时限（分钟）')"
          v-model.number="limit"
          min="1"
          max="10080"
          step="1"
        />{{ tr('分钟') }}</label
      >
    </div>
    <small v-if="invalidLimit" class="caution">{{
      tr('时限请填写 1 到 10080 之间的整数，单位为分钟。')
    }}</small>
    <div class="card page-empty empty" v-if="future">
      <EmptyArt kind="time" /><strong>{{ tr('请选择当前或过去的时间') }}</strong
      ><button class="button button--outline" @click="reset">{{ tr('回到当前') }}</button>
    </div>
    <template v-else>
      <div class="parking-overview">
        <button
          class="card park-fact"
          v-for="c in cards"
          :key="c.tab"
          :data-tab="c.tab"
          :aria-pressed="tab === c.tab"
          @click="tab = c.tab"
        >
          <span><component :is="c.icon" />{{ c.name }}</span>
          <strong>{{ c.value }}</strong><small>{{ c.tiny }}</small>
        </button>
        <div class="card park-chart">
          <div class="row">
            <strong>{{ tr('近 24 小时') }}</strong><span class="grow"></span>
            <small>{{ tr('{0} · {1} 条', date(visiblePoint.at), visiblePoint.count) }}</small>
          </div>
          <div class="park-series" @mouseleave="selected = null">
            <button
              v-for="(s, i) in series"
              :key="i"
              :class="{ hot: selected === i || (selected == null && i === 24) }"
              :aria-label="tr('查看 {0} 的 {1} 条记录', date(s.at, true), s.count)"
              :title="date(s.at, true) + ' · ' + s.count + tr(' 条，点击查看该时间')"
              @focus="selected = i"
              @blur="selected = null"
              @mouseenter="selected = i"
              @click="pick(s.at)"
            >
              <i :style="{ height: (s.count / high) * 100 + '%' }" :class="{ zero: !s.count }"></i>
            </button>
          </div>
          <div class="row park-ticks">
            <small>{{ tr('24 小时前') }}</small><small>{{ tr('12 小时前') }}</small
            ><small>{{ tr('截至时刻') }}</small>
          </div>
        </div>
      </div>
      <div class="card parking-list">
        <div class="row bar">
          <h2>{{ label }}</h2>
          <b class="counter">{{ rows.length }}</b>
          <SearchField
            v-model="q"
            :aria-label="tr('看板搜索车牌')"
            :placeholder="tr('搜索车牌，支持 ? 或 *')"
          />
          <span class="grow"></span>
          <button class="button button--outline" :disabled="!rows.length" @click="download">
            <Download />{{ tr('导出 CSV') }}
          </button>
        </div>
        <div class="empty page-empty" v-if="!rows.length">
          <EmptyArt :kind="q ? 'search' : 'time'" /><strong>{{
            q
              ? tr('没有匹配的号码')
              : tab === 'review'
                ? tr('暂无需要核对的记录')
                : tab === 'late'
                  ? tr('暂无达到时限的记录')
                  : tr('暂无未出场记录')
          }}</strong>
          <span v-if="!q && tab === 'all'">{{
            tr('需要点位、方向、拍摄时间和完整号码才能推算。对应出口到达后，该入口会从列表移除。')
          }}</span>
          <button v-if="q" class="button button--outline" @click="q = ''">{{ tr('清除搜索') }}</button>
          <button v-else-if="tab !== 'all'" class="button button--outline" @click="tab = 'all'">
            {{ tr('查看估计在场') }}
          </button>
          <button v-else-if="ui.jobs.length" class="button button--outline" @click="emit('events')">
            {{ tr('查看通行明细') }}
          </button>
        </div>
        <template v-else>
          <div class="park-grid park-head">
            <span>{{ tr('车牌号 / 分组') }}</span><span>{{ tr('点位 / 最近事件') }}</span
            ><span>{{ tr('已停留') }}</span
            ><span>{{ tr('核对提示') }}</span
            ><span>{{ tr('操作') }}</span>
          </div>
          <div v-for="row in table" :key="row.entry.key" class="park-grid park-row">
            <button
              class="park-id"
              @click="showVehicle(row.entry.plate.number)"
              :title="tr('查看同号档案')"
            >
              <img class="visit-crop" loading="lazy" :src="crop(row.entry.plate)" alt="" />
              <span
                ><strong>{{ displayNumber(row.entry.plate.number) }}</strong
                ><small>{{ tr(row.entry.group) }}</small></span
              >
            </button>
            <div class="park-station">
              <strong class="ellipsis" :title="row.entry.station">{{
                row.entry.station
              }}</strong><small>{{ date(row.entry.at, true) }}</small>
            </div>
            <div class="park-duration" :class="{ late: late(row) }">
              <strong>{{ row.conflict ? tr('无法确定') : elapsed(row.duration) }}</strong>
              <small v-if="late(row)">{{ tr('已达时限') }}</small>
            </div>
            <div class="park-flags">
              <span v-for="msg in parkingNotes(row)" :key="msg" class="tag pending">{{
                msg
              }}</span><small v-if="!checkParking(row)">—</small>
            </div>
            <div class="row park-actions">
              <button
                class="icon"
                :title="tr('定位原画面')"
                @click="openJob(row.entry.job, row.entry.plate.idx)"
              >
                <ArrowUpRight />
              </button>
              <button
                class="icon"
                :title="tr('补录或调整通行信息')"
                @click="batchDialog('capture', [row.entry.job])"
              >
                <MapPin />
              </button>
              <button class="icon" :title="tr('以牌查车')" @click="showVehicle(row.entry.plate.number)">
                <CarFront />
              </button>
            </div>
          </div>
          <Pager v-model="page" :size="size" :total="rows.length" />
        </template>
      </div>
      <small class="foot-hint">{{
        tr(
          '仅依据已保存的通行记录估算。同号同点位连续入场按最近一次计时，同一时刻进出冲突的 {0} 条仅列入待核对。缺少点位、方向、拍摄时间或号码的 {1} 条不参与。点击趋势柱可回看历史，现场情况请以实际核对为准。',
          snapshot.uncertain.length,
          omitted,
        )
      }}</small>
    </template>
  </div>
</template>
