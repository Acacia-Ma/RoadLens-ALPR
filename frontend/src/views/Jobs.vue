<script setup lang="ts">
import { readPreference, savePreference } from '../lib/preferences';
import { tr, systemText } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import ActionMenu, { type MenuAction } from '../ui/ActionMenu.vue';
import FirstTask from '../ui/FirstTask.vue';
import EmptyArt from '../ui/EmptyArt.vue';
import { computed, ref, watch, onMounted, nextTick } from 'vue';
import {
  LayoutGrid,
  Copy,
  List,
  Film,
  Camera,
  Star,
  Trash2,
  RotateCcw,
  Download,
  ChevronRight,
  Eye,
  FileImage,
  Square,
  ArrowDownToLine,
  Archive,
  Activity,
  ArchiveRestore,
  MapPin,
  ChevronsUp,
  Columns2,
  X,
} from '@lucide/vue';
import {
  asset,
  displayNumber,
  plateColors,
  bytes,
  csv,
  date,
  datasetReady,
  duration,
  entries,
  label,
  pending,
  searchJob,
  types,
} from '../lib/api';
import {
  ui,
  schedule,
  analyzeVideos,
  comparePhotos,
  batchDialog,
  askDelete,
  navigate,
  cancel,
  modal,
  openJob,
  star,
  copy,
} from '../lib/workspace';
import type { Task } from '../lib/types';
import Pager from '../ui/Pager.vue';
const resume = ui.taskList;
ui.taskList = null;
const q = ref(resume?.search ?? '');
const batch = ref(resume?.batch ?? '');
const batches = computed(() => {
  const map = new Map<string, number>();
  for (const j of ui.jobs) if (j.batch) map.set(j.batch, (map.get(j.batch) || 0) + 1);
  return map;
});
const order = computed(() => new Map(ui.schedule.active.map((v, i) => [v.id, i])));
const position = computed(
  () => new Map(ui.schedule.active.filter((v) => v.state === 'queued').map((v, i) => [v.id, i + 1])),
);
const tiles = ref(readPreference('lens.taskView') === 'tiles');
watch(tiles, (value) => savePreference('lens.taskView', value ? 'tiles' : 'list'));
const sortBy = ref(resume?.sort ?? 'newest');
const collator = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' });
const validPlates = (t: Task) => t.plates.filter((p) => p.decision !== 'ignored');
const ordered = computed(() => {
  if (tab.value === 'active')
    return [...ui.jobs].sort(
      (a, b) => (order.value.get(a.id) ?? Infinity) - (order.value.get(b.id) ?? Infinity),
    );
  if (sortBy.value === 'newest') return ui.jobs;
  const arranged = [...ui.jobs];
  switch (sortBy.value) {
    case 'oldest':
      return arranged.sort((a, b) => a.created - b.created);
    case 'file':
      return arranged.sort((a, b) => collator.compare(a.name, b.name));
    case 'time':
      return arranged.sort((a, b) => (b.elapsed ?? -1) - (a.elapsed ?? -1));
    case 'count': {
      const counts = new Map(arranged.map((t) => [t.id, validPlates(t).length]));
      return arranged.sort((a, b) => counts.get(b.id)! - counts.get(a.id)!);
    }
    default:
      return arranged;
  }
});
function filterBatch(id: string) {
  tab.value = 'all';
  source.value = '';
  q.value = '';
  batch.value = id;
}
const tab = ref(resume?.tab ?? 'all');
const source = ref(resume?.source ?? '');
const page = ref(resume?.page ?? 1);
const selected = ref(new Set<string>());
let anchor = '';
const size = 12;
const tabs = computed(() => [
  ['all', tr('全部任务')],
  ['active', tr('处理中')],
  ['done', tr('已完成')],
  ['failed', tr('异常与取消')],
  ['starred', tr('已收藏')],
  ['dataset', tr('可导标注')],
]);
const filtered = computed(() =>
  ordered.value.filter((job) => {
    const ok =
      tab.value === 'all' ||
      (tab.value === 'active' && pending(job)) ||
      (tab.value === 'failed' && ['failed', 'cancelled'].includes(job.state)) ||
      tab.value === job.state ||
      (tab.value === 'dataset' && datasetReady(job)) ||
      (tab.value === 'starred' && job.starred);
    return (
      ok &&
      (!batch.value || job.batch === batch.value) &&
      (!source.value || source.value === job.kind || (source.value === 'inbox' && !!job.inbox)) &&
      searchJob(job, q.value)
    );
  }),
);
const rows = computed(() => filtered.value.slice((page.value - 1) * size, page.value * size));
const numbers = computed(() => new Map(rows.value.map((t) => [t.id, validPlates(t)])));
const checked = computed(() => filtered.value.filter((j) => selected.value.has(j.id)));
const videoSelection = computed(() =>
  checked.value.filter((j) => j.state === 'done' && j.kind === 'video'),
);
const photos = computed(() => checked.value.filter((j) => j.state === 'done' && j.kind !== 'video'));
const exportable = computed(() =>
  (checked.value.length ? checked.value : filtered.value).filter((j) => j.state === 'done'),
);
const availableRows = computed(() => rows.value.filter((j) => !pending(j)));
const pageChecked = computed(() => availableRows.value.filter((j) => selected.value.has(j.id)).length);
const all = computed(() => pageChecked.value > 0 && pageChecked.value === availableRows.value.length);
const selectable = computed(() => filtered.value.filter((j) => !pending(j)));
function applySelection(jobs: Task[], on: boolean) {
  const next = new Set(selected.value);
  for (const row of jobs) {
    if (on) next.add(row.id);
    else next.delete(row.id);
  }
  selected.value = next;
  anchor = '';
}
function toggle() {
  applySelection(availableRows.value, !all.value);
}
function selectRow(j: Task, event: MouseEvent) {
  const page = availableRows.value;
  const start = page.findIndex((row) => row.id === anchor);
  const end = page.findIndex((row) => row.id === j.id);
  if (end < 0) return;
  const range =
    event.shiftKey && start >= 0 ? page.slice(Math.min(start, end), Math.max(start, end) + 1) : [j];
  applySelection(range, (event.currentTarget as HTMLInputElement).checked);
  anchor = j.id;
}
function resetSelection() {
  selected.value = new Set();
  anchor = '';
}
watch([page, sortBy], () => {
  anchor = '';
});
watch(sortBy, () => (page.value = 1));
watch([q, tab, source, batch], () => {
  page.value = 1;
  resetSelection();
});
watch(selectable, (items) => {
  const valid = new Set(items.map((t) => t.id));
  for (const id of selected.value) if (!valid.has(id)) selected.value.delete(id);
  if (!valid.has(anchor)) anchor = '';
});

function preview(job: Task, quick = false) {
  const list = {
    ids: filtered.value.map((j) => j.id),
    opened: job.id,
    current: job.id,
    page: page.value,
    scroll: window.scrollY,
    selected: [...selected.value],
    search: q.value,
    source: source.value,
    tab: tab.value,
    sort: sortBy.value,
    batch: batch.value,
  };
  if (quick) {
    ui.peekList = list;
    modal('peek', job);
    return;
  }
  ui.taskList = list;
  openJob(job);
}
function spacePreview(event: KeyboardEvent, job: Task) {
  if (job.state !== 'done' || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  if (!event.repeat) preview(job, true);
}
onMounted(async () => {
  if (!resume) return;
  const eligible = new Set(selectable.value.map((t) => t.id));
  selected.value = new Set(resume.selected.filter((id) => eligible.has(id)));
  const i = filtered.value.findIndex((t) => t.id === resume.current);
  if (i >= 0) page.value = Math.floor(i / size) + 1;
  await nextTick();
  if (ui.page !== 'queue') return;
  const target = document.querySelector<HTMLButtonElement>(
    '.job-table [data-task="' + CSS.escape(resume.current) + '"] .file-cell',
  );
  if (resume.opened === resume.current) window.scrollTo({ top: resume.scroll });
  if (!target) return;
  const box = target.getBoundingClientRect();
  if (box.top < 120 || box.bottom > innerHeight) target.scrollIntoView({ block: 'center' });
  target.focus({ preventScroll: true });
});

function actions(job: Task) {
  const items: MenuAction[] = [
    { text: tr('通行信息'), icon: MapPin, run: () => batchDialog('capture', [job]) },
    { text: tr('复制文件名'), icon: Copy, run: () => copy(job.name) },
  ];
  if (!pending(job)) {
    items.push({ text: tr('重新识别'), icon: RotateCcw, run: () => modal('rerun', job) });
    if (!ui.movingToTrash)
      items.push({ text: tr('移入回收站'), icon: Trash2, danger: true, run: () => askDelete([job]) });
  }
  return items;
}
</script>
<template>
  <section class="catalog tasks" :class="{ tiles }">
    <div class="card jobs-panel">
      <div class="page-controls row job-tools">
        <div class="tabs" role="group" :aria-label="tr('任务状态')">
          <button
            v-for="[id, name] in tabs"
            :key="id"
            :class="{ on: id === tab }"
            :aria-pressed="id === tab"
            @click="tab = id"
          >
            {{ name }}
          </button>
        </div>
        <div class="grow"></div>
        <button
          class="button button--outline"
          @click="batchDialog('batch', exportable)"
          :disabled="!exportable.length"
        >
          <Archive />{{ tr('批量导出{0}', exportable.length ? ' (' + exportable.length + ')' : '') }}
        </button>
        <button
          class="button button--outline"
          @click="csv(entries(checked.length ? checked : filtered))"
          :disabled="!filtered.length"
        >
          <ArrowDownToLine />CSV
        </button>
      </div>
      <div class="bar row job-filters">
        <SearchField :placeholder="tr('搜索文件名或车牌号')" v-model="q" />
        <select :aria-label="tr('按来源筛选')" v-model="source">
          <option value="">{{ tr('全部来源') }}</option>
          <option value="inbox">{{ tr('自动收件') }}</option>
          <option v-for="(name, id) in types" :key="id" :value="id">{{ name }}</option>
        </select>
        <button class="link" v-if="batch" @click="batch = ''" :title="tr('取消批次筛选')">
          {{ tr('同批次 {0} 份', batches.get(batch) ?? 0) }}<X />
        </button>
        <span class="grow"></span>
        <small class="job-count">{{ tr('共 {0} 个任务', filtered.length) }}</small>
        <select v-if="tab !== 'active'" v-model="sortBy" :aria-label="tr('任务排序')" class="job-sort">
          <option value="newest">{{ tr('最新创建') }}</option>
          <option value="oldest">{{ tr('最早创建') }}</option>
          <option value="file">{{ tr('按文件名') }}</option>
          <option value="count">{{ tr('结果最多') }}</option>
          <option value="time">{{ tr('耗时最长') }}</option>
        </select>
        <small v-else class="job-sort">{{ tr('按队列顺序') }}</small>
        <div class="view-toggle" role="group" :aria-label="tr('任务显示方式')">
          <button class="icon" :aria-pressed="!tiles" :title="tr('列表视图')" @click="tiles = false">
            <List />
          </button>
          <button class="icon" :aria-pressed="tiles" :title="tr('网格视图')" @click="tiles = true">
            <LayoutGrid />
          </button>
        </div>
        <button class="icon open-trash" :title="tr('回收站')" @click="navigate('storage')">
          <ArchiveRestore />
        </button>
      </div>
      <div v-if="checked.length" class="row job-selection">
        <button class="link" :title="tr('取消选择')" @click="resetSelection">
          <X /> {{ tr('已选择 {0} 项', checked.length) }}
        </button>
        <button
          class="link select-everything"
          v-if="all && checked.length < selectable.length"
          @click="applySelection(selectable, true)"
        >
          {{ tr('选择全部 {0} 项', selectable.length) }}
        </button>
        <span class="grow"></span>
        <button
          v-if="videoSelection.length"
          class="button button--outline"
          @click="analyzeVideos(videoSelection)"
        >
          <Activity />{{ tr('分析视频 ({0})', videoSelection.length) }}
        </button>
        <button v-if="photos.length" class="button button--outline" @click="comparePhotos(photos)">
          <Columns2 />{{ tr('试算图片 ({0})', photos.length) }}
        </button>
        <button
          v-if="checked.length"
          class="button button--outline"
          @click="batchDialog('capture', checked)"
        >
          <MapPin />{{ tr('通行信息') }}
        </button>
        <button
          v-if="checked.length"
          class="button button--outline remove"
          :disabled="ui.movingToTrash"
          @click="askDelete(checked)"
        >
          <Trash2 />{{ tr('删除所选 ({0})', checked.length) }}
        </button>
      </div>
      <FirstTask v-if="!ui.jobs.length && tab === 'all' && !q && !source && !batch" page="queue" />
      <div v-else-if="!filtered.length" class="empty page-empty">
        <EmptyArt kind="search" /><strong>{{ tr('未找到匹配任务') }}</strong>
        <span v-if="tab === 'dataset'">{{
          tr('完成图片或相机快照的全部车牌复核后，可在此批量导出标注数据集。')
        }}</span>
        <span v-else>{{ tr('更换筛选条件后重试。') }}</span>
        <button
          class="button button--outline"
          @click="
            batch = '';
            q = '';
            source = '';
            tab = 'all';
          "
        >
          {{ tr('清除筛选') }}
        </button>
      </div>
      <template v-else>
        <div class="table-scroll">
          <table class="job-table">
            <thead>
              <tr>
                <th>
                  <input
                    type="checkbox"
                    :aria-label="tr('选择本页已结束的任务')"
                    :checked="all"
                    :indeterminate="pageChecked > 0 && !all"
                    :disabled="!availableRows.length"
                    @change="toggle"
                  />
                </th>
                <th class="job-heading">{{ tiles ? tr('选择本页') : tr('文件 / 创建时间') }}</th>
                <th>{{ tr('状态') }}</th>
                <th>{{ tr('识别结果') }}</th>
                <th>{{ tr('耗时') }}</th>
                <th>{{ tr('操作') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="j in rows"
                :key="j.id"
                :data-task="j.id"
                :class="{ checked: selected.has(j.id) }"
              >
                <td>
                  <input
                    :aria-label="tr('选择 {0}', j.name)"
                    type="checkbox"
                    :value="j.id"
                    :checked="selected.has(j.id)"
                    :title="tr('按住 Shift 可选择本页连续任务')"
                    @click="selectRow(j, $event)"
                    :disabled="pending(j)"
                  />
                </td>
                <td>
                  <button
                    class="file-cell"
                    @click="preview(j)"
                    @keydown.space="spacePreview($event, j)"
                    :aria-keyshortcuts="j.state === 'done' ? 'Space' : undefined"
                    :title="j.state === 'done' ? tr('打开工作台 · 空格快速预览') : j.name"
                  >
                    <div class="job-preview">
                      <img
                        v-if="j.state === 'done'"
                        :src="asset(j, 'thumb.jpg')"
                        loading="lazy"
                        alt=""
                      /><i v-else><Film v-if="j.kind === 'video'" /><FileImage v-else /></i
                      ><b v-if="j.kind !== 'image'" :title="types[j.kind]"
                        ><Film v-if="j.kind === 'video'" /><Camera v-else
                      /></b>
                    </div>
                    <span
                      ><strong class="ellipsis" :title="j.name">{{ j.name }}</strong
                      ><small
                        >{{ j.inbox ? tr('收件 · ') : '' }}{{ date(j.created) }} ·
                        {{ bytes(j.size) }}</small
                      ></span
                    >
                  </button>
                  <div
                    v-if="j.segment || j.plan || (!batch && (batches.get(j.batch) ?? 0) > 1)"
                    class="job-notes"
                  >
                    <span v-if="j.segment">{{
                      tr('选段 {0}–{1} 帧', j.segment.start + 1, j.segment.end)
                    }}</span>
                    <span v-if="j.plan?.focus">{{ tr('重点区域') }}</span>
                    <span v-if="j.plan?.light">{{ tr('暗光增强') }}</span>
                    <button
                      v-if="!batch && (batches.get(j.batch) ?? 0) > 1"
                      class="link"
                      @click="filterBatch(j.batch)"
                    >
                      {{ tr('查看同批 {0} 份', batches.get(j.batch)) }}
                    </button>
                  </div>
                </td>
                <td class="job-state">
                  <span :class="['tag', j.state]">{{
                    ui.schedule.held === j.id ? tr('已暂停') : label[j.state]
                  }}</span>
                  <small v-if="j.state === 'queued' && position.has(j.id)">{{
                    tr('等待第 {0} 位', position.get(j.id))
                  }}</small><small v-if="pending(j) && j.total">{{
                    tr('{0} / {1} 帧', j.processed, j.total)
                  }}</small>
                </td>
                <td>
                  <button
                    class="summary"
                    @click="preview(j)"
                    :title="systemText(j.error) || j.plates.map((p) => p.number).join(tr('、'))"
                  >
                    <span v-if="j.error || !numbers.get(j.id)?.length" class="ellipsis">{{
                      systemText(j.error) || (j.state === 'done' ? tr('无有效结果') : '—')
                    }}</span>
                    <template v-else>
                      <span v-for="p in numbers.get(j.id)?.slice(0, 2)" :key="p.idx" class="job-number"
                        ><i :style="{ background: plateColors[p.color] }" />{{
                          displayNumber(p.number)
                        }}</span
                      >
                      <span v-if="(numbers.get(j.id)?.length || 0) > 2" class="job-more"
                        >+{{ (numbers.get(j.id)?.length || 0) - 2 }}</span
                      >
                    </template>
                  </button>
                </td>
                <td class="job-elapsed">{{ j.elapsed != null ? duration(j.elapsed) : '—' }}</td>
                <td>
                  <div class="row table-actions">
                    <button
                      v-if="j.state === 'queued'"
                      class="icon"
                      :title="tr('优先处理')"
                      :disabled="ui.scheduling || position.get(j.id) === 1"
                      @click="schedule({ next: j.id })"
                    >
                      <ChevronsUp />
                    </button>
                    <button
                      class="icon"
                      :title="tr('收藏')"
                      :aria-pressed="!!j.starred"
                      :class="{ gold: j.starred }"
                      @click="star(j)"
                    >
                      <Star :fill="j.starred ? 'currentColor' : 'none'" />
                    </button>
                    <button
                      v-if="pending(j)"
                      class="icon"
                      :title="tr('取消任务')"
                      :disabled="j.state === 'cancelling'"
                      @click="cancel(j)"
                    >
                      <Square />
                    </button>
                    <template v-else>
                      <button
                        class="icon"
                        :title="tr('导出')"
                        v-if="j.state === 'done'"
                        @click="modal('export', j)"
                      >
                        <Download />
                      </button>
                    </template>
                    <ActionMenu :label="tr('{0} 的更多操作', j.name)" :actions="actions(j)" />
                    <button
                      v-if="j.state === 'done'"
                      class="icon peek-button"
                      :title="tr('快速预览')"
                      aria-haspopup="dialog"
                      :aria-label="tr('快速预览 {0}', j.name)"
                      @click="preview(j, true)"
                    >
                      <Eye />
                    </button>
                    <button v-else class="icon" :title="tr('查看任务')" @click="preview(j)">
                      <ChevronRight />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <Pager v-model="page" :total="filtered.length" :size="size" />
      </template>
    </div>
  </section>
</template>
