<script setup lang="ts">
import { tr, systemText } from '../lib/i18n';

import SearchField from '../ui/SearchField.vue';
import { computed, ref, watch, onMounted } from 'vue';
import { FileCheck2, X, Download, LoaderCircle, RefreshCw, Copy, ArrowUpRight } from '@lucide/vue';
import { api, bytes, date, types, downloadCsv } from '../lib/api';
import { ui, copy, openJob } from '../lib/workspace';
import type { Task } from '../lib/types';
import Pager from './Pager.vue';

interface Examined extends Pick<Task, 'id' | 'name' | 'created' | 'kind' | 'size'> {
  files: number;
  verified: number;
  untracked: number;
  bytes: number;
  issues: { path: string; reason: string }[];
}
interface Report {
  deep: boolean;
  revision: number;
  completed: number;
  files: number;
  rows: Examined[];
}
defineEmits<{ close: [] }>();
const verifying = ref(false);
const report = ref<Report>(),
  busy = ref(false),
  error = ref(''),
  onlyProblems = ref(false),
  q = ref(''),
  page = ref(1);
const per = 6;
const problems = computed(() => report.value?.rows.filter((r) => r.issues.length) || []);
const stale = computed(() => !!report.value && report.value.revision !== ui.revision);
const filtered = computed(() => {
  const text = q.value.trim().toLocaleLowerCase();
  return (onlyProblems.value ? problems.value : report.value?.rows || []).filter(
    (r) =>
      !text ||
      [r.name, r.id, ...r.issues.map((issue) => issue.path)]
        .join(' ')
        .toLocaleLowerCase()
        .includes(text),
  );
});
const visible = computed(() => filtered.value.slice((page.value - 1) * per, page.value * per));
const total = computed(() => report.value?.rows.reduce((sum, row) => sum + row.bytes, 0) || 0);
const verified = computed(() => report.value?.rows.reduce((sum, r) => sum + r.verified, 0) || 0);
const untracked = computed(() => report.value?.rows.reduce((sum, r) => sum + r.untracked, 0) || 0);
function exportList() {
  const table: unknown[][] = [
    [
      tr('任务名称'),
      tr('类型'),
      tr('导入时间'),
      tr('工作区相对目录'),
      tr('应有文件数'),
      tr('通过检查的字节数'),
      tr('通过 SHA-256 的文件数'),
      tr('无历史摘要的文件数'),
      tr('异常文件'),
      tr('检查结果'),
    ],
  ];
  for (const row of filtered.value) {
    const common = [
      row.name,
      types[row.kind],
      date(row.created, true),
      'jobs/' + row.id + '/',
      row.files,
      row.bytes,
      report.value?.deep ? row.verified : tr('未核对'),
      report.value?.deep ? row.untracked : tr('未核对'),
    ];
    if (!row.issues.length) table.push([...common, '', tr('未见异常')]);
    else for (const issue of row.issues) table.push([...common, issue.path, systemText(issue.reason)]);
  }
  downloadCsv(tr('工作区媒体检查-{0}', report.value?.completed), table);
}
async function examine(verify = false) {
  if (busy.value) return;
  busy.value = true;
  verifying.value = verify;
  error.value = '';
  try {
    report.value = await api<Report>('storage/audit' + (verify ? '?verify=1' : ''));
    page.value = 1;
    if (!problems.value.length) onlyProblems.value = false;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    busy.value = false;
  }
}
watch([onlyProblems, q], () => {
  page.value = 1;
});
onMounted(() => examine());
</script>
<template>
  <section class="card audit-panel" :aria-label="tr('备份媒体检查')">
    <header class="row">
      <h2 class="row"><FileCheck2 />{{ tr('媒体检查') }}</h2>
      <span class="grow"></span>
      <button class="link" :disabled="busy" @click="examine()">
        <RefreshCw :class="{ spin: busy }" />{{ tr('重新检查') }}
      </button>
      <button :title="tr('关闭媒体检查')" class="icon" @click="$emit('close')"><X /></button>
    </header>
    <div v-if="busy" class="empty audit-wait">
      <LoaderCircle class="spin" />{{
        verifying
          ? tr('正在读取文件并核对 SHA-256，大型视频可能需要较长时间…')
          : tr('正在核对备份需要的文件…')
      }}
    </div>
    <div v-else-if="error" class="caution">{{ error }}</div>
    <template v-else-if="report">
      <div class="audit-summary">
        <div class="row">
          <strong :class="{ caution: problems.length }">{{
            problems.length
              ? tr('{0} 个任务存在异常', problems.length)
              : report.rows.length
                ? tr('未发现缺失或大小异常')
                : tr('还没有已结束的任务')
          }}</strong>
          <span>{{
            tr(
              '{0} 个任务 · 应有 {1} 个文件 · 检查通过 {2}',
              report.rows.length,
              report.files,
              bytes(total),
            )
          }}</span>
          <small>{{ date(report.completed, true) }}</small>
        </div>
        <small>{{
          tr('按备份范围检查源文件、预览、轨迹和裁图，异常任务优先。快速检查核对文件状态和源文件大小。')
        }}</small>
        <div class="row audit-verify" v-if="report.files">
          <button class="button button--outline" @click="examine(true)">
            <FileCheck2 />{{ report.deep ? tr('再次核对内容') : tr('核对文件内容') }}
          </button>
          <small v-if="report.deep" class="audit-digests"
            >{{ tr('SHA-256 通过 {0} 个文件 · {1} 个无历史摘要', verified, untracked)
            }}<span v-if="untracked">{{ tr('，仅检查文件信息') }}</span></small
          >
          <small v-else>{{ tr('逐文件读取并对比 SHA-256。旧任务可能没有摘要。') }}</small>
        </div>
        <small v-if="stale" class="caution">{{ tr('工作区已更新，请重新检查。') }}</small>
        <small v-if="problems.length" class="caution">{{
          tr('请先保留数据目录副本，再核对原素材或可信备份。下方路径相对于工作区目录。')
        }}</small>
      </div>
      <div class="row audit-tools" v-if="report.rows.length">
        <SearchField
          :aria-label="tr('搜索检查结果')"
          :placeholder="tr('搜索任务、编号、异常文件')"
          v-model="q"
        />
        <label class="row"><input type="checkbox" v-model="onlyProblems" />{{ tr('仅异常任务') }}</label>
        <button class="button button--outline" :disabled="!filtered.length" @click="exportList">
          <Download />{{ tr('导出检查 CSV') }}
        </button>
      </div>
      <div v-if="!filtered.length && report.rows.length" class="empty audit-wait">
        {{ tr('没有符合筛选条件的任务') }}
      </div>
      <article class="audit-entry" v-for="row in visible" :key="row.id">
        <div class="audit-name">
          <strong class="ellipsis" :title="row.name">{{ row.name }}</strong>
          <button
            class="link mono"
            :title="tr('复制相对目录 jobs/{0}', row.id)"
            @click="copy('jobs/' + row.id + '/')"
          >
            <span class="ellipsis">jobs/{{ row.id }}/</span><Copy />
          </button>
        </div>
        <span
          >{{ tr('{0} · {1} 个文件', types[row.kind], row.files)
          }}<small v-if="report.deep">{{
            tr('已核验 {0} · 无摘要 {1}', row.verified, row.untracked)
          }}</small></span
        >
        <b>{{ bytes(row.bytes) }}</b>
        <span class="tag" :class="row.issues.length ? 'failed' : 'done'">{{
          row.issues.length ? tr('{0} 项异常', row.issues.length) : tr('未见异常')
        }}</span>
        <button class="link" @click="openJob(row.id)" :disabled="!ui.jobs.some((t) => t.id === row.id)">
          {{ tr('查看任务') }}<ArrowUpRight />
        </button>
        <details v-if="row.issues.length" open>
          <summary>{{ tr('异常文件') }}</summary>
          <div v-for="issue in row.issues" :key="issue.path">
            <code>{{ issue.path }}</code><span>{{ systemText(issue.reason) }}</span>
          </div>
        </details>
      </article>
      <Pager v-if="filtered.length" v-model="page" :total="filtered.length" :size="per" />
    </template>
  </section>
</template>
