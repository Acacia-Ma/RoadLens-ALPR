<script setup lang="ts">
import { tr } from '../lib/i18n';

defineProps<{ id: string; label?: string }>();
const value = defineModel<number>({ required: true });
const min = 5,
  max = 95;
</script>
<template>
  <div class="threshold">
    <div class="row">
      <label :for="id">{{ label || tr('检测阈值') }}</label><strong>{{ value }}%</strong>
    </div>
    <input
      :id="id"
      v-model.number="value"
      type="range"
      :min="min"
      :max="max"
      step="1"
      :aria-valuetext="value + '%'"
      :style="{ '--level': ((value - min) / (max - min)) * 100 + '%' }"
    />
    <slot />
  </div>
</template>
