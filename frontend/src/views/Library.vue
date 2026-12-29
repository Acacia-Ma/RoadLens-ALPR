<script setup lang="ts">
import { tr } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import FirstTask from '../ui/FirstTask.vue';
import EmptyArt from '../ui/EmptyArt.vue';
import { computed, ref, watch, onBeforeUnmount } from 'vue';
import {
  ArrowDownToLine,
  CalendarDays,
  ArrowLeft,
  ListChecks,
  CarFront,
  ArrowUpRight,
  Check,
  ChevronRight,
  FileImage,
  Flag,
  SquarePen,
  Undo2,
  X,
} from '@lucide/vue';
import {
  api,
  crop,
  csv,
  date,
  decision,
  displayNumber,
  includesText,
  percent,
  positionSource,
  plateColors,
  types,
} from '../lib/api';
import {
  archive,
  ui,
  modal,
  showVehicle,
  navigate,
  openJob,
  review as applyReview,
  warn,
} from '../lib/workspace';
import type { Task, Plate, Entry, Change } from '../lib/types';
import Pager from '../ui/Pager.vue';
import Viewer from '../ui/Viewer.vue';

const props = defineProps<{ review: boolean }>();
const q = ref('');
const color = ref('');
const scope = ref(props.review ? null : ui.statsScope);
ui.statsScope = null;
const scoped = computed(() => {
  const range = scope.value;
  if (!range) return archive.value;
  return archive.value.filter(
    ({ job, plate }) =>
      job.state === 'done' &&
      job.created >= range.from &&
      job.created < range.until &&
      plate.decision !== 'ignored' &&
      (!range.number || plate.number === range.number) &&
      (!range.color || plate.color === range.color),
  );
});
const source = ref<string>(scope.value?.source || '');
const status = ref(props.review ? 'pending' : '');
const page = ref(1);
const focus = ref('');
const size = props.review ? 8 : 12;
const detail = ref<Task | null>(null);
const viewer = ref<InstanceType<typeof Viewer>>();
const number = ref('');
const note = ref('');
const saving = ref(false);
const filters = computed(() => Array.from(new Set(scoped.value.map((e) => e.plate.color))));
const filtered = computed(() =>
  scoped.value
    .filter(
      ({ job, plate: p }) =>
        (!source.value || source.value === job.kind) &&
        (!color.value || color.value === p.color) &&
        (!status.value ||
          p.decision === status.value ||
          (status.value === 'flag' && p.reasons.length && p.decision === 'pending')) &&
        includesText([p.number, p.original, job.name, p.note].join(' '), q.value),
    )
    .sort((a, b) =>
      props.review ? Number(!!b.plate.reasons.length) - Number(!!a.plate.reasons.length) : 0,
    ),
);
const rows = computed(() => filtered.value.slice((page.value - 1) * size, page.value * size));
const keyFor = (p: Plate) => p.job + '-' + p.idx;
const current = computed(() => rows.value.find((e) => keyFor(e.plate) === focus.value) || rows.value[0]);
const active = computed(() =>
  detail.value?.id === current.value?.job.id ? detail.value?.plates[current.value?.plate.idx] : null,
);
const flagged = computed(
  () => scoped.value.filter((x) => x.plate.reasons.length && x.plate.decision === 'pending').length,
);
let requestId = 0;
watch([q, source, color, status, scope], () => {
  page.value = 1;
  focus.value = '';
});
watch(
  () => [current.value && keyFor(current.value.plate), current.value?.plate.version].join('/'),
  async () => {
    if (!props.review) return;
    const entry = current.value;
    const id = ++requestId;
    detail.value = null;
    if (!entry) return;
    try {
      const t = await api<Task>('jobs/' + entry.job.id);
      if (id !== requestId) return;
      detail.value = t;
      number.value = t.plates[entry.plate.idx].number;
      note.value = t.plates[entry.plate.idx].note;
    } catch (e) {
      warn(e);
    }
  },
  { immediate: true },
);
onBeforeUnmount(() => {
  requestId++;
});
async function submit(decision: Change['decision']) {
  if (!active.value || !detail.value || saving.value) return;
  saving.value = true;
  const pos = rows.value.indexOf(current.value);
  const selected = active.value;
  try {
    await applyReview(detail.value, [
      { idx: selected.idx, version: selected.version, decision, number: number.value, note: note.value },
    ]);
    const next = rows.value[pos] || rows.value[0];
    focus.value = next ? keyFor(next.plate) : '';
  } catch (e) {
    warn(e);
  } finally {
    saving.value = false;
  }
}
async function inspect({ job, plate }: Entry) {
  try {
    const full = await api<Task>('jobs/' + job.id);
    modal('inspect', full, full.plates[plate.idx]);
  } catch (e) {
    warn(e);
  }
}
const reviewable = computed(() => filtered.value.filter((e) => e.plate.decision === 'pending'));
function startReview() {
  ui.reviewSet = reviewable.value.map(({ plate }) => ({
    job: plate.job,
    idx: plate.idx,
    version: plate.version,
  }));
  if (ui.reviewSet.length) modal('session');
}
function clear() {
  scope.value = null;
  q.value = '';
  source.value = '';
  color.value = '';
  status.value = '';
}
function choose(e: Entry) {
  focus.value = keyFor(e.plate);
}
</script>
<template>
  <section class="catalog">
    <div class="stat-scope row" v-if="scope">
      <CalendarDays />
      <span
        >{{ tr('任务日期') }} <strong>{{ scope.label }}</strong></span
      >
      <span v-if="scope.number"
        >{{ tr('车牌') }} <strong>{{ displayNumber(scope.number) }}</strong></span
      >
      <span v-if="scope.color"
        >{{ tr('颜色') }} <strong>{{ tr(scope.color) }}</strong></span
      >
      <small>{{ tr('有效记录 {0} 条', filtered.length) }}</small>
      <span class="grow"></span>
      <button class="link" @click="navigate('stats')"><ArrowLeft />{{ tr('返回统计') }}</button>
      <button class="icon" :title="tr('移除统计范围')" @click="scope = null"><X /></button>
    </div>
    <div class="page-controls row">
      <SearchField v-model="q" :placeholder="tr('搜索号码、文件或复核备注')" />
      <select :aria-label="tr('复核状态')" v-model="status">
        <option value="">{{ tr('全部状态') }}</option>
        <option value="flag">{{ tr('存疑项 ({0})', flagged) }}</option>
        <option
          v-for="(label, id) in decision"
          :key="id"
          :value="id"
          :disabled="!!scope && id === 'ignored'"
        >
          {{ label }}
        </option>
      </select>
      <select v-if="!scope?.color" :aria-label="tr('车牌颜色')" v-model="color">
        <option value="">{{ tr('全部颜色') }}</option>
        <option v-for="c in filters" :key="c" :value="c">{{ tr(c) }}</option>
      </select>
      <select :aria-label="tr('来源')" v-model="source">
        <option value="">{{ tr('全部来源') }}</option>
        <option v-for="(name, id) in types" :key="id" :value="id">{{ name }}</option>
      </select>
      <button v-if="q || color || source || status" class="icon" :title="tr('清除筛选')" @click="clear">
        <X />
      </button>
      <div class="grow"></div>
      <button
        v-if="review"
        class="button button--primary"
        :title="tr('开始连续复核')"
        :disabled="!reviewable.length"
        @click="startReview"
      >
        <ListChecks />{{ tr('连续复核') }}<span v-if="reviewable.length">({{ reviewable.length }})</span>
      </button>
      <button class="button button--outline" :disabled="!filtered.length" @click="csv(filtered)">
        <ArrowDownToLine />{{ tr('导出 CSV') }}
      </button>
    </div>
    <FirstTask
      v-if="!ui.jobs.length && !q && !scope && !color && !source && status === (review ? 'pending' : '')"
      class="card"
      :page="review ? 'review' : 'library'"
    />
    <div v-else-if="!rows.length" class="card empty page-empty">
      <EmptyArt
        :kind="
          review && archive.length && status === 'pending' && !q && !color && !source ? 'done' : 'search'
        "
      />
      <strong>{{
        review && status === 'pending' && !q && !color && !source
          ? tr('暂无待复核车牌')
          : archive.length
            ? tr('没有匹配结果')
            : tr('档案中还没有车牌')
      }}</strong>
      <span v-if="!archive.length">{{ tr('导入素材或保存示例后，车牌会自动归档。') }}</span>
      <button class="button button--outline" v-if="archive.length" @click="clear">
        {{ tr('查看全部') }}
      </button>
      <button class="button button--outline" v-else @click="navigate('desk')">
        <FileImage />{{ tr('前往工作台') }}
      </button>
    </div>
    <div v-else-if="!review" class="card">
      <div class="table-scroll">
        <table class="plate-table">
          <thead>
            <tr>
              <th>{{ tr('号码 / 裁图') }}</th>
              <th>{{ tr('颜色及版式') }}</th>
              <th>{{ tr('检测分数') }}</th>
              <th>{{ tr('文字均分') }}</th>
              <th>{{ tr('复核状态') }}</th>
              <th>{{ tr('来源 / 时间') }}</th>
              <th>{{ tr('操作') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in rows" :key="keyFor(entry.plate)">
              <td>
                <button class="file-cell plate-cell" @click="inspect(entry)">
                  <img loading="lazy" :src="crop(entry.plate)" alt="" /><strong>{{
                    displayNumber(entry.plate.number)
                  }}</strong>
                </button>
              </td>
              <td>
                <span class="row color-dot"
                  ><i :style="{ background: plateColors[entry.plate.color] }"></i
                  >{{ tr(entry.plate.color) }} · {{ tr(entry.plate.layout) }}</span
                >
              </td>
              <td :data-title="entry.plate.score == null ? undefined : tr('检测')">
                {{
                  entry.plate.score == null ? positionSource(entry.plate) : percent(entry.plate.score)
                }}
              </td>
              <td :data-title="tr('文字')">{{ percent(entry.plate.ocr) }}</td>
              <td>
                <span class="tag" :class="entry.plate.decision">{{
                  decision[entry.plate.decision]
                }}</span><Flag
                  class="flag"
                  v-if="entry.plate.reasons.length && entry.plate.decision === 'pending'"
                />
              </td>
              <td>
                <button
                  class="summary"
                  :title="entry.job.name"
                  @click="openJob(entry.job, entry.plate.idx)"
                >
                  {{ entry.job.name }}</button><small>{{ date(entry.job.created) }}</small>
              </td>
              <td>
                <div class="row table-actions">
                  <button
                    class="icon"
                    :title="tr('以牌查车')"
                    :disabled="!entry.plate.number"
                    @click="showVehicle(entry.plate.number)"
                  >
                    <CarFront />
                  </button>
                  <button
                    class="icon"
                    :title="tr('复核与修正')"
                    @click="modal('edit', entry.job, entry.plate)"
                  >
                    <SquarePen /></button
                  ><button
                    :title="tr('定位画面')"
                    class="icon"
                    @click="openJob(entry.job, entry.plate.idx)"
                  >
                    <ArrowUpRight />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <Pager v-model="page" :total="filtered.length" :size="size" />
    </div>
    <div class="review-layout" v-else>
      <section class="card review-list">
        <header class="bar row">
          <h2>{{ tr('复核列表') }}</h2>
          <b class="counter">{{ filtered.length }}</b><small>{{ tr('存疑项优先') }}</small>
        </header>
        <button
          v-for="e in rows"
          :key="keyFor(e.plate)"
          :class="{ current: e === current }"
          @click="choose(e)"
        >
          <img :src="crop(e.plate)" class="crop" alt="" /><span
            ><strong>{{ displayNumber(e.plate.number) }}</strong
            ><small class="ellipsis">{{
              e.plate.decision !== 'pending'
                ? decision[e.plate.decision]
                : e.plate.reasons.map((r) => tr(r)).join(' · ') || e.job.name
            }}</small></span
          ><ChevronRight />
        </button>
        <Pager v-model="page" :total="filtered.length" :size="size" />
      </section>
      <section v-if="active && detail" class="review-pane">
        <Viewer
          ref="viewer"
          :key="keyFor(active)"
          :job="detail"
          :selected="active.idx"
          @pick="openJob(detail!, $event)"
        />
        <form class="card review-form" @submit.prevent="submit('confirmed')">
          <header class="row">
            <h2>{{ tr('核对号码') }}</h2>
            <small class="ellipsis" :title="detail.name">{{ detail.name }}</small>
            <button type="button" class="link" @click="modal('inspect', detail, active)">
              {{ tr('原始详情') }}<ArrowUpRight />
            </button>
          </header>
          <div class="review-values row">
            <img :src="crop(active)" :alt="tr('校正裁图')" />
            <label
              >{{ tr('当前号码')
              }}<input
                class="input"
                type="text"
                required
                v-model="number"
                maxlength="16"
                :aria-label="tr('当前号码')"
            /></label>
            <label
              >{{ tr('复核备注')
              }}<input
                class="input"
                type="text"
                :placeholder="tr('可选')"
                v-model="note"
                maxlength="200"
            /></label>
          </div>
          <div class="caution" v-if="active.reasons.length">
            <Flag />{{ active.reasons.map((r) => tr(r)).join(' · ') }}
          </div>
          <div class="row alternative" v-if="active.variants?.length">
            <button
              type="button"
              :title="tr('采用该号码并跳到对应原片画面')"
              v-for="v in active.variants"
              :key="v.number"
              class="tag"
              @click="
                number = v.number;
                if (v.frame != null) viewer?.compare(v.frame);
              "
            >
              {{ v.number || tr('未读出') }} × {{ v.hits
              }}<span v-if="v.frame != null"> {{ tr('· 第 {0} 帧', v.frame + 1) }}</span>
            </button>
          </div>
          <footer class="row">
            <small>{{ tr('模型原读数 {0}', active.original || tr('未读出')) }}</small><span
              class="grow"
            ></span>
            <button
              class="icon"
              :title="tr('恢复原读数')"
              :disabled="saving"
              type="button"
              v-if="active.version"
              @click="submit('pending')"
            >
              <Undo2 />
            </button>
            <button
              class="button button--outline"
              type="button"
              :disabled="saving"
              @click="submit('ignored')"
            >
              {{ tr('忽略') }}
            </button>
            <button class="button button--primary" :disabled="saving || !number.trim()">
              <Check />{{ tr('确认并保存') }}
            </button>
          </footer>
        </form>
      </section>
    </div>
  </section>
</template>
