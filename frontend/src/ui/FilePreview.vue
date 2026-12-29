<script setup lang="ts">
import { ref, watch, onMounted, onBeforeUnmount } from 'vue';
import { FileImage, Film } from '@lucide/vue';
import { video } from '../lib/intake';

const props = defineProps<{ file: File; invalid: boolean }>();
const tile = ref<HTMLElement>();
const visible = ref(false);
const url = ref('');
let observer: IntersectionObserver | undefined;
onMounted(() => {
  if (!tile.value) return;
  if (typeof IntersectionObserver === 'undefined') {
    visible.value = true;
    return;
  }
  observer = new IntersectionObserver(
    ([entry]) => {
      visible.value = entry.isIntersecting;
    },
    { root: tile.value.closest('.intake-list'), rootMargin: '50px' },
  );
  observer.observe(tile.value);
});
onBeforeUnmount(() => observer?.disconnect());
watch(
  () => [props.file, props.invalid, visible.value] as const,
  ([file, invalid, show], _, clean) => {
    url.value = '';
    if (!show || invalid || video(file)) return;
    // Only visible, supported image files are decoded. The URL never leaves this tab.
    const src = URL.createObjectURL(file);
    url.value = src;
    clean(() => URL.revokeObjectURL(src));
  },
);
</script>
<template>
  <span ref="tile" class="intake-preview" aria-hidden="true">
    <img v-if="url" :src="url" :key="url" alt="" decoding="async" @error="url = ''" />
    <Film v-else-if="video(file)" /><FileImage v-else />
  </span>
</template>
