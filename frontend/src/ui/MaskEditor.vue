<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ref } from 'vue';
import { useMasks } from '../lib/useMasks';
import { SquareDashed, Undo2 } from '@lucide/vue';
import type { Box, Frame, Task } from '../lib/types';
import { api, asset, stamp } from '../lib/api';
import { warn } from '../lib/workspace';
import Marks from './Marks.vue';
const props = defineProps<{ task: Task; disabled: boolean }>();
const regions = defineModel<Box[]>({ required: true });
const opened = ref(false);
const video = ref<HTMLVideoElement>();
const frame = ref(0);
const timeline = ref<Frame[]>();
const w = props.task.width!,
  h = props.task.height!;
const clip = props.task.kind === 'video';
const { all, down, move, finish, clear } = useMasks(regions, w, h, () => props.disabled);
async function toggle() {
  opened.value = !opened.value;
  clear();
  frame.value = 0;
  if (opened.value && clip && !timeline.value) {
    try {
      timeline.value = await api<Frame[]>('jobs/' + props.task.id + '/assets/timeline.json');
    } catch (e) {
      opened.value = false;
      warn(e);
    }
  }
}
function change(e: Event) {
  frame.value = Number((e.target as HTMLInputElement).value);
  if (video.value) video.value.currentTime = (frame.value + 0.15) / props.task.fps!;
}
</script>
<template>
  <section class="region-tool">
    <div class="row">
      <button class="link" :disabled="disabled" @click="toggle">
        <SquareDashed />{{ opened ? tr('收起画面') : tr('预览并补充遮挡') }} ({{ regions.length }})
      </button>
      <button
        class="link"
        :disabled="!regions.length || disabled"
        @click="regions = regions.slice(0, -1)"
      >
        <Undo2 />{{ tr('撤销') }}
      </button>
    </div>
    <template v-if="opened">
      <small>{{
        tr('在画面上拖动以添加矩形。{0}', clip ? tr('所画区域将固定遮挡整段视频。') : '')
      }}</small>
      <div
        class="draw-area"
        :style="{ aspectRatio: w + '/' + h, width: 'min(100%, ' + (46 * w) / h + 'vh)' }"
        @pointerdown.prevent="down"
        @pointermove="move"
        @pointerup="finish"
        @pointercancel="clear"
      >
        <video
          v-if="clip"
          ref="video"
          :src="asset(task, 'view.mp4')"
          preload="auto"
          playsinline
          muted
        ></video>
        <img v-else :alt="tr('遮挡预览')" draggable="false" :src="asset(task, 'view.jpg')" />
        <Marks
          :width="w"
          :height="h"
          :plates="task.plates"
          :locations="clip ? timeline?.[frame] || [] : undefined"
          mode="redacted"
          :selected="-1"
        />
        <i
          v-for="([x, y, r, b], index) in all"
          :key="index"
          :style="{
            left: (x / w) * 100 + '%',
            top: (y / h) * 100 + '%',
            width: ((r - x) / w) * 100 + '%',
            height: ((b - y) / h) * 100 + '%',
          }"
        ></i>
      </div>
      <div v-if="clip" class="row">
        <input
          :aria-label="tr('预览视频帧')"
          type="range"
          min="0"
          :max="task.frames! - 1"
          :value="frame"
          @input="change"
        />
        <small class="mono">{{ stamp(frame / task.fps!, true) }}</small>
      </div>
    </template>
  </section>
</template>
