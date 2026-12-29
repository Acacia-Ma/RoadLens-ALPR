<script setup lang="ts">
import { tr } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import { ask } from '../lib/confirmation';
import EmptyArt from '../ui/EmptyArt.vue';
import { computed, ref, watch, onUnmounted } from 'vue';
import {
  Archive,
  ArchiveRestore,
  FileCheck2,
  RefreshCw,
  Trash2,
  HardDrive,
  FileImage,
  Film,
  Camera,
  Star,
  ShieldCheck,
  LoaderCircle,
  RotateCcw,
  ChevronDown,
} from '@lucide/vue';
import { api, bytes, date, label, types, pending } from '../lib/api';
import { ui, refresh, notify, poll, warn, forgetUndo } from '../lib/workspace';
import type { Task, Bundle } from '../lib/types';
import Pager from '../ui/Pager.vue';
import MediaAudit from '../ui/MediaAudit.vue';
const examining = ref(false);
interface Retired extends Pick<Task, 'id' | 'name' | 'state' | 'starred' | 'size' | 'kind' | 'created'> {
  removed: number;
  token: string;
  missing: boolean;
  plates: number;
}
interface Inventory {
  revision: number;
  totals: { originals: number; results: number; trash: number; examples: number };
  trash: Retired[];
  missing: number;
  available: number;
  capacity: number;
  pending: number;
}
const data = ref<Inventory>(),
  q = ref(''),
  order = ref('recent'),
  marked = ref<string[]>([]);
const loading = ref(false),
  busy = ref(false),
  failure = ref(''),
  page = ref(1),
  per = 10;
const colors = ['#fa7235', '#4b79d9', '#e6b04c', '#96a2b6'];
const sources = { image: FileImage, video: Film, camera: Camera };
const groups = computed(() => {
  if (!data.value) return [];
  const { originals, results, trash, examples } = data.value.totals;
  return [
    { title: tr('源文件副本'), size: originals },
    { title: tr('识别结果'), size: results },
    { title: tr('回收站'), size: trash },
    { title: tr('示例缓存'), size: examples },
  ];
});
const total = computed(() => groups.value.reduce((s, g) => s + g.size, 0));
const count = computed(() => ui.jobs.filter((j) => !pending(j)).length);
const entries = computed(() => {
  const text = q.value.trim().toLowerCase();
  const list = (data.value?.trash || []).filter((e) => e.name.toLowerCase().includes(text));
  if (order.value === 'size') list.sort((a, b) => b.size - a.size);
  if (order.value === 'old') list.reverse();
  return list;
});
const visible = computed(() => entries.value.slice((page.value - 1) * per, page.value * per));
const selected = computed(() => entries.value.filter((e) => marked.value.includes(e.token)));
const all = computed(
  () => !!visible.value.length && visible.value.every((e) => marked.value.includes(e.token)),
);
const some = computed(() => visible.value.some((e) => marked.value.includes(e.token)));
const capacity = computed(() =>
  data.value ? Math.round((data.value.available / data.value.capacity) * 100) : 0,
);
function toggle() {
  const ids = visible.value.map((e) => e.token);
  marked.value = all.value
    ? marked.value.filter((v) => !ids.includes(v))
    : Array.from(new Set([...marked.value, ...ids]));
}
let epoch = 0;
async function load() {
  const id = ++epoch;
  loading.value = true;
  try {
    const result = await api<Inventory>('storage');
    if (id !== epoch) return;
    data.value = result;
    const valid = new Set(result.trash.map((t) => t.token));
    marked.value = marked.value.filter((k) => valid.has(k));
    failure.value = '';
  } catch (e) {
    if (id === epoch) failure.value = (e as Error).message;
  } finally {
    if (id === epoch) loading.value = false;
  }
}
async function change(items: Retired[], purge = false) {
  if (!items.length || busy.value) return;
  const size = bytes(items.reduce((s, r) => s + r.size, 0));
  const entries = items.map(({ id, token }) => ({ id, token }));
  if (
    purge &&
    !(await ask({
      tone: 'danger',
      title: tr('永久删除 {0} 个任务？', entries.length),
      message: tr('系统会删除所选任务的媒体和全部复核记录，无法撤销。原始导入位置的文件会保留。'),
      detail:
        items
          .slice(0, 2)
          .map((item) => item.name)
          .join(tr('、')) +
        (items.length > 2 ? tr(' 等') : '') +
        ' · ' +
        size,
      action: tr('永久删除'),
    }))
  )
    return;
  busy.value = true;
  try {
    const res = await api<{ pendingCleanup?: number }>('trash/' + (purge ? 'purge' : 'restore'), {
      entries,
    });
    forgetUndo(entries);
    notify(
      (purge ? tr('已永久删除 {0} 个任务', items.length) : tr('已恢复 {0} 个任务', items.length)) +
        (res.pendingCleanup ? tr('，占用中的文件稍后自动清理') : ''),
    );
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
    await Promise.all([load(), refresh().catch(warn)]);
  }
}
async function backup() {
  if (busy.value || ui.bundle) return;
  if (
    !(await ask({
      tone: 'privacy',
      title: tr('创建工作区备份？'),
      message: tr('已结束的任务和车辆名单将打包为 ZIP，包含未遮挡媒体、车牌号码和备注。'),
      detail: tr('备份文件未加密，请妥善保管。'),
      action: tr('创建备份'),
    })) ||
    ui.bundle
  )
    return;
  busy.value = true;
  try {
    ui.bundle = await api<Bundle>('storage/backup', {});
    void poll();
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
watch([q, order], () => {
  page.value = 1;
  marked.value = [];
});
let timer: number;
watch(
  () => ui.revision,
  () => {
    clearTimeout(timer);
    if (!data.value) void load();
    else if (data.value.revision !== ui.revision) timer = window.setTimeout(load, 500);
  },
  { immediate: true },
);
onUnmounted(() => {
  epoch++;
  clearTimeout(timer);
});
</script>
<template>
  <section class="archive-board">
    <div class="row storage-line">
      <HardDrive /><span>{{ tr('当前工作区') }}</span
      ><span v-if="data" class="storage-disk">{{
        tr('磁盘可用 {0} / {1} · {2}%', bytes(data.available), bytes(data.capacity), capacity)
      }}</span>
      <div class="grow"></div>
      <button class="link" :disabled="loading" @click="load">
        <RefreshCw :class="{ spin: loading }" />{{ tr('刷新') }}
      </button>
    </div>
    <div class="caution" v-if="failure">{{ failure }}</div>
    <template v-if="data">
      <div class="storage-top">
        <section class="card storage-usage">
          <h2>{{ tr('任务媒体占用') }}</h2>
          <div class="storage-measure">
            <strong>{{ bytes(total) }}</strong><span>{{
              tr('{0} 个任务 · 回收站 {1} 项', ui.jobs.length, data.trash.length)
            }}</span>
          </div>
          <div class="storage-bar" aria-hidden="true">
            <i
              v-for="(g, i) in groups"
              :key="g.title"
              :style="{ background: colors[i], width: (total ? (g.size / total) * 100 : 0) + '%' }"
            ></i>
          </div>
          <div class="storage-breakdown">
            <div v-for="(g, i) in groups" :key="g.title">
              <i :style="{ background: colors[i] }"></i><span>{{ g.title }}</span
              ><strong>{{ bytes(g.size) }}</strong>
            </div>
          </div>
          <small>{{
            tr('只计任务目录内的媒体与轨迹。模型、收件目录、数据库和临时打包文件另占空间。')
          }}</small>
          <p v-if="data.missing" class="caution">
            {{ tr('{0} 个任务的源文件缺失、不可读或大小异常，请检查工作区。', data.missing) }}
          </p>
          <p v-if="data.pending" class="caution">
            {{ tr('{0} 个已删除任务的文件正在等待释放。', data.pending) }}
          </p>
        </section>
        <section class="card storage-backup">
          <h2 class="row"><Archive />{{ tr('工作区备份') }}</h2>
          <span>{{
            tr(
              '包含 {0} 个已结束任务、{1} 条车辆名单，以及对应的原始媒体、识别结果、复核历史和分析配置。',
              count,
              ui.registry.length,
            )
          }}</span>
          <small>{{
            tr('不含回收站、示例缓存、进行中的任务、收件目录与规则。压缩包内有未遮挡画面和明文号码。')
          }}</small>
          <div class="row backup-actions">
            <button
              class="button button--primary"
              :disabled="busy || !!ui.bundle || (!count && !ui.registry.length)"
              @click="backup"
            >
              <LoaderCircle v-if="busy" class="spin" /><ShieldCheck v-else />{{ tr('创建备份 ZIP') }}
            </button>
            <button
              class="button button--outline"
              :aria-expanded="examining"
              @click="examining = !examining"
            >
              <FileCheck2 />{{ examining ? tr('收起检查') : tr('检查媒体文件') }}
            </button>
          </div>
          <small class="caution" v-if="ui.bundle">{{ tr('请先下载或关闭当前导出文件。') }}</small>
          <details>
            <summary class="row"><ArchiveRestore />{{ tr('如何恢复备份') }}<ChevronDown /></summary>
            <p>
              {{
                tr(
                  '双击项目中的「恢复备份.cmd」，把本机可信的工作区 ZIP 拖入窗口并按回车。启动器会逐文件校验，在 var-restored 下创建独立目录并启动服务。原工作区保持不变。下次按窗口提示使用 -DataDir 打开恢复目录。',
                )
              }}
            </p>
          </details>
        </section>
      </div>
      <MediaAudit v-if="examining" @close="examining = false" />
      <section class="card storage-bin">
        <div class="bar row">
          <h2 class="row">
            <Trash2 />{{ tr('回收站') }}<b class="counter">{{ data.trash.length }}</b>
          </h2>
          <div class="grow"></div>
          <SearchField :placeholder="tr('搜索已移除的文件')" v-model="q" />
          <select v-model="order" :aria-label="tr('回收站排序')">
            <option value="recent">{{ tr('最近移除') }}</option>
            <option value="old">{{ tr('最早移除') }}</option>
            <option value="size">{{ tr('占用最大') }}</option>
          </select>
        </div>
        <div v-if="!entries.length" class="empty storage-empty">
          <EmptyArt :kind="data.trash.length ? 'search' : 'storage'" /><strong>{{
            data.trash.length ? tr('没有匹配的文件') : tr('回收站为空')
          }}</strong
          ><span>{{ tr('从任务中心删除的任务会在这里保留，直到手动永久删除。') }}</span>
        </div>
        <template v-else>
          <div class="row storage-actions">
            <label class="row"
              ><input
                type="checkbox"
                :aria-label="tr('选择本页回收站任务')"
                :checked="all"
                :indeterminate="some && !all"
                @change="toggle"
              />{{ tr('选择本页') }}</label
            >
            <span class="grow"></span>
            <template v-if="selected.length"
              ><small>{{ tr('已选 {0} 项', selected.length) }}</small
              ><button class="link" @click="marked = []">{{ tr('取消选择') }}</button>
              <button class="button button--outline" :disabled="busy" @click="change(selected)">
                <RotateCcw />{{ tr('恢复所选') }}
              </button>
              <button
                class="button button--outline remove"
                :disabled="busy"
                @click="change(selected, true)"
              >
                <Trash2 />{{ tr('永久删除所选') }}
              </button>
            </template>
            <small v-else>{{ tr('不会自动清空') }}</small>
          </div>
          <article v-for="e in visible" :key="e.token" class="storage-item">
            <input
              type="checkbox"
              v-model="marked"
              :value="e.token"
              :aria-label="tr('选择 {0}', e.name)"
            />
            <div class="storage-info row">
              <component :is="sources[e.kind]" />
              <div>
                <strong class="ellipsis" :title="e.name">{{ e.name }}</strong><small
                  >{{ tr('{0} · {1} · {2} 条结果', types[e.kind], label[e.state], e.plates) }}
                  <Star v-if="e.starred"
                /></small>
              </div>
            </div>
            <span
              >{{ bytes(e.size)
              }}<small v-if="e.missing" class="caution">{{ tr('文件异常') }}</small></span
            >
            <span
              >{{ date(e.removed, true) }}<small>{{ tr('移入时间') }}</small></span
            >
            <div class="row">
              <button class="button button--outline" :disabled="busy" @click="change([e])">
                <RotateCcw />{{ tr('恢复') }}
              </button>
              <button
                class="icon remove"
                :title="tr('永久删除')"
                :disabled="busy"
                @click="change([e], true)"
              >
                <Trash2 />
              </button>
            </div>
          </article>
          <Pager v-model="page" :total="entries.length" :size="per" />
        </template>
      </section>
    </template>
    <div v-else-if="loading" class="empty"><LoaderCircle class="spin" />{{ tr('统计本地文件…') }}</div>
  </section>
</template>
