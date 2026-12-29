<script setup lang="ts">
import { sampleTitle, tr } from '../lib/i18n';

import { computed, watch, ref } from 'vue';
import { Pause, Play, ListOrdered, ChevronsUp, LoaderCircle, ChevronRight } from '@lucide/vue';
import { ui, schedule, navigate, openJob, openDemo } from '../lib/workspace';
import { duration } from '../lib/api';
const desk = computed(() => ui.page !== 'queue');
const current = computed(() => ui.schedule.active.find((v) => v.state !== 'queued'));
const waiting = computed(() => ui.schedule.active.filter((v) => v.state === 'queued'));
const next = computed(() => waiting.value[0]);
const status = computed(() => {
  if (ui.schedule.paused) return ui.schedule.held || !current.value ? tr('队列已暂停') : tr('正在暂停');
  if (current.value) return current.value.state === 'cancelling' ? tr('正在取消') : tr('正在识别');
  return waiting.value.length ? tr('等待处理') : tr('队列空闲');
});
const show = computed(() => current.value || next.value);
const task = computed(() => ui.jobs.find((j) => j.id === show.value?.id));
const name = computed(
  () =>
    sampleTitle(task.value) ||
    tr(ui.system?.examples.find((e) => e.id === show.value?.sample)?.name || '任务'),
);
const rate = ref(0);
let samples: { at: number; n: number }[] = [];
watch(
  () => [current.value?.id, current.value?.processed, ui.schedule.paused] as const,
  ([id, n, paused], prev) => {
    if (!id || paused || id !== prev?.[0] || n == null || n < (prev?.[1] || 0)) {
      samples = [];
      rate.value = 0;
    }
    if (!id || paused || n == null || task.value?.kind !== 'video' || samples.at(-1)?.n === n) return;
    const at = performance.now();
    samples.push({ at, n });
    if (samples.length > 12) samples.shift();
    const start = samples[0];
    if (at - start.at > 1200) rate.value = ((n - start.n) * 1000) / (at - start.at);
  },
);
function open() {
  if (show.value?.sample) openDemo(show.value.sample);
  else if (task.value) openJob(task.value);
}
</script>
<template>
  <section
    class="queue-control"
    :class="{ held: ui.schedule.paused, compact: desk, idle: !show && !ui.schedule.paused }"
    :aria-label="tr('识别队列')"
  >
    <span class="queue-dot"
      ><Pause v-if="ui.schedule.paused" /><LoaderCircle v-else-if="current" class="spin" /><ListOrdered
        v-else
    /></span>
    <div>
      <div class="row queue-head">
        <strong>{{ status }}</strong>
        <small v-if="show || ui.schedule.paused">{{ tr('{0} 项等待', waiting.length) }}</small>
        <small v-else>{{ tr('已完成 {0} 项', ui.jobs.filter((j) => j.state === 'done').length) }}</small>
        <button v-if="show && !desk" @click="open" :title="name">
          <span class="ellipsis">{{ name }}</span><ChevronRight />
        </button>
      </div>
      <small v-if="ui.schedule.paused">{{
        tr('仍可添加任务。继续后从当前进度处理，重启服务会从头识别未完成任务。')
      }}</small>
      <div v-else-if="current?.total && task?.kind === 'video'" class="queue-progress row">
        <progress :value="current.processed" :max="current.total"></progress>
        <small>{{ tr('{0} / {1} 帧', current.processed, current.total) }}</small>
        <small v-if="rate > 0 && current.total > current.processed">{{
          tr(
            '{0} 帧/秒 · 本段约余 {1}',
            rate.toFixed(1),
            duration(Math.ceil((1000 * (current.total - current.processed)) / rate)),
          )
        }}</small>
      </div>
      <small v-else-if="!desk && waiting.length"
        ><ChevronsUp /> {{ tr('优先处理会将等待中的任务移到队首，当前任务继续。') }}</small
      >
    </div>
    <button v-if="desk" class="link" @click="navigate('queue')">{{ tr('任务中心') }}</button>
    <button
      class="button"
      :class="ui.schedule.paused ? 'button--primary' : 'button--outline'"
      :disabled="ui.scheduling || !ui.online"
      @click="schedule({ paused: !ui.schedule.paused })"
    >
      <Play v-if="ui.schedule.paused" /><Pause v-else />{{
        ui.schedule.paused ? tr('继续队列') : tr('暂停队列')
      }}
    </button>
  </section>
</template>
