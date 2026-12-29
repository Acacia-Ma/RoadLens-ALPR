<script setup lang="ts">
import { tr, systemText } from '../lib/i18n';

import { computed } from 'vue';
import { Archive, Download, X, LoaderCircle } from '@lucide/vue';
import { api, bytes, downloadCsv } from '../lib/api';
import { ui, poll, warn } from '../lib/workspace';
const task = computed(() => ui.bundle);
const busy = computed(() => task.value?.state === 'running' || task.value?.state === 'cancelling');
const downloading = () => window.setTimeout(poll, 600);
async function cancel() {
  if (!task.value) return;
  try {
    await api('bundles/' + task.value.id + '/cancel', {});
    void poll();
  } catch (e) {
    warn(e);
  }
}
</script>
<template>
  <aside role="status" class="bundle-status card" v-if="task">
    <div class="row">
      <LoaderCircle v-if="busy" class="spin" /><Archive v-else />
      <strong class="grow"
        >{{
          task.mode === 'backup'
            ? tr('备份 · ')
            : task.mode.startsWith('clips-')
              ? tr('{0} 个片段 · ', task.count)
              : ''
        }}{{
          task.state === 'failed'
            ? tr('导出失败')
            : task.state === 'cancelling'
              ? tr('正在取消')
              : busy
                ? tr('正在打包 · {0}', task.progress) + '%'
                : tr('导出完成 · {0}', bytes(task.size ?? 0))
        }}</strong
      >
      <button
        class="icon"
        :disabled="task.state === 'cancelling'"
        :title="busy ? tr('取消打包') : tr('关闭并清除导出文件')"
        @click="cancel"
      >
        <X />
      </button>
    </div>
    <progress v-if="busy" max="100" :value="task.progress"></progress>
    <template v-if="task.dataset">
      <small>{{
        tr(
          '训练 {0} 张 · 验证 {1} 张 · {2} 条标注',
          task.dataset.train,
          task.dataset.val,
          task.dataset.plates,
        )
      }}</small>
      <small v-if="!task.dataset.val">{{ tr('只有一组图片，需补充独立验证样本。') }}</small>
      <small v-if="task.dataset.duplicates">{{
        tr('含 {0} 张重复画面，训练前请检查。', task.dataset.duplicates)
      }}</small>
    </template>
    <small v-if="task.error">{{ systemText(task.error) }}</small>
    <button
      v-if="task.state === 'done' && ui.clipIndex?.id === task.id"
      class="link"
      @click="downloadCsv(tr('片段对照'), ui.clipIndex.rows)"
    >
      {{ tr('另存对照 CSV（含车牌和文件名）') }}
    </button>
    <div class="row" v-if="task.state === 'done'">
      <small class="grow">{{ tr('30 分钟内可下载一次') }}</small>
      <a
        class="button button--primary"
        :href="'/api/bundles/' + task.id + '/download'"
        download
        @click="downloading"
        ><Download />{{ tr('下载 ZIP') }}</a
      >
    </div>
  </aside>
</template>
