<script setup lang="ts">
import { tr } from '../lib/i18n';

import type { Plate } from '../lib/types';
import { crop, decision, plateColors, percent } from '../lib/api';
defineProps<{ plate: Plate }>();
</script>
<template>
  <div class="plate-info row">
    <slot name="crop" :src="crop(plate)"
      ><img class="crop" :src="crop(plate)" :alt="tr('透视校正后的车牌')"
    /></slot>
    <span class="row color-dot"
      ><i :style="{ background: plateColors[plate.color] }"></i>{{ tr(plate.color) }}</span
    >
    <span class="plate-layout">{{ tr(plate.layout) }}</span>
    <span v-if="plate.decision && plate.decision !== 'pending'" class="tag" :class="plate.decision">{{
      decision[plate.decision]
    }}</span>
  </div>
  <div class="score-line">
    <span class="conf-row" v-if="plate.score != null" :style="{ '--score': percent(plate.score) }">
      {{ tr('检测分数') }} <strong>{{ percent(plate.score) }}</strong>
    </span>
    <slot v-else name="area" />
    <slot name="recognition" />
  </div>
  <slot />
</template>
