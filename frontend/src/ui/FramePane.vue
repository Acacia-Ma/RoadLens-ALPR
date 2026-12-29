<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, ref, watch, onBeforeUnmount } from 'vue';
import { ImageDown, ScanLine, LoaderCircle, StepBack, StepForward, RotateCcw } from '@lucide/vue';
import { ui, openJob, refresh, poll, notify, warn } from '../lib/workspace';
import { api, PRODUCT, stamp } from '../lib/api';
import type { Task } from '../lib/types';
const props = defineProps<{ task: Task }>();
const total = props.task.frames!;
const first = ui.snapshotFrame + 1;
const position = ref<number | ''>(first);
const index = computed(() => Number(position.value) - 1);
const valid = computed(
  () => Number.isSafeInteger(index.value) && index.value >= 0 && index.value < total,
);
const preview = ref(-1),
  loaded = ref(false),
  failed = ref(false),
  busy = ref(false);
const enhanced = ref(false),
  confidence = ref(Math.round(props.task.threshold * 100));
const url = computed(() => '/api/jobs/' + props.task.id + '/frames/' + preview.value + '.jpg');
const ready = computed(
  () => valid.value && loaded.value && preview.value === index.value && !failed.value && !busy.value,
);
let timer = 0;
watch(
  index,
  (n) => {
    window.clearTimeout(timer);
    failed.value = false;
    loaded.value = false;
    preview.value = -1;
    if (valid.value) timer = window.setTimeout(() => (preview.value = n), 115);
  },
  { immediate: true },
);
onBeforeUnmount(() => window.clearTimeout(timer));
async function save() {
  if (!ready.value) return;
  busy.value = true;
  try {
    const job = await api<Task>('jobs/' + props.task.id + '/frames', {
      frame: index.value,
      threshold: confidence.value / 100,
      enhanced: enhanced.value,
    });
    if (ui.dialog === 'frame' && ui.target?.id === props.task.id) openJob(job);
    notify(tr('第 {0} 帧已加入图片任务', position.value));
    await refresh();
    void poll();
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="extracted">
    <img
      v-if="preview >= 0"
      :key="preview"
      :src="url"
      :alt="tr('未遮挡的视频画面')"
      @load="loaded = true"
      @error="failed = true"
    />
    <small v-if="!valid">{{ tr('帧号范围为 1 至 {0}', total) }}</small>
    <small v-else-if="failed">{{ tr('该帧未能读取，请尝试相邻帧。') }}</small>
    <LoaderCircle v-else-if="!loaded" class="spin" />
    <span v-if="ready">{{ stamp(index / task.fps!, true) }}</span>
  </div>
  <div class="row frame-choice">
    <button
      class="icon"
      :title="tr('向前一帧')"
      :disabled="!valid || index <= 0 || busy"
      @click="position = index"
    >
      <StepBack />
    </button>
    <label class="row"
      >{{ tr('第') }}
      <input
        class="input"
        type="number"
        :aria-label="tr('截取帧号')"
        v-model.number="position"
        min="1"
        :max="total"
        step="1"
        :disabled="busy"
      />
      {{ tr('/ {0} 帧', total) }}</label
    >
    <button
      class="icon"
      :title="tr('向后一帧')"
      :disabled="!valid || index >= total - 1 || busy"
      @click="position = index + 2"
    >
      <StepForward />
    </button>
    <input
      type="range"
      min="1"
      :max="total"
      step="1"
      :aria-label="tr('截帧进度')"
      v-model.number="position"
      :disabled="busy"
    />
    <button
      class="icon"
      :title="tr('回到打开时的帧')"
      :disabled="position === first || busy"
      @click="position = first"
    >
      <RotateCcw />
    </button>
  </div>
  <div class="row frame-options">
    <label class="row"
      >{{ tr('检测阈值') }}
      <input
        type="range"
        min="5"
        max="95"
        step="5"
        v-model.number="confidence"
        :disabled="busy"
      /><strong>{{ confidence }}%</strong></label
    >
    <label class="row"
      ><input type="checkbox" v-model="enhanced" :disabled="busy" />{{ tr('小车牌增强') }}</label
    >
  </div>
  <small>{{
    tr('截帧保留未遮挡画面，可独立框选和导出标注。原视频计数不变。补全点位、方向和时间后才计入通行。')
  }}</small>
  <footer>
    <a
      class="button button--outline"
      v-if="ready"
      :href="url"
      :download="PRODUCT + '-' + task.id.slice(0, 8) + '-' + position + '.jpg'"
      ><ImageDown />{{ tr('下载 JPG') }}</a
    >
    <button class="button button--primary" :disabled="!ready" @click="save">
      <LoaderCircle class="spin" v-if="busy" /><ScanLine v-else />{{ tr('另存并识别') }}
    </button>
  </footer>
</template>
