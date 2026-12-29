<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ref } from 'vue';
import { Check, LoaderCircle } from '@lucide/vue';
import { api } from '../lib/api';
import { ui, closeDialog, refresh, notify, warn } from '../lib/workspace';
import { blankCapture } from '../lib/traffic';
import type { Task } from '../lib/types';
import CaptureFields from './CaptureFields.vue';
const tasks = [...ui.scope];
const many = tasks.length > 1;
const values = ref({ ...blankCapture(), ...(!many ? tasks[0].context : {}) });
const retain = ref(many);
const saving = ref(false);
async function save() {
  saving.value = true;
  try {
    const changes = tasks.map((t) => ({
      ...values.value,
      id: t.id,
      version: t.context?.version || 0,
      captured: retain.value ? (t.context?.captured ?? null) : values.value.captured,
      timeSource:
        retain.value || t.context?.captured === values.value.captured
          ? t.context?.timeSource
          : values.value.captured == null
            ? undefined
            : 'manual',
    }));
    await api('context', { changes });
    const id = ui.current?.id;
    await refresh();
    if (id && tasks.some((t) => t.id === id)) {
      const result = await api<Task>('jobs/' + id);
      if (ui.current?.id === id) ui.current = result;
    }
    if (ui.dialog === 'capture') closeDialog();
    notify(tr('已更新 {0} 个任务的通行信息', tasks.length));
  } catch (e) {
    warn(e);
  } finally {
    saving.value = false;
  }
}
</script>
<template>
  <strong class="ellipsis">{{
    many ? tr('统一设置 {0} 个任务的点位和方向', tasks.length) : tasks[0].name
  }}</strong>
  <label v-if="many" class="row"
    ><input v-model="retain" type="checkbox" />{{ tr('保留各任务原有拍摄时间') }}</label
  >
  <small v-if="tasks.some((t) => t.frameSource)" class="caution">{{
    tr('视频截帧在补齐点位、方向和拍摄时间后，会单独计为通行记录。请核对原视频是否已有相同记录。')
  }}</small>
  <small v-if="!many && tasks[0].plates.length > 1">{{
    tr('通行信息会应用于这份素材中的全部 {0} 项车牌。', tasks[0].plates.length)
  }}</small>
  <CaptureFields v-model="values" :hide-time="retain" />
  <small>{{
    tr(
      '进出配对需要同一车牌、同一地点、入口和出口方向及拍摄时间。视频以拍摄时间为起点，加上车牌第一次出现的时间偏移。',
    )
  }}</small>
  <footer>
    <button class="button button--outline" @click="closeDialog">{{ tr('取消') }}</button>
    <button class="button button--primary" :disabled="saving" @click="save">
      <LoaderCircle v-if="saving" class="spin" /><Check v-else />{{ tr('保存通行信息') }}
    </button>
  </footer>
</template>
