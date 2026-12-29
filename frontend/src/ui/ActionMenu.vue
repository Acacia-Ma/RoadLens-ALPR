<script setup lang="ts">
import { tr } from '../lib/i18n';

import { nextTick, onBeforeUnmount, ref, useId, watch, type Component } from 'vue';
import { Ellipsis } from '@lucide/vue';
import { ui } from '../lib/workspace';

export interface MenuAction {
  text: string;
  icon: Component;
  run: () => void;
  danger?: boolean;
}

defineProps<{ label: string; actions: MenuAction[] }>();
const id = useId();
const trigger = ref<HTMLButtonElement>();
const popup = ref<HTMLElement>();
const visible = ref(false);

function list() {
  return [...(popup.value?.querySelectorAll<HTMLButtonElement>('button') ?? [])];
}
function place() {
  const el = popup.value;
  const box = trigger.value?.getBoundingClientRect();
  if (!el || !box) return;
  if (box.bottom < 0 || box.top > innerHeight || box.right < 0 || box.left > innerWidth) {
    close();
    return;
  }
  const y =
    box.bottom + el.offsetHeight + 14 > innerHeight ? box.top - el.offsetHeight - 5 : box.bottom + 5;
  el.style.top = Math.max(8, Math.min(y, innerHeight - el.offsetHeight - 8)) + 'px';
  el.style.left =
    Math.max(8, Math.min(box.right - el.offsetWidth, innerWidth - el.offsetWidth - 8)) + 'px';
}
function outside(event: Event) {
  const target = event.target as Node;
  if (!trigger.value?.contains(target) && !popup.value?.contains(target)) close();
}
async function open(last = false) {
  visible.value = true;
  await nextTick();
  if (!visible.value) return;
  place();
  if (!visible.value) return;
  list()
    .at(last ? -1 : 0)
    ?.focus({ preventScroll: true });
  window.addEventListener('pointerdown', outside, true);
  window.addEventListener('focusin', outside, true);
  window.addEventListener('resize', place);
  window.addEventListener('scroll', place, true);
}
function close(restore = false) {
  visible.value = false;
  window.removeEventListener('pointerdown', outside, true);
  window.removeEventListener('focusin', outside, true);
  window.removeEventListener('resize', place);
  window.removeEventListener('scroll', place, true);
  if (restore) trigger.value?.focus({ preventScroll: true });
}
function move(e: KeyboardEvent) {
  if (e.key === 'Escape' || e.key === 'Tab') {
    if (e.key === 'Escape') e.preventDefault();
    e.stopPropagation();
    close(true);
    return;
  }
  const buttons = list();
  const i = buttons.indexOf(document.activeElement as HTMLButtonElement);
  const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: buttons.length - 1 };
  if (!Object.hasOwn(next, e.key)) return;
  e.preventDefault();
  buttons[(next[e.key as keyof typeof next] + buttons.length) % buttons.length]?.focus();
}
function choose(item: MenuAction) {
  close(true);
  item.run();
}
watch(
  () => ui.dialog,
  () => {
    if (visible.value) close();
  },
);
onBeforeUnmount(() => close());
</script>

<template>
  <button
    ref="trigger"
    class="icon action-trigger"
    :title="tr('更多操作')"
    :aria-label="label"
    aria-haspopup="menu"
    :aria-expanded="visible"
    :aria-controls="visible ? id : undefined"
    @click="visible ? close(true) : open()"
    @keydown.down.prevent="open()"
    @keydown.up.prevent="open(true)"
  >
    <Ellipsis />
  </button>
  <Teleport to="body">
    <div v-if="visible" class="dropdown__popover action-popup" ref="popup">
      <div class="dropdown__menu" :id="id" role="menu" :aria-label="label" @keydown="move">
        <button
          v-for="item in actions"
          :key="item.text"
          role="menuitem"
          tabindex="-1"
          :class="{ destructive: item.danger }"
          @click="choose(item)"
        >
          <component :is="item.icon" />{{ item.text }}
        </button>
      </div>
    </div>
  </Teleport>
</template>
