<script setup lang="ts">
import { sampleTitle, tr } from '../lib/i18n';

import { ref } from 'vue';
import { Download, LoaderCircle, ScanLine, Shield, FileSpreadsheet, FileJson } from '@lucide/vue';
import { api, csv, entries, render, saveBlob } from '../lib/api';
import { ui, closeDialog, notify, warn } from '../lib/workspace';
import MaskEditor from './MaskEditor.vue';
import type { Box, Task } from '../lib/types';
const props = defineProps<{ task: Task }>();
const option = ref(ui.mode === 'redacted' ? 'redacted' : 'annotated');
const regions = ref<Box[]>([]);
const busy = ref(false);
const kind = props.task.kind === 'video' ? tr('视频') : tr('图片');
const options = [
  ['annotated', ScanLine, tr('标注{0}', kind), tr('绘制当前号码，跳过已忽略项')],
  ['redacted', Shield, tr('遮挡{0}', kind), tr('用实色盖住检测区域，包含已忽略项')],
  ['csv', FileSpreadsheet, tr('CSV 表格'), tr('包含原始号码、复核状态与识别分数')],
  ['json', FileJson, tr('JSON 详情'), tr('包含关键点、逐字分数与复核历史')],
] as const;
async function download() {
  const target = props.task;
  if (busy.value) return;
  busy.value = true;
  try {
    const job = await api<Task>('jobs/' + target.id);
    if (option.value === 'csv') csv(entries([job]));
    else if (option.value === 'json')
      saveBlob(
        new Blob([JSON.stringify(job, null, 2)], { type: 'application/json' }),
        job.id.slice(0, 8) + '.json',
      );
    else
      await render(
        job,
        option.value === 'redacted' ? 'redacted' : 'annotated',
        option.value === 'redacted' ? regions.value : [],
      );
    if (ui.dialog === 'export' && ui.target === target) closeDialog();
    notify(tr('已生成导出文件'));
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <p class="ellipsis">{{ sampleTitle(task) }}</p>
  <div class="export-options">
    <label
      v-for="[value, icon, title, desc] in options"
      :key="value"
      :class="{ selected: option === value }"
    >
      <component :is="icon" /><span
        >{{ title }}<small>{{ desc }}</small></span
      ><input type="radio" name="export" v-model="option" :value="value" :disabled="busy" />
    </label>
  </div>
  <template v-if="option === 'redacted'">
    <MaskEditor :task="task" v-model="regions" :disabled="busy" />
    <small class="caution">{{ tr('请检查是否漏检。补画的区域仅作用于此次导出。') }}</small>
  </template>
  <small v-if="task.kind === 'video' && ['redacted', 'annotated'].includes(option)">{{
    tr('{0}导出为无声 H.264 MP4，生成期间请勿关闭页面。', task.segment ? tr('只导出已识别的选段。') : '')
  }}</small>
  <footer>
    <button class="button button--outline" @click="closeDialog">
      {{ busy ? tr('后台生成') : tr('取消') }}</button><button
      class="button button--primary"
      :disabled="busy"
      @click="download"
    >
      <LoaderCircle v-if="busy" class="spin" /><Download v-else />{{
        busy ? tr('正在生成') : tr('下载文件')
      }}
    </button>
  </footer>
</template>
