<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, ref, watch } from 'vue';
import { ChevronRight, FileDown } from '@lucide/vue';
import type { Analysis, FlowEvent } from '../lib/flow';
import {
  breakdown,
  periods,
  dimensions,
  groupCsv,
  groupHead,
  groupFields,
  type GroupRow,
  type Grouping,
} from '../lib/flowGroups';
import { downloadCsv } from '../lib/api';
import Pager from './Pager.vue';
const props = defineProps<{ sources: Analysis[]; events: FlowEvent[] }>();
const emit = defineEmits<{ choose: [group: GroupRow] }>();
const grouping = defineModel<Grouping>({ required: true });
const all = computed(() => breakdown(props.sources, props.events, grouping.value));
const kind = ref<FlowEvent['kind']>('line');
const counts = computed(() => {
  const line = all.value.filter((g) => g.kind === 'line').length;
  return { line, zone: all.value.length - line };
});
watch(
  counts,
  (c) => {
    if (!c[kind.value]) kind.value = c.line ? 'line' : 'zone';
  },
  { immediate: true },
);
const list = computed(() => all.value.filter((g) => g.kind === kind.value));
const page = ref(1),
  size = 8;
const visible = computed(() => list.value.slice((page.value - 1) * size, page.value * size));
watch(list, () => {
  page.value = 1;
});
</script>
<template>
  <div class="flow-groups">
    <div class="row">
      <div class="flow-tabs">
        <button :aria-pressed="kind === 'line'" :disabled="!counts.line" @click="kind = 'line'">
          {{ tr('方向流量 ({0})', counts.line) }}
        </button>
        <button :aria-pressed="kind === 'zone'" :disabled="!counts.zone" @click="kind = 'zone'">
          {{ tr('区域停留 ({0})', counts.zone) }}
        </button>
      </div>
      <select :aria-label="tr('汇总范围')" v-model="grouping.by">
        <option v-for="(n, key) in dimensions" :key="key" :value="key">{{ n }}</option>
      </select>
      <select :aria-label="tr('汇总时间粒度')" v-model="grouping.period">
        <option v-for="(n, key) in periods" :key="key" :value="key">{{ n }}</option>
      </select>
      <span class="grow"></span>
      <button
        class="button button--outline"
        @click="downloadCsv(tr('车流分组汇总'), groupCsv(all, grouping))"
        :title="tr('导出方向流量和区域停留的全部分组')"
      >
        <FileDown />{{ tr('汇总 CSV') }}
      </button>
    </div>
    <div class="table-scroll">
      <table class="flow-group-table">
        <thead>
          <tr>
            <th v-for="h of groupHead[kind]" :key="h">{{ tr(h) }}</th>
            <th>{{ tr('事件') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="g of visible" :key="g.keys[0]">
            <td v-for="(value, i) in groupFields(g)" :key="i" :data-label="tr(groupHead[kind][i])">
              {{ value }}
            </td>
            <td>
              <button class="link" @click="emit('choose', g)">{{ tr('查看') }}<ChevronRight /></button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <Pager v-if="list.length > size" v-model="page" :total="list.length" :size="size" />
    <small>{{
      tr(
        '按筛选结果的事件起点分组，仅列有事件的时段。方向以画面为准，区域按名称和阈值分开统计。各组录像时长可能不同。',
      )
    }}</small>
  </div>
</template>
