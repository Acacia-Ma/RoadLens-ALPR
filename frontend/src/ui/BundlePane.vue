<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ref } from 'vue';
import { FileText, ScanLine, Shield, Tags, Archive, LoaderCircle } from '@lucide/vue';
import { ui, closeDialog, poll, warn } from '../lib/workspace';
import { api, datasetReady } from '../lib/api';
import type { Bundle } from '../lib/types';
const mode = ref<Bundle['mode']>('report');
const options = [
  ['report', FileText, tr('复核报告'), tr('可打印的 HTML、CSV、JSON、缩略图和车牌裁图')],
  ['annotated', ScanLine, tr('标注图片与视频'), tr('使用当前号码，跳过已忽略项')],
  ['redacted', Shield, tr('遮挡图片与视频'), tr('只含遮挡后的媒体，使用编号命名，不含明细和原图')],
  ['dataset', Tags, tr('标注数据集'), tr('未遮挡图片、YOLO 四角标签、文字识别裁图和索引')],
] as const;
const jobs = [...ui.scope];
const busy = ref(false);
const ineligible = jobs.filter((j) => !datasetReady(j)).length;
const total = jobs
  .flatMap((j) => j.plates)
  .filter((p) => p.decision === 'confirmed' || p.decision === 'corrected').length;
async function start() {
  if (busy.value) return;
  busy.value = true;
  try {
    ui.bundle = await api<Bundle>('bundles', { ids: jobs.map((j) => j.id), mode: mode.value });
    if (ui.dialog === 'batch') closeDialog();
    void poll();
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <strong>{{ tr('批量导出 {0} 个已完成任务', jobs.length) }}</strong>
  <div class="export-options">
    <label
      v-for="[value, icon, title, desc] in options"
      :key="value"
      :class="{ selected: value === mode }"
    >
      <component :is="icon" /><span
        >{{ title }}<small>{{ desc }}</small></span
      >
      <input type="radio" :value="value" v-model="mode" />
    </label>
  </div>
  <small v-if="mode === 'redacted'" class="caution">{{
    tr('会遮挡全部检测框，包含已忽略项。批量导出不含单次下载时手画的区域，请检查漏检。')
  }}</small>
  <template v-if="mode === 'dataset'">
    <small v-if="ineligible" class="caution">{{
      tr(
        '有 {0} 个任务不满足要求。请在「可导标注」中选择已完成复核、至少保留一个车牌的图片或快照。',
        ineligible,
      )
    }}</small>
    <template v-else>
      <strong>{{ tr('共 {0} 条有效标注 · 忽略项已排除', total) }}</strong>
      <small>{{
        tr(
          '同号、相同图片或同一视频任务的截帧分在一起，约 20% 用于验证。只有一个关联组时仅导出训练样本。',
        )
      }}</small>
      <small class="caution">{{
        tr('包含未遮挡的完整画面和号码。请先确认没有漏标，已忽略项确实无需标注。')
      }}</small>
    </template>
  </template>
  <small v-else-if="mode !== 'report'">{{
    tr('视频将输出为无声 MP4。包内文件按所选任务在列表中的顺序编号。')
  }}</small>
  <small v-else>{{ tr('报告含可识别信息。解压后打开 report.html 查看或打印。') }}</small>
  <p v-if="ui.bundle">{{ tr('还有一份导出未处理。请先下载或关闭它。') }}</p>
  <p v-else-if="jobs.length > 100">{{ tr('一次最多处理 100 个任务，请分批勾选。') }}</p>
  <footer>
    <button class="button button--outline" @click="closeDialog">{{ tr('取消') }}</button>
    <button
      class="button button--primary"
      :disabled="busy || !!ui.bundle || jobs.length > 100 || (mode === 'dataset' && ineligible > 0)"
      @click="start"
    >
      <LoaderCircle v-if="busy" class="spin" /><Archive v-else />{{ tr('生成 ZIP') }}
    </button>
  </footer>
</template>
