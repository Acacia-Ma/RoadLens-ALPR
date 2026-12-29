<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, onMounted, onBeforeUnmount, ref, shallowRef } from 'vue';
import { LoaderCircle, RefreshCw } from '@lucide/vue';
import { api } from '../lib/api';
import type { Segment } from '../lib/types';
import { stamp, describeSpan } from '../lib/profiles';

type Overview = Segment & { rows: { image: string; index: number }[] };
const props = defineProps<{
  source: string;
  total: number;
  fps: number;
  current: number;
  selection: Segment | null;
  disabled: boolean;
}>();
defineEmits<{ jump: [index: number] }>();
const overview = shallowRef<Overview>();
const whole = shallowRef<Overview>();
const loading = ref(false),
  error = ref('');
const displayingWhole = computed(
  () => overview.value?.start === 0 && overview.value?.end === props.total,
);
const canZoom = computed(
  () =>
    props.selection &&
    (props.selection.start !== overview.value?.start || props.selection.end !== overview.value?.end),
);
let disposed = false;
function inside(index: number) {
  return !props.selection || (index >= props.selection.start && index < props.selection.end);
}
async function load(span: Segment | null) {
  if (loading.value || disposed) return;
  error.value = '';
  if (!span && whole.value) {
    overview.value = whole.value;
    return;
  }
  loading.value = true;
  try {
    const result = await api<Overview>(
      'previews/' + props.source + '/strip',
      span ?? { start: 0, end: props.total },
    );
    if (disposed) return;
    overview.value = result;
    if (!span) whole.value = result;
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}
onMounted(() => void load(null));
onBeforeUnmount(() => {
  disposed = true;
});
</script>
<template>
  <section class="studio-strip" :aria-label="tr('视频画面速览')" :aria-busy="loading">
    <div class="row">
      <small v-if="loading" role="status"><LoaderCircle class="spin" />{{ tr('正在抽取预览帧') }}</small>
      <small v-else-if="error" class="studio-error" role="alert">{{ error }}</small>
      <small v-else-if="overview">{{
        tr('{0} · 点击画面定位', displayingWhole ? tr('原片') : describeSpan(overview))
      }}</small>
      <button
        class="link"
        v-if="!loading && (!displayingWhole || error)"
        :disabled="disabled"
        @click="load(null)"
      >
        <RefreshCw v-if="error" />{{ error ? tr('重试全片') : tr('查看全片') }}
      </button>
      <button class="link" v-if="!loading && canZoom" :disabled="disabled" @click="load(selection)">
        {{ tr('查看所选范围') }}
      </button>
    </div>
    <div v-if="overview" class="strip-frames">
      <button
        v-for="row in overview.rows"
        :key="row.index"
        :disabled="disabled || loading"
        :aria-label="tr('定位到原片第 {0} 帧', row.index + 1)"
        :aria-pressed="row.index === current"
        :title="tr('第 {0} 帧 · {1}', row.index + 1, stamp(row.index, fps))"
        :class="{ outside: !inside(row.index) }"
        @click="$emit('jump', row.index)"
      >
        <img :src="row.image" alt="" draggable="false" />
        <span>{{ stamp(row.index, fps) }}</span>
      </button>
    </div>
  </section>
</template>
