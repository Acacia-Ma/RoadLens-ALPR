<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ChevronLeft, ChevronRight } from '@lucide/vue';
import { computed, watch } from 'vue';
const page = defineModel<number>({ required: true });
const props = defineProps<{ total: number; size: number }>();
const pages = computed(() => Math.max(1, Math.ceil(props.total / props.size)));
watch(
  pages,
  (value) => {
    if (page.value > value) page.value = value;
  },
  { immediate: true },
);
</script>
<template>
  <footer class="pager row">
    <span>{{ tr('共 {0} 条', total) }}</span><span class="grow"></span>
    <button v-if="pages > 4 && page > 1" class="icon first-page" :title="tr('首页')" @click="page = 1">
      1
    </button>
    <button class="icon" :title="tr('上一页')" :disabled="page === 1" @click="page--">
      <ChevronLeft />
    </button>
    <label class="pager-select" v-if="pages > 1 && pages <= 100">
      <select v-model.number="page" :aria-label="tr('跳转至指定页')">
        <option v-for="n in pages" :value="n" :key="n">{{ n }} / {{ pages }}</option>
      </select>
    </label>
    <span v-else>{{ page }} / {{ pages }}</span>
    <button class="icon" :title="tr('下一页')" :disabled="page >= pages" @click="page++">
      <ChevronRight />
    </button>
  </footer>
</template>
