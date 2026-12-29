<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed } from 'vue';
import { displayNumber } from '../lib/api';
import type { Frame, Mode, Plate } from '../lib/types';
const props = defineProps<{
  width: number;
  height: number;
  plates: Plate[];
  locations?: Frame;
  mode: Mode;
  selected: number;
  hovered?: number;
}>();
const emit = defineEmits<{ pick: [idx: number]; highlight: [idx: number] }>();
const marks = computed(() => {
  if (props.mode === 'original' || !props.width || !props.height) return [];
  const mask = props.mode === 'redacted';
  const boxes =
    props.locations ??
    props.plates.map((p) => [p.idx, ...((mask && p.maskBox) || p.box!)] as Frame[number]);
  return boxes.flatMap(([idx, x, y, r, b]) => {
    const plate = props.plates[idx];
    if (!plate || (!mask && plate.decision === 'ignored')) return [];
    const px = mask ? Math.max(5, Math.round((r - x) * 0.15)) : 0;
    const py = mask ? Math.max(5, Math.round((b - y) * 0.35)) : 0;
    const left = Math.max(0, x - px),
      top = Math.max(0, y - py);
    const style = {
      left: (left / props.width) * 100 + '%',
      top: (top / props.height) * 100 + '%',
      width: ((Math.min(props.width, r + px) - left) / props.width) * 100 + '%',
      height: ((Math.min(props.height, b + py) - top) / props.height) * 100 + '%',
    };
    return [{ style, plate, idx, below: y / props.height < 0.16, flip: x / props.width > 0.7 }];
  });
});
</script>
<template>
  <div class="marks" :class="{ mask: mode === 'redacted' }">
    <button
      v-for="m in marks"
      :key="m.idx"
      class="mark"
      :style="m.style"
      :data-plate-color="mode === 'redacted' ? undefined : m.plate.color"
      @pointerenter="emit('highlight', m.idx)"
      @pointerleave="emit('highlight', -1)"
      :class="{
        chosen: selected === m.idx,
        highlight: hovered === m.idx,
        dim: selected >= 0 && selected !== m.idx && hovered !== m.idx,
        below: m.below,
        flip: m.flip,
      }"
      :aria-label="mode === 'redacted' ? tr('已遮挡') : displayNumber(m.plate.number)"
      :disabled="mode === 'redacted'"
      @click.stop="emit('pick', m.idx)"
    >
      <template v-if="mode !== 'redacted'">
        <span class="brackets"></span>
        <span class="badge"
          ><i>{{ String(m.idx + 1).padStart(2, '0') }}</i
          >{{ displayNumber(m.plate.number) }}</span
        >
      </template>
    </button>
  </div>
</template>
