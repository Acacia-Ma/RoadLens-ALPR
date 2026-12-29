<script setup lang="ts">
import { tr } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import EmptyArt from '../ui/EmptyArt.vue';
import { computed, ref, watch, onUnmounted } from 'vue';
import {
  BookUser,
  Plus,
  FileUp,
  Download,
  SquarePen,
  ArrowUpRight,
  Clock3,
  Bell,
  CarFront,
  UsersRound,
} from '@lucide/vue';
import { ui, memberIndex, archive, editMember, showVisits, modal } from '../lib/workspace';
import { displayNumber, downloadCsv, includesText, date } from '../lib/api';
import { groups, expired, passages } from '../lib/traffic';
import Pager from '../ui/Pager.vue';

const page = ref(1),
  size = 12,
  group = ref(''),
  q = ref(''),
  filter = ref('');
const now = ref(Date.now());
const timer = window.setInterval(() => (now.value = Date.now()), 60000);
onUnmounted(() => clearInterval(timer));
const counts = computed(() => {
  const result = new Map<string, { n: number; last: number }>();
  for (const e of passages(archive.value, memberIndex.value)) {
    if (!e.member) continue;
    const stats = result.get(e.plate.number) ?? { n: 0, last: e.at };
    stats.n++;
    result.set(e.plate.number, stats);
  }
  return result;
});
const metrics = computed(() => [
  { label: tr('已登记车辆'), key: '', icon: BookUser, total: ui.registry.length },
  { label: tr('有识别记录'), key: 'seen', icon: CarFront, total: counts.value.size },
  {
    label: tr('有效关注'),
    key: 'watch',
    icon: Bell,
    total: ui.registry.filter((m) => m.group === '关注' && !expired(m, now.value)).length,
  },
  {
    label: tr('已过期'),
    key: 'expired',
    icon: Clock3,
    total: ui.registry.filter((m) => expired(m, now.value)).length,
  },
]);
const filtered = computed(() =>
  ui.registry.filter(
    (m) =>
      (!group.value || group.value === m.group) &&
      (!filter.value ||
        (filter.value === 'seen' && counts.value.has(m.number)) ||
        (filter.value === 'watch' && m.group === '关注' && !expired(m, now.value)) ||
        (filter.value === 'expired' && expired(m, now.value))) &&
      includesText(m.number + ' ' + m.note, q.value),
  ),
);
const rows = computed(() => filtered.value.slice((page.value - 1) * size, page.value * size));
function choose(key: string) {
  filter.value = key;
  group.value = q.value = '';
}
function download() {
  downloadCsv(tr('车辆名单-{0}', Date.now()), [
    [tr('车牌号'), tr('分组'), tr('备注'), tr('有效期')],
    ...filtered.value.map((m) => [m.number, tr(m.group), m.note, m.expires]),
  ]);
}
watch([filter, q, group], () => (page.value = 1));
</script>
<template>
  <section class="registry">
    <div class="page-controls row">
      <SearchField :placeholder="tr('搜索车牌或登记备注')" v-model="q" />
      <select :aria-label="tr('按车辆分组筛选')" v-model="group">
        <option value="">{{ tr('全部分组') }}</option>
        <option v-for="g in groups" :key="g" :value="g">{{ tr(g) }}</option>
      </select>
      <span class="grow"></span>
      <button class="button button--outline" @click="modal('roster')">
        <FileUp />{{ tr('导入名单') }}
      </button>
      <button class="button button--outline" :disabled="!filtered.length" @click="download">
        <Download />{{ tr('导出 CSV') }}
      </button>
      <button class="button button--primary" @click="editMember()"><Plus />{{ tr('登记车辆') }}</button>
    </div>
    <div class="kpis roster-kpis metric-band" v-if="ui.registry.length">
      <button
        v-for="m in metrics"
        :key="m.key"
        class="card"
        :class="{ on: filter === m.key }"
        :aria-pressed="filter === m.key"
        @click="choose(m.key)"
      >
        <span class="row"><component :is="m.icon" />{{ m.label }}</span
        ><strong>{{ m.total }}</strong>
      </button>
    </div>
    <div class="card">
      <header class="bar row" v-if="ui.registry.length">
        <UsersRound />
        <h2>{{ metrics.find((m) => m.key === filter)?.label }}</h2>
        <small>{{ tr('{0} 辆', filtered.length) }}</small><span class="grow"></span
        ><button class="link" v-if="q || group || filter" @click="choose('')">
          {{ tr('清除筛选') }}
        </button>
      </header>
      <div v-if="!filtered.length" class="empty page-empty">
        <EmptyArt :kind="ui.registry.length ? 'search' : 'record'" /><strong>{{
          ui.registry.length ? tr('没有匹配的车辆') : tr('建立本机车辆名单')
        }}</strong>
        <span>{{
          ui.registry.length
            ? tr('可清除筛选或登记新车辆。')
            : tr('按常驻、访客、关注等分组管理车牌。导入后会与已有记录和新识别结果匹配。')
        }}</span>
        <button class="button button--primary" v-if="!ui.registry.length" @click="editMember()">
          <Plus />{{ tr('登记第一辆车') }}
        </button>
      </div>
      <template v-else>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{{ tr('车牌号') }}</th>
                <th>{{ tr('分组') }}</th>
                <th>{{ tr('登记备注') }}</th>
                <th>{{ tr('有效期至') }}</th>
                <th>{{ tr('识别记录') }}</th>
                <th>{{ tr('最近记录') }}</th>
                <th>{{ tr('操作') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in rows" :key="m.number">
                <td>
                  <button class="number-link" @click="editMember(m.number)">
                    {{ displayNumber(m.number) }}
                  </button>
                </td>
                <td>
                  <span class="tag group-badge" :data-kind="m.group">{{ tr(m.group) }}</span>
                </td>
                <td>
                  <span class="ellipsis roster-note" :title="m.note">{{ m.note || '—' }}</span>
                </td>
                <td :data-title="tr('有效期至')">
                  {{ m.expires || tr('长期') }}
                  <span v-if="expired(m, now)" class="tag failed">{{ tr('已过期') }}</span>
                </td>
                <td>
                  <button class="link" :disabled="!counts.has(m.number)" @click="showVisits(m.number)">
                    {{ tr('{0} 条', counts.get(m.number)?.n || 0) }}
                    <ArrowUpRight v-if="counts.has(m.number)" />
                  </button>
                </td>
                <td :data-title="tr('最近记录')">
                  {{ counts.has(m.number) ? date(counts.get(m.number)!.last, true) : '—' }}
                </td>
                <td>
                  <button class="icon" :title="tr('编辑车辆')" @click="editMember(m.number)">
                    <SquarePen />
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <Pager v-model="page" :size="size" :total="filtered.length" />
      </template>
    </div>
    <small class="foot-hint">{{
      tr(
        '识别记录按完整号码匹配，包含历史任务，不含已忽略项。关注提醒仅在本机显示，识别结果需人工核对。',
      )
    }}</small>
  </section>
</template>
