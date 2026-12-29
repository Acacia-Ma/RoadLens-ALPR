<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ref, watch, onBeforeUnmount } from 'vue';
import { CircleCheck, TriangleAlert, Undo2, X } from '@lucide/vue';
import { dismissNotice, undoTrash, type Notice } from '../lib/workspace';

const props = defineProps<{ item: Notice; blocked: boolean }>();
const hovering = ref(false);
const focused = ref(false);
let timer: number | undefined;
function dismiss() {
  dismissNotice(props.item.id);
}
function onFocusOut(event: FocusEvent) {
  if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node | null))
    focused.value = false;
}
watch(
  [hovering, focused, () => props.blocked],
  () => {
    clearTimeout(timer);
    if (hovering.value || focused.value || (props.blocked && props.item.undo)) return;
    timer = window.setTimeout(dismiss, props.item.undo ? 12000 : props.item.error ? 6000 : 3200);
  },
  { immediate: true },
);
onBeforeUnmount(() => clearTimeout(timer));
</script>
<template>
  <div
    class="notice"
    :class="{ error: item.error }"
    :inert="blocked"
    v-show="!blocked || !item.undo"
    @pointermove="hovering = true"
    @pointerleave="hovering = false"
    @focusin="focused = true"
    @focusout="onFocusOut"
  >
    <TriangleAlert v-if="item.error" /><CircleCheck v-else />
    <span>{{ item.text }}</span>
    <button v-if="item.undo" class="undo-trash" @click="undoTrash(item.undo)">
      <Undo2 />{{ tr('撤销') }}
    </button>
    <button class="dismiss-notice" :title="tr('关闭通知')" @click="dismiss"><X /></button>
  </div>
</template>
