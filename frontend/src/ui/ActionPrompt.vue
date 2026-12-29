<script setup lang="ts">
import { tr } from '../lib/i18n';

import { onBeforeUnmount, onMounted, ref } from 'vue';
import { CircleAlert, ShieldAlert, Trash2 } from '@lucide/vue';
import { confirmation, answer } from '../lib/confirmation';

const question = confirmation.value!;
const dialog = ref<HTMLDialogElement>();
const dismiss = ref<HTMLButtonElement>();
const proceed = ref<HTMLButtonElement>();
function handleKey(e: KeyboardEvent) {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === 'Escape') {
    e.preventDefault();
    answer(false);
  }
  if (e.key === 'Tab') {
    e.preventDefault();
    (document.activeElement === dismiss.value ? proceed : dismiss).value?.focus();
  }
}
onMounted(() => {
  dialog.value!.showModal();
  dismiss.value!.focus({ preventScroll: true });
});
onBeforeUnmount(() => dialog.value?.close());
</script>

<template>
  <dialog
    ref="dialog"
    class="action-prompt"
    role="alertdialog"
    aria-modal="true"
    aria-labelledby="confirm-heading"
    :aria-describedby="question.detail ? 'confirm-message confirm-detail' : 'confirm-message'"
    @cancel.prevent="answer(false)"
    @keydown.stop="handleKey"
    @click.self="answer(false)"
  >
    <div class="alert-dialog__dialog">
      <header class="alert-dialog__header">
        <Trash2 v-if="question.tone === 'danger'" class="danger-symbol" />
        <ShieldAlert v-else-if="question.tone === 'privacy'" />
        <CircleAlert v-else />
        <h2 class="alert-dialog__heading" id="confirm-heading">{{ question.title }}</h2>
      </header>
      <p class="alert-dialog__body" id="confirm-message">{{ question.message }}</p>
      <p v-if="question.detail" class="confirm-detail" id="confirm-detail">{{ question.detail }}</p>
      <footer class="alert-dialog__footer">
        <button ref="dismiss" class="button button--outline" autofocus @click="answer(false)">
          {{ tr('取消') }}
        </button>
        <button
          ref="proceed"
          class="button"
          :class="question.tone === 'danger' ? 'button--danger' : 'button--primary'"
          @click="answer(true)"
        >
          {{ question.action }}
        </button>
      </footer>
    </div>
  </dialog>
</template>
