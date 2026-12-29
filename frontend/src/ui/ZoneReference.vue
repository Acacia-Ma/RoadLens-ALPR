<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, ref } from 'vue';
import { CopyCheck, X } from '@lucide/vue';
import { asset, date } from '../lib/api';
import { colors } from '../lib/zones';
import type { Task, Zone } from '../lib/types';

const props = defineProps<{ sources: Task[]; target: Task }>();
const emit = defineEmits<{ apply: [zones: Zone[]]; cancel: [] }>();
const chosen = ref(props.sources[0]?.id);
const source = computed(() => props.sources.find((s) => s.id === chosen.value));
const items = computed(() => source.value?.zones?.items || []);
const differentRatio = computed(() => {
  const s = source.value,
    t = props.target;
  if (!s?.width || !s.height || !t.width || !t.height) return true;
  return Math.abs((s.width * t.height) / (s.height * t.width) - 1) > 0.01;
});
function apply() {
  if (!items.value.length) return;
  emit('apply', JSON.parse(JSON.stringify(items.value)));
}
</script>
<template>
  <section class="zone-reference" :aria-label="tr('套用其他视频的区域')">
    <div class="zone-ref-preview" v-if="source">
      <img :src="asset(source, 'thumb.jpg')" :alt="tr('来源视频区域预览')" />
      <svg viewBox="0 0 10000 10000" preserveAspectRatio="none" aria-hidden="true">
        <polygon
          v-for="(z, i) in items"
          :key="i"
          :points="z.points.map((p) => p.join(',')).join(' ')"
          :stroke="colors[i]"
          :fill="colors[i]"
          fill-opacity=".24"
          stroke-width="1.5"
          vector-effect="non-scaling-stroke"
        />
      </svg>
    </div>
    <div class="zone-ref-info">
      <div class="row">
        <select v-model="chosen" :aria-label="tr('选择区域来源视频')">
          <option v-for="s in sources" :value="s.id" :key="s.id">
            {{
              [
                s.context?.station,
                s.name,
                date(s.context?.captured ?? s.created, true),
                s.id.slice(0, 5),
              ]
                .filter(Boolean)
                .join(' · ')
            }}
          </option>
        </select>
        <button class="icon" :title="tr('取消套用')" @click="emit('cancel')"><X /></button>
      </div>
      <div class="zone-ref-regions">
        <span v-for="(item, i) in items" :key="i"
          ><i :style="{ background: colors[i] }"></i
          >{{ tr('{0} · {1} 秒', item.name, item.limit / 10) }}</span
        >
      </div>
      <div class="row">
        <small v-if="!source" class="caution">{{ tr('该来源已变更，请重新选择。') }}</small>
        <small v-else :class="{ caution: differentRatio }">{{
          tr(
            '{0}将按比例替换当前区域，请核对机位和边界。保存后生效。',
            differentRatio ? tr('画面比例不同。') : '',
          )
        }}</small>
        <button class="button button--outline" :disabled="!items.length" @click="apply">
          <CopyCheck />{{ tr('套用到本片') }}
        </button>
      </div>
    </div>
  </section>
</template>
