<script setup lang="ts">
import { tr, systemText, sampleTitle } from '../lib/i18n';

import { computed, onActivated, onBeforeUnmount, ref, shallowRef } from 'vue';
import { LoaderCircle, TriangleAlert, RotateCcw, Bookmark, ArrowLeft } from '@lucide/vue';
import { api, pending } from '../lib/api';
import { ui, warn, saveTask, notify } from '../lib/workspace';
import {
  borrowed,
  sourceVersion,
  signature,
  type Analysis,
  type ProgressMessage,
  type FlowIssue,
  type Rule,
} from '../lib/flow';
import { freshZone } from '../lib/zones';
import type { Task } from '../lib/types';
import FlowSetup from '../ui/FlowSetup.vue';
import FlowResults from '../ui/FlowResults.vue';

const videos = computed(() =>
  ui.jobs.filter((t) => t.kind === 'video' && t.state === 'done' && !t.sample),
);
const selected = ref<string[]>([]);
const results = shallowRef<Analysis[]>([]),
  issues = shallowRef<FlowIssue[]>([]);
const example = shallowRef<Task>(),
  saving = ref(false);
const title = ref(''),
  error = ref(''),
  finished = ref(0),
  count = ref(0);
const started = ref(false);
const rule = shallowRef<Rule>({});
// Localize only the built-in example, outside the worker. A language change
// must not restart analysis, alter user zones or invalidate checked events.
const displayed = computed(() => {
  if (!rule.value.demo) return results.value;
  const center = tr('中央区域');
  return results.value.map((row) => ({
    ...row,
    name: example.value ? sampleTitle(example.value) : row.name,
    zones: row.zones.map((z) => ({ ...z, name: center })),
    events: row.events.map((e) => (e.kind === 'zone' ? { ...e, label: center, filterKey: e.label } : e)),
  }));
});
const jobs = computed(() => {
  const map = new Map(videos.value.map((t) => [t.id, t]));
  if (example.value && !map.has(example.value.id)) map.set(example.value.id, example.value);
  return map;
});
const staleSource = computed(() => {
  const source = rule.value.source;
  if (!source) return false;
  const t = jobs.value.get(source.id);
  return !t || sourceVersion(t) !== source.version;
});
const stale = computed(
  () =>
    staleSource.value ||
    results.value.some((r) => {
      const job = jobs.value.get(r.id);
      return !job || signature(job) !== r.signature;
    }),
);
let worker: Worker | undefined;
let ticket = 0;
function stop() {
  ticket++;
  worker?.terminate();
  worker = undefined;
  started.value = false;
}
function reset() {
  stop();
  error.value = '';
  example.value = undefined;
  results.value = [];
  issues.value = [];
  selected.value = selected.value.filter((id) => jobs.value.has(id));
  window.scrollTo({ top: 0 });
}
onBeforeUnmount(stop);
onActivated(() => {
  if (ui.flowSelection) {
    reset();
    selected.value = ui.flowSelection;
    ui.flowSelection = null;
  }
});
function compute(list: Task[], config: Rule) {
  stop();
  started.value = true;
  title.value = '读取视频轨迹';
  finished.value = 0;
  count.value = list.length;
  results.value = [];
  issues.value = [];
  error.value = '';
  const snapshot = JSON.parse(JSON.stringify(config));
  rule.value = snapshot;
  const output: Analysis[] = [],
    failures: FlowIssue[] = [];
  const onError = () => {
    stop();
    error.value = tr('分析进程中断，请刷新页面后重试。');
  };
  try {
    worker = new Worker(new URL('../lib/flow.worker.ts', import.meta.url), { type: 'module' });
    const current = ticket;
    worker.onerror = onError;
    worker.onmessageerror = onError;
    worker.onmessage = ({ data }: MessageEvent<ProgressMessage>) => {
      if (current !== ticket) return;
      if ('result' in data) output.push(data.result);
      else failures.push(data.issue);
      finished.value++;
      if (finished.value === list.length) {
        results.value = output;
        issues.value = failures;
        stop();
      }
    };
    worker.postMessage({ jobs: list.map(({ id, name }) => ({ id, name })), rule: snapshot });
  } catch {
    onError();
  }
}
function run(list: Task[], config: Rule) {
  if (!list.length || list.length > 100) return;
  reset();
  compute(list, config);
}
async function demo() {
  reset();
  const current = ticket;
  count.value = 0;
  finished.value = 0;
  started.value = true;
  title.value = '正在识别示例视频';
  try {
    let task = await api<Task>('examples/clip', {});
    while (current === ticket && pending(task)) {
      title.value = task.state === 'queued' ? '示例视频排队中' : '正在识别示例视频';
      finished.value = task.processed;
      count.value = task.total;
      await new Promise((resolve) => setTimeout(resolve, 600));
      if (current !== ticket) return;
      task = await api<Task>('jobs/' + task.id);
    }
    if (current !== ticket) return;
    if (task.state !== 'done') throw Error(systemText(task.error || '示例识别未完成'));
    example.value = task;
    const zone = freshZone(0, []);
    zone.name = '中央区域';
    compute([task], { zones: [zone], demo: true });
  } catch (e) {
    if (current !== ticket) return;
    stop();
    error.value = (e as Error).message;
  }
}
async function keep() {
  const t = example.value;
  if (!t || saving.value) return;
  saving.value = true;
  try {
    const saved = await saveTask(t);
    if (t === example.value) {
      selected.value = [saved.id];
      example.value = undefined;
    }
    notify(tr('示例已保存到任务中心'));
  } catch (e) {
    warn(e);
  } finally {
    saving.value = false;
  }
}
function again() {
  if (example.value) return demo();
  const tasks = selected.value.map((id) => jobs.value.get(id)).filter((t): t is Task => !!t);
  if (tasks.length !== selected.value.length || !tasks.length) {
    reset();
    warn(tr('部分视频已移除，请重新选择范围'));
    return;
  }
  if (staleSource.value) {
    const source = jobs.value.get(rule.value.source!.id);
    if (!source || (!source.counter && !source.zones?.items.length)) {
      reset();
      warn(tr('原规则已移除，请重新设置分析规则'));
      return;
    }
    run(tasks, borrowed(source));
  } else run(tasks, rule.value);
}
</script>
<template>
  <div class="flow-page">
    <div class="card empty flow-loading" v-if="started" role="status">
      <LoaderCircle class="spin" /><strong>{{ tr(title) }}</strong>
      <span v-if="count">{{ finished }} / {{ count }}</span>
      <progress :value="finished" :max="count" v-if="count"></progress>
      <button class="button button--outline" @click="reset">{{ tr('取消分析') }}</button>
    </div>
    <template v-else-if="results.length || issues.length">
      <div v-if="stale || !results.length" class="empty card">
        <TriangleAlert /><strong>{{
          stale ? tr('视频、复核记录或分析设置已更新') : tr('未能分析所选视频')
        }}</strong>
        <span v-if="stale">{{ tr('请重新分析，以使用当前数据。') }}</span>
        <span v-for="item in issues" :key="item.id"
          >{{ example ? sampleTitle(example) : item.name }} · {{ systemText(item.error) }}</span
        >
        <div class="row">
          <button class="button button--outline" @click="reset"><ArrowLeft />{{ tr('重新选择') }}</button
          ><button class="button button--primary" @click="again">
            <RotateCcw />{{ tr('重新分析') }}
          </button>
        </div>
      </div>
      <template v-else>
        <div v-if="example" class="flow-demo-bar card row">
          <span class="grow">{{
            tr('示例分析使用画面中线和临时中央区域。保存视频后可批量剪辑，临时规则不会写入任务。')
          }}</span>
          <button class="button button--outline" :disabled="saving" @click="keep">
            <Bookmark />{{ tr('保存示例') }}
          </button>
        </div>
        <FlowResults :rows="displayed" :tasks="jobs" :issues="issues" :demo="!!example" @reset="reset" />
      </template>
    </template>
    <div v-else-if="error" class="flow-notice" role="alert">{{ error }}</div>
    <div v-show="!started && !results.length && !issues.length">
      <FlowSetup v-model="selected" :videos="videos" @demo="demo" @run="run" />
    </div>
  </div>
</template>
