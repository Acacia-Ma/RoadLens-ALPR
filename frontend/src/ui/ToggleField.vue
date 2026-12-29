<script setup lang="ts">
defineProps<{ disabled?: boolean }>();
const checked = defineModel<boolean>({ required: true });
</script>

<template>
  <label class="switch toggle-field" :data-selected="checked" :data-disabled="!!disabled">
    <span class="switch__control">
      <input type="checkbox" v-model="checked" :disabled="disabled" />
      <span class="switch__thumb" aria-hidden="true"></span>
    </span>
    <span data-slot="label"><slot /></span>
    <slot name="description" />
  </label>
</template>
