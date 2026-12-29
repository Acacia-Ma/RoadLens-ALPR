<script setup lang="ts">
import { tr } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import FirstTask from '../ui/FirstTask.vue';
import EmptyArt from '../ui/EmptyArt.vue';
import { computed, ref, watch } from 'vue';
import {
  ArrowUpRight,
  Download,
  MapPin,
  BookPlus,
  Clock3,
  Bell,
  CheckCheck,
  Undo2,
  CalendarDays,
  ArrowRightLeft,
  Check,
  Route,
  CircleParking,
} from '@lucide/vue';
import {
  ui,
  memberIndex,
  archive,
  openJob,
  batchDialog,
  editMember,
  stations,
  refresh,
  warn,
  notify,
  navigate,
} from '../lib/workspace';
import {
  api,
  captureBasis,
  displayNumber,
  crop,
  date,
  downloadCsv,
  includesText,
  types,
  decision,
} from '../lib/api';
import {
  passages,
  elapsed,
  stays,
  groups,
  gates,
  localDay,
  type Passage,
  type Stay,
} from '../lib/traffic';
import Pager from '../ui/Pager.vue';
import Parking from './Parking.vue';

const page = ref(1),
  size = 12;
const q = ref(ui.visitNumber);
ui.visitNumber = '';
const tabs = computed(
  () =>
    [
      ['events', tr('通行明细'), Route],
      ['pairs', tr('进出配对'), ArrowRightLeft],
      ['parking', tr('在场看板'), CircleParking],
      ['alerts', tr('关注提醒'), Bell],
    ] as const,
);
const tab = ref<'events' | 'pairs' | 'alerts' | 'parking'>('events');
const site = ref(''),
  kind = ref(''),
  since = ref(''),
  until = ref(''),
  group = ref(''),
  state = ref(''),
  verified = ref(false);
const working = ref(false);
const events = computed(() => passages(archive.value, memberIndex.value));
const paired = computed(() => stays(events.value));
const missing = computed(() => events.value.filter((e) => !e.pairable).length);
const attention = computed(
  () => events.value.filter((e) => e.group === '关注' && !e.plate.handled).length,
);
const inDates = (t: number) =>
  (!since.value || localDay(t) >= since.value) && (!until.value || localDay(t) <= until.value);
function matches(e: Passage) {
  return (
    (!q.value ||
      includesText(
        [e.plate.number, e.job.name, e.plate.note, e.member?.note || '', e.station].join(' '),
        q.value,
      )) &&
    (!site.value || site.value === e.station) &&
    (!kind.value || e.job.kind === kind.value) &&
    (!group.value || e.group === group.value) &&
    inDates(e.at)
  );
}
const filtered = computed(() =>
  events.value.filter(
    (e) =>
      matches(e) &&
      (!verified.value || e.plate.decision !== 'pending') &&
      (tab.value === 'alerts'
        ? e.group === '关注' && (!state.value || (state.value === 'handled') === !!e.plate.handled)
        : !state.value || state.value === e.direction),
  ),
);
const trips = computed(() =>
  paired.value.filter(
    (t) =>
      ((!!t.start && matches(t.start)) || (!!t.end && matches(t.end))) &&
      (!verified.value || ![t.start, t.end].some((e) => e?.plate.decision === 'pending')) &&
      (!state.value ||
        (state.value === 'conflict' ? t.conflict : (state.value === 'paired') === (t.elapsed != null))),
  ),
);
const total = computed(() => (tab.value === 'pairs' ? trips.value.length : filtered.value.length));
const rows = computed(() => filtered.value.slice((page.value - 1) * size, page.value * size));
const pairs = computed(() => trips.value.slice((page.value - 1) * size, page.value * size));
const unhandled = computed(() => rows.value.filter((e) => !e.plate.handled));
const summary = computed(() => {
  if (tab.value === 'pairs') {
    const complete = trips.value.filter((t) => t.elapsed != null);
    return tr(
      '已配对 {0} 次 · 未配对 {1} 条{2}',
      complete.length,
      trips.value.length - complete.length,
      complete.length
        ? tr(
            ' · 平均停留 {0}',
            elapsed(complete.reduce((n, t) => n + (t.elapsed || 0), 0) / complete.length),
          )
        : '',
    );
  }
  const distinct = new Set(filtered.value.map((e) => e.plate.number).filter(Boolean));
  const details =
    tab.value === 'alerts'
      ? tr(' · 未处理 {0} 条', filtered.value.filter((e) => !e.plate.handled).length)
      : '';
  return tr('{0} 条记录 · {1} 个不同号码{2}', filtered.value.length, distinct.size, details);
});
const hasFilters = computed(
  () =>
    q.value ||
    site.value ||
    kind.value ||
    since.value ||
    until.value ||
    group.value ||
    state.value ||
    verified.value,
);
function clear() {
  q.value = site.value = kind.value = since.value = until.value = group.value = state.value = '';
  verified.value = false;
}
watch([q, site, kind, since, until, group, state, verified, tab], () => (page.value = 1));
watch(tab, () => {
  state.value = '';
  group.value = '';
});
const when = (e?: Passage) => (e ? date(e.at, true) : '');
function length(t: Stay) {
  if (t.conflict) return tr('同时进出');
  return t.elapsed == null ? (t.start ? tr('缺少出口') : tr('缺少入口')) : elapsed(t.elapsed);
}
function download() {
  if (tab.value === 'pairs')
    downloadCsv(tr('进出配对-{0}', Date.now()), [
      [
        tr('车牌号'),
        tr('点位'),
        tr('入口时间'),
        tr('出口时间'),
        tr('停留秒数'),
        tr('状态'),
        tr('入口文件'),
        tr('出口文件'),
      ],
      ...trips.value.map((t) => [
        t.entry.plate.number,
        t.entry.station,
        when(t.start),
        when(t.end),
        t.elapsed == null ? '' : Math.floor(t.elapsed / 1000),
        t.elapsed == null ? length(t) : tr('已配对'),
        t.start?.job.name,
        t.end?.job.name,
      ]),
    ]);
  else
    downloadCsv((tab.value === 'alerts' ? tr('关注提醒') : tr('通行明细')) + '-' + Date.now(), [
      [
        tr('车牌号'),
        tr('记录时间'),
        tr('时间依据'),
        tr('点位'),
        tr('方向'),
        tr('来源'),
        tr('文件名'),
        tr('名单分组'),
        tr('登记备注'),
        tr('复核状态'),
        tr('提醒处理时间'),
        tr('任务 ID'),
      ],
      ...filtered.value.map((e) => [
        e.plate.number,
        when(e),
        captureBasis(e.job),
        e.station,
        gates[e.direction],
        types[e.job.kind],
        e.job.name,
        tr(e.group),
        e.member?.note,
        decision[e.plate.decision],
        e.plate.handled ? date(e.plate.handled, true) : '',
        e.job.id,
      ]),
    ]);
}
async function handle(list: Passage[], handled = true) {
  if (working.value) return;
  working.value = true;
  try {
    const changes = list.map(({ plate: p }) => ({
      job: p.job,
      idx: p.idx,
      number: p.number,
      version: p.version,
      handled,
    }));
    await api('acknowledge', { changes });
    await refresh();
    notify(handled ? tr('已处理 {0} 条提醒', changes.length) : tr('已恢复为未处理'));
  } catch (e) {
    warn(e);
  } finally {
    working.value = false;
  }
}
</script>
<template>
  <section class="visits">
    <div class="page-controls row">
      <div class="tabs">
        <button
          v-for="[id, title, icon] in tabs"
          :key="id"
          :class="{ on: tab === id }"
          :aria-label="title"
          @click="tab = id"
        >
          <component :is="icon" /><span>{{ title }}</span
          ><b v-if="id === 'alerts' && attention" class="counter">{{ attention }}</b>
        </button>
      </div>
      <span class="grow"></span>
      <button
        v-if="tab !== 'parking'"
        class="button button--outline"
        @click="download"
        :disabled="!total"
      >
        <Download />{{ tr('导出 CSV') }}
      </button>
    </div>
    <Parking v-if="tab === 'parking'" :events="events" :initial="q" @events="tab = 'events'" />
    <template v-else>
      <div class="card">
        <div class="bar visit-filters">
          <div class="row">
            <SearchField v-model="q" :placeholder="tr('搜索号码、点位或备注')" />
            <select v-model="site" :aria-label="tr('筛选点位')">
              <option value="">{{ tr('全部点位') }}</option>
              <option v-for="s in stations" :key="s">{{ s }}</option>
            </select>
            <select v-model="kind" :aria-label="tr('筛选来源')">
              <option value="">{{ tr('全部来源') }}</option>
              <option v-for="(name, key) in types" :value="key" :key="key">{{ name }}</option>
            </select>
            <select v-if="tab !== 'alerts'" v-model="group" :aria-label="tr('筛选名单')">
              <option value="">{{ tr('全部分组') }}</option>
              <option v-for="g in [...groups, '已过期', '未登记']" :key="g" :value="g">
                {{ tr(g) }}
              </option>
            </select>
            <select v-if="tab === 'events'" v-model="state" :aria-label="tr('筛选方向')">
              <option value="">{{ tr('全部方向') }}</option>
              <option v-for="(name, key) in gates" :key="key" :value="key">{{ name }}</option>
            </select>
            <select v-else-if="tab === 'pairs'" v-model="state" :aria-label="tr('筛选配对')">
              <option value="">{{ tr('全部状态') }}</option>
              <option value="paired">{{ tr('已配对') }}</option>
              <option value="missing">{{ tr('未配对') }}</option>
              <option value="conflict">{{ tr('同时进出') }}</option>
            </select>
            <select v-else v-model="state" :aria-label="tr('筛选提醒')">
              <option value="">{{ tr('全部状态') }}</option>
              <option value="pending">{{ tr('未处理') }}</option>
              <option value="handled">{{ tr('已处理') }}</option>
            </select>
          </div>
          <div class="row">
            <div class="time-picker row">
              <CalendarDays /><input
                class="input"
                type="date"
                v-model="since"
                :max="until"
                :aria-label="tr('起始日期')"
              /><small>{{ tr('至') }}</small
              ><input
                class="input"
                type="date"
                v-model="until"
                :min="since"
                :aria-label="tr('结束日期')"
              />
            </div>
            <label class="row"><input type="checkbox" v-model="verified" />{{ tr('仅已复核') }}</label>
            <button v-if="hasFilters" class="link" @click="clear">{{ tr('清除筛选') }}</button>
            <span class="grow"></span>
            <button
              v-if="tab === 'alerts' && unhandled.length"
              class="button button--outline"
              :disabled="working"
              @click="handle(unhandled)"
            >
              <CheckCheck />{{ tr('处理本页 {0} 条', unhandled.length) }}
            </button>
          </div>
        </div>
        <div class="pass-summary row">
          <strong>{{ summary }}</strong>
        </div>
        <FirstTask v-if="!ui.jobs.length && tab === 'events' && !hasFilters" page="visits" />
        <div class="empty page-empty" v-else-if="!total">
          <EmptyArt :kind="hasFilters ? 'search' : 'events'" />
          <strong>{{
            hasFilters
              ? tr('没有符合筛选条件的记录')
              : tab === 'pairs'
                ? tr('暂无可配对的通行记录')
                : tab === 'alerts'
                  ? tr('暂无匹配的关注车辆')
                  : tr('暂无通行记录')
          }}</strong>
          <span v-if="tab === 'pairs' && !hasFilters">{{
            tr('给同一地点的两次识别设置拍摄时间、入口和出口方向，系统会按完整车牌号计算停留时间。')
          }}</span>
          <span v-else-if="!hasFilters">{{
            tab === 'alerts'
              ? tr('车辆名单中分组为关注的号码会自动匹配已保存任务。')
              : tr('导入文件或保存相机快照后，在这里按号码、点位和日期查找记录。')
          }}</span>
          <button class="button button--outline" v-if="hasFilters" @click="clear">
            {{ tr('重置筛选') }}
          </button>
          <button
            class="button button--outline"
            v-else-if="tab === 'pairs' && events.length"
            @click="tab = 'events'"
          >
            {{ tr('补录通行信息') }}
          </button>
          <button
            class="button button--outline"
            v-else-if="tab === 'alerts'"
            @click="navigate('registry')"
          >
            {{ tr('管理车辆名单') }}
          </button>
          <button class="button button--outline" v-else @click="navigate('desk')">
            {{ tr('前往识别工作台') }}
          </button>
        </div>
        <template v-else>
          <div class="table-scroll">
            <table v-if="tab === 'pairs'" class="stay-table">
              <thead>
                <tr>
                  <th>{{ tr('车牌号') }}</th>
                  <th>{{ tr('点位') }}</th>
                  <th>{{ tr('入口时间') }}</th>
                  <th>{{ tr('出口时间') }}</th>
                  <th>{{ tr('停留时长') }}</th>
                  <th>{{ tr('复核状态') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="t in pairs" :key="t.entry.key">
                  <td>
                    <button class="number-link" @click="q = t.entry.plate.number">
                      {{ displayNumber(t.entry.plate.number) }}
                    </button>
                  </td>
                  <td>{{ t.entry.station }}</td>
                  <td
                    v-for="(e, i) in [t.start, t.end]"
                    :key="i"
                    :data-title="i === 0 ? tr('入口') : tr('出口')"
                  >
                    <button class="stamp-link" v-if="e" @click="openJob(e.job, e.plate.idx)">
                      <img class="visit-crop" :src="crop(e.plate)" alt="" />{{ when(e) }}
                      <ArrowUpRight /></button
                    ><span v-else>—</span>
                  </td>
                  <td>
                    <span class="tag" :class="t.elapsed != null ? 'done' : 'pending'">{{
                      length(t)
                    }}</span>
                  </td>
                  <td>
                    {{
                      [t.start, t.end].some((e) => e?.plate.decision === 'pending')
                        ? tr('待复核')
                        : tr('已复核')
                    }}
                  </td>
                </tr>
              </tbody>
            </table>
            <table v-else class="pass-table">
              <thead>
                <tr>
                  <th>{{ tr('车牌号 / 复核状态') }}</th>
                  <th>{{ tr('记录时间') }}</th>
                  <th>{{ tr('点位 / 方向') }}</th>
                  <th>{{ tr('名单分组') }}</th>
                  <th>{{ tr('来源文件') }}</th>
                  <th>{{ tab === 'alerts' ? tr('提醒处理') : tr('操作') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="e in rows" :key="e.key">
                  <td>
                    <button
                      class="file-cell"
                      @click="openJob(e.job, e.plate.idx)"
                      :title="tr('定位识别画面')"
                    >
                      <img class="visit-crop" :src="crop(e.plate)" alt="" /><span
                        ><strong>{{ displayNumber(e.plate.number) }}</strong
                        ><small>{{ decision[e.plate.decision] }}</small></span
                      >
                    </button>
                  </td>
                  <td>
                    {{ when(e)
                    }}<small>{{
                      e.captured
                        ? e.job.context?.timeSource
                          ? captureBasis(e.job)
                          : tr('拍摄时间')
                        : tr('导入时间')
                    }}</small>
                  </td>
                  <td>
                    <button
                      class="location-link"
                      @click="batchDialog('capture', [e.job])"
                      :title="tr('编辑通行信息')"
                    >
                      <MapPin /><span class="ellipsis" :title="e.station">{{
                        e.station || tr('补录点位')
                      }}</span></button
                    ><small>{{ gates[e.direction] }}</small>
                  </td>
                  <td>
                    <button
                      class="tag group-badge"
                      :data-kind="e.group"
                      @click="editMember(e.plate.number)"
                      :disabled="e.plate.number.length < 2"
                    >
                      {{ tr(e.group) }}</button><small class="ellipsis" :title="e.member?.note">{{
                      e.member?.note
                    }}</small>
                  </td>
                  <td>
                    <button class="doc-name" :title="e.job.name" @click="openJob(e.job, e.plate.idx)">
                      <span class="ellipsis">{{ e.job.name }}</span><ArrowUpRight /></button
                    ><small>{{ types[e.job.kind] }}</small>
                  </td>
                  <td v-if="tab === 'alerts'">
                    <button
                      class="link"
                      v-if="!e.plate.handled"
                      :disabled="working"
                      @click="handle([e])"
                    >
                      <Check />{{ tr('标记已处理') }}
                    </button>
                    <button
                      class="link"
                      v-else
                      :disabled="working"
                      @click="handle([e], false)"
                      :title="tr('撤销处理')"
                    >
                      <Undo2 />{{ tr('已处理') }}
                    </button>
                    <small v-if="e.plate.handled">{{ date(e.plate.handled) }}</small>
                  </td>
                  <td v-else>
                    <div class="row table-actions">
                      <button
                        class="icon"
                        :disabled="e.plate.number.length < 2"
                        :title="tr('车辆登记')"
                        @click="editMember(e.plate.number)"
                      >
                        <BookPlus />
                      </button>
                      <button
                        class="icon"
                        :title="tr('查找同号记录')"
                        :disabled="!e.plate.number"
                        @click="q = e.plate.number"
                      >
                        <Clock3 />
                      </button>
                      <button
                        class="icon"
                        :title="tr('通行信息')"
                        @click="batchDialog('capture', [e.job])"
                      >
                        <MapPin />
                      </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <Pager v-model="page" :size="size" :total="total" :key="tab" />
        </template>
      </div>
      <small v-if="tab === 'pairs'" class="foot-hint">{{
        tr(
          '按同号同点位的拍摄时间配对，出口匹配最近一条尚未配对的入口。同时进出时中止配对，需核对方向和时间。缺少点位、拍摄时间、方向或号码的 {0} 条记录已排除。任一端符合日期筛选即可显示。',
          missing,
        )
      }}</small>
      <small v-else class="foot-hint">{{
        tab === 'alerts'
          ? tr('按当前关注名单匹配，过期和已忽略记录除外。处理提醒不会代替车牌复核。')
          : tr('仅显示已保存且未忽略的识别结果。视频以轨迹为单位。缺少拍摄时间时，显示任务导入时间。')
      }}</small>
    </template>
  </section>
</template>
