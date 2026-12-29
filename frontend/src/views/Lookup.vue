<script setup lang="ts">
import { tr } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import FirstTask from '../ui/FirstTask.vue';
import EmptyArt from '../ui/EmptyArt.vue';
import { computed, nextTick, ref, watch } from 'vue';
import {
  CarFront,
  ArrowUpRight,
  CalendarDays,
  Copy,
  ChevronRight,
  Download,
  BookPlus,
  ArrowDownLeft,
  Clock3,
  MapPin,
  SlidersHorizontal,
} from '@lucide/vue';
import {
  archive,
  ui,
  memberIndex,
  stations,
  batchDialog,
  copy,
  editMember,
  openJob,
  navigate,
} from '../lib/workspace';
import {
  asset,
  captureBasis,
  crop,
  date,
  decision,
  displayNumber,
  downloadCsv,
  plateColors,
  positionSource,
  types,
} from '../lib/api';
import { gates, localDay, passages, expired, type Passage } from '../lib/traffic';
import { byNumber, validation, type SearchMode } from '../lib/lookup';
import Pager from '../ui/Pager.vue';

const q = ref(ui.lookup.query),
  mode = ref<SearchMode>(ui.lookup.exact ? 'exact' : 'part');
const frequency = ref(false),
  verified = ref(false),
  captured = ref(false);
const station = ref(''),
  since = ref(''),
  until = ref(''),
  color = ref('');
const listPage = ref(1),
  eventPage = ref(1),
  selection = ref(''),
  panel = ref<HTMLElement>();
const optionsOpen = ref(false);
const listSize = 7,
  eventSize = 6;
const events = computed(() =>
  passages(archive.value, memberIndex.value, true).filter((e) => !!e.plate.number),
);
const colors = computed(() => Array.from(new Set(events.value.map((e) => e.plate.color))));
const problem = computed(() => validation(q.value, mode.value));
const filters = computed(
  () =>
    [since.value, until.value, station.value, color.value, verified.value, captured.value].filter(
      Boolean,
    ).length,
);
const groups = computed(() =>
  byNumber(
    events.value.filter(
      (e) =>
        (!station.value || e.station === station.value) &&
        (!color.value || e.plate.color === color.value) &&
        (!since.value || localDay(e.at) >= since.value) &&
        (!until.value || localDay(e.at) <= until.value) &&
        (!captured.value || e.captured) &&
        (!verified.value || e.plate.decision !== 'pending'),
    ),
    q.value,
    mode.value,
    frequency.value,
  ),
);
const list = computed(() =>
  groups.value.slice((listPage.value - 1) * listSize, listPage.value * listSize),
);
const selected = computed(() => list.value.find((g) => g.number === selection.value) || list.value[0]);
const member = computed(() => selected.value && memberIndex.value.get(selected.value.number));
const items = computed(() => selected.value?.events || []);
const details = computed(() =>
  items.value.slice((eventPage.value - 1) * eventSize, eventPage.value * eventSize),
);
const sites = computed(() => new Set(items.value.map((e) => e.station).filter(Boolean)).size);
const days = computed(() => new Set(items.value.map((e) => localDay(e.at))).size);
const confirmed = computed(() => items.value.filter((e) => e.plate.decision !== 'pending').length);
const first = computed(() => items.value.at(-1));
const latest = computed(() => items.value[0]);
const warning = computed(() => items.value.some((e) => !e.captured));
function clear() {
  color.value = station.value = since.value = until.value = '';
  captured.value = verified.value = false;
}
function reset() {
  clear();
  mode.value = 'part';
  q.value = '';
}
watch(
  () => ui.lookup,
  (request) => {
    reset();
    q.value = request.query;
    mode.value = request.exact ? 'exact' : 'part';
  },
);
watch([q, mode, frequency, verified, captured, station, since, until, color], () => {
  listPage.value = 1;
  selection.value = '';
  eventPage.value = 1;
});
watch(listPage, () => {
  selection.value = '';
});
watch(
  () => selected.value?.number,
  () => {
    eventPage.value = 1;
  },
);
function choose(number: string) {
  selection.value = number;
  if (window.matchMedia('(max-width:850px)').matches)
    nextTick(() => panel.value?.scrollIntoView({ block: 'start' }));
}
function toDate(e: Passage) {
  return date(e.at, true);
}
function download() {
  downloadCsv(tr('同号档案-{0}', Date.now()), [
    [
      tr('车牌号'),
      tr('记录时间'),
      tr('时间依据'),
      tr('点位'),
      tr('方向'),
      tr('来源'),
      tr('文件名'),
      tr('颜色'),
      tr('版式'),
      tr('定位来源'),
      tr('状态'),
      tr('复核备注'),
      tr('任务 ID'),
      tr('车牌序号'),
    ],
    ...items.value.map((e) => [
      e.plate.number,
      toDate(e),
      captureBasis(e.job),
      e.station,
      gates[e.direction],
      types[e.job.kind],
      e.job.name,
      tr(e.plate.color),
      tr(e.plate.layout),
      positionSource(e.plate),
      decision[e.plate.decision],
      e.plate.note,
      e.job.id,
      e.plate.idx + 1,
    ]),
  ]);
}
</script>
<template>
  <section class="lookup">
    <div class="card lookup-form">
      <div class="row search-main">
        <SearchField
          :aria-label="tr('查找车牌')"
          v-model="q"
          :placeholder="tr('输入号码或片段，例如 沪A?K219')"
          maxlength="32"
        />
        <select :aria-label="tr('匹配方式')" v-model="mode">
          <option value="part">{{ tr('片段匹配') }}</option>
          <option value="exact">{{ tr('完整号码') }}</option>
          <option value="near">{{ tr('相差一位以内') }}</option>
        </select>
        <button
          class="button button--outline"
          @click="optionsOpen = !optionsOpen"
          :aria-expanded="optionsOpen"
        >
          <SlidersHorizontal />{{ tr('筛选') }} <b class="counter" v-if="filters">{{ filters }}</b>
        </button>
        <span class="grow"></span>
        <button class="link" v-if="filters || q || mode !== 'part'" @click="reset">
          {{ tr('重置') }}
        </button>
      </div>
      <div class="lookup-tip">
        <small v-if="problem" class="caution">{{ problem }}</small>
        <small v-else-if="mode === 'part'"
          >{{ tr('可直接输入尾号。含通配符时按完整号码匹配，') }}<kbd class="kbd">?</kbd>
          {{ tr('表示一位，') }}<kbd class="kbd">*</kbd> {{ tr('表示任意长度。') }}</small
        >
        <small v-else-if="mode === 'near'">{{
          tr('每个候选允许增、删或替换一个字符。完全相同的号码优先显示，候选之间分开统计。')
        }}</small>
        <small v-else>{{ tr('按完整号码匹配，自动忽略大小写、空格和分隔点。') }}</small>
      </div>
      <div class="row lookup-filters" v-show="optionsOpen">
        <select :aria-label="tr('查车点位')" v-model="station">
          <option value="">{{ tr('全部点位') }}</option>
          <option v-for="s in stations" :key="s">{{ s }}</option>
        </select>
        <select :aria-label="tr('车牌颜色')" v-model="color">
          <option value="">{{ tr('全部颜色') }}</option>
          <option v-for="c in colors" :key="c" :value="c">{{ tr(c) }}</option>
        </select>
        <div class="time-picker row">
          <CalendarDays /><input
            class="input"
            type="date"
            v-model="since"
            :max="until"
            :aria-label="tr('查车起始日期')"
          /><small>{{ tr('至') }}</small
          ><input
            class="input"
            type="date"
            v-model="until"
            :min="since"
            :aria-label="tr('查车结束日期')"
          />
        </div>
        <label class="row"><input type="checkbox" v-model="captured" />{{ tr('仅有拍摄时间') }}</label>
        <label class="row"><input type="checkbox" v-model="verified" />{{ tr('仅已复核') }}</label>
        <button class="link" v-if="filters" @click="clear">{{ tr('清除筛选') }}</button>
      </div>
    </div>
    <FirstTask v-if="!ui.jobs.length && !q && !filters" class="card" page="lookup" />
    <div v-else-if="!groups.length" class="card empty page-empty">
      <EmptyArt kind="search" /><strong>{{
        events.length ? tr('没有匹配的号码') : tr('还没有可查询的车牌')
      }}</strong>
      <span>{{
        events.length
          ? tr('试试片段匹配，或扩大日期和点位范围。')
          : tr('保存识别结果后，可按同一个号码查看所有记录。未保存的示例和忽略项不会出现。')
      }}</span>
      <button v-if="events.length" class="button button--outline" @click="reset">
        {{ tr('查看全部号码') }}
      </button>
      <button v-else class="button button--outline" @click="navigate('desk')">
        {{ tr('前往识别工作台') }}
      </button>
    </div>
    <div v-else-if="selected && latest && first" class="lookup-grid">
      <section class="card lookup-list">
        <div class="row bar">
          <h2>{{ tr('候选号码') }}</h2>
          <b class="counter">{{ groups.length }}</b>
          <span class="grow"></span>
          <select :aria-label="tr('号码排序')" v-model="frequency">
            <option :value="false">{{ tr('最近出现') }}</option>
            <option :value="true">{{ tr('记录最多') }}</option>
          </select>
        </div>
        <div class="lookup-numbers">
          <button
            v-for="g in list"
            :key="g.number"
            :class="{ on: g.number === selected.number }"
            :aria-pressed="g.number === selected.number"
            @click="choose(g.number)"
          >
            <img class="crop" loading="lazy" :src="crop(g.events[0].plate)" alt="" />
            <span
              ><strong>{{ displayNumber(g.number) }}</strong
              ><small>{{ tr('{0} 条 · {1}', g.events.length, date(g.events[0].at)) }}</small></span
            >
            <ChevronRight />
          </button>
        </div>
        <Pager
          v-if="groups.length > listSize"
          v-model="listPage"
          :size="listSize"
          :total="groups.length"
        />
      </section>
      <div class="plate-profile" ref="panel">
        <section class="card lookup-hero">
          <div class="row">
            <div class="identity-icon" :style="{ color: plateColors[latest.plate.color] }">
              <CarFront /><img :src="crop(latest.plate)" :alt="tr('最近一次车牌裁图')" />
            </div>
            <div class="identity">
              <div class="row">
                <h2>{{ displayNumber(selected.number) }}</h2>
                <button :title="tr('复制车牌号')" class="icon" @click="copy(selected.number)">
                  <Copy />
                </button>
                <span v-if="mode === 'near' && !selected.exact" class="tag pending">{{
                  tr('近似号码')
                }}</span>
              </div>
              <div class="row">
                <span class="tag" :data-kind="member?.group">{{
                  member ? (expired(member) ? tr('已过期') : tr(member.group)) : tr('未登记')
                }}</span>
                <small class="ellipsis" :title="member?.note">{{
                  member?.note || tr(latest.plate.color) + ' · ' + tr(latest.plate.layout)
                }}</small>
              </div>
            </div>
            <span class="grow"></span>
            <div class="row lookup-actions">
              <button class="button button--outline" @click="editMember(selected.number)">
                <BookPlus />{{ member ? tr('编辑登记') : tr('加入名单') }}
              </button>
              <button class="button button--primary" :title="tr('导出同号记录 CSV')" @click="download">
                <Download />{{ tr('导出 CSV') }}
              </button>
            </div>
          </div>
          <div class="profile-facts">
            <div>
              <small>{{ tr('当前记录') }}</small><strong>{{ items.length }}</strong
              ><small>{{ tr('{0} 条已复核', confirmed) }}</small>
            </div>
            <div>
              <small>{{ tr('涉及点位') }}</small><strong>{{ sites }}</strong
              ><small>{{ tr('{0} 天有记录', days) }}</small>
            </div>
            <div>
              <small>{{
                tr('最早记录 · {0}', first.captured ? tr('拍摄') : tr('导入'))
              }}</small><strong>{{ toDate(first).slice(0, 10) }}</strong
              ><small>{{ toDate(first).slice(11) }}</small>
            </div>
            <div>
              <small>{{
                tr('最近记录 · {0}', latest.captured ? tr('拍摄') : tr('导入'))
              }}</small><strong>{{ toDate(latest).slice(0, 10) }}</strong
              ><small>{{ toDate(latest).slice(11) }}</small>
            </div>
          </div>
        </section>
        <section class="card vehicle-history">
          <div class="row bar">
            <Clock3 />
            <h2>{{ tr('同号时间线') }}</h2>
            <span class="grow"></span
            ><small>{{ warning ? tr('缺少拍摄时间的记录按导入时间排列') : tr('按拍摄时间倒序') }}</small>
          </div>
          <article v-for="e in details" :key="e.key" class="lookup-event">
            <div class="history-time">
              <strong>{{ toDate(e).slice(0, 10) }}</strong><small
                >{{ toDate(e).slice(11) }} · {{ captureBasis(e.job) }}</small
              >
            </div>
            <div class="history-pin" :class="e.direction">
              <ArrowDownLeft v-if="e.direction === 'in'" /><ArrowUpRight
                v-else-if="e.direction === 'out'"
              /><MapPin v-else />
            </div>
            <button class="history-thumb" :title="tr('查看原画面')" @click="openJob(e.job, e.plate.idx)">
              <img :src="asset(e.job, 'thumb.jpg')" loading="lazy" :alt="tr('原画面缩略图')" />
              <img :src="crop(e.plate)" loading="lazy" :alt="tr('车牌裁图')" />
            </button>
            <div class="history-info">
              <div class="row">
                <strong class="ellipsis" :title="e.station">{{
                  e.station || tr('未设置点位')
                }}</strong><span v-if="e.direction !== 'unknown'" class="tag">{{
                  gates[e.direction]
                }}</span
                ><span class="tag" :class="e.plate.decision">{{ decision[e.plate.decision] }}</span>
              </div>
              <button class="ellipsis" @click="openJob(e.job, e.plate.idx)" :title="e.job.name">
                {{ types[e.job.kind] }} · {{ e.job.name }}
              </button>
              <small v-if="e.plate.note" class="ellipsis" :title="e.plate.note">{{
                e.plate.note
              }}</small>
            </div>
            <div class="row">
              <button class="icon" :title="tr('修改通行信息')" @click="batchDialog('capture', [e.job])">
                <MapPin />
              </button>
              <button class="icon" :title="tr('定位这条记录')" @click="openJob(e.job, e.plate.idx)">
                <ArrowUpRight />
              </button>
            </div>
          </article>
          <Pager
            v-if="items.length > eventSize"
            v-model="eventPage"
            :size="eventSize"
            :total="items.length"
          />
        </section>
        <small class="foot-hint">{{
          tr(
            '同号记录按当前复核号码归组，仅包含上方筛选范围内的有效记录。相同号码可能来自不同车辆，请结合原图核实。',
          )
        }}</small>
      </div>
    </div>
  </section>
</template>
