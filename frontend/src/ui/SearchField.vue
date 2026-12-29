<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ref } from 'vue';
import { Search, X } from '@lucide/vue';

defineProps<{
  placeholder: string;
  ariaLabel?: string;
  disabled?: boolean;
  maxlength?: string;
  focusOnOpen?: boolean;
}>();
const value = defineModel<string>({ required: true });
const field = ref<HTMLInputElement>();
function clear() {
  value.value = '';
  field.value?.focus({ preventScroll: true });
}
function escape(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229 || !value.value) return;
  event.preventDefault();
  event.stopPropagation();
  clear();
}
</script>

<template>
  <div class="field-search search-field__group" :data-disabled="!!disabled">
    <Search class="search-field__search-icon" />
    <input
      ref="field"
      :data-focus="focusOnOpen ? '' : undefined"
      v-model="value"
      class="search-field__input"
      type="search"
      :aria-label="ariaLabel || placeholder"
      :placeholder="placeholder"
      :disabled="disabled"
      :maxlength="maxlength"
      autocomplete="off"
      @keydown.esc="escape"
    />
    <button
      v-if="value"
      type="button"
      class="search-field__clear-button"
      :title="tr('清空搜索')"
      :disabled="disabled"
      @click="clear"
    >
      <X />
    </button>
  </div>
</template>
