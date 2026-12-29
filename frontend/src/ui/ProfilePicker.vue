<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, ref } from 'vue';
import { BookmarkPlus, Check, Trash2, X } from '@lucide/vue';
import {
  builtins,
  copyProfile,
  describe,
  saved,
  putProfile,
  sameProfile,
  storeProfiles,
} from '../lib/profiles';
import type { Profile } from '../lib/types';
import { notify, warn } from '../lib/workspace';
const props = defineProps<{
  profile?: Profile;
  global?: boolean;
  manage?: boolean;
  label?: string;
  video?: boolean;
}>();
const emit = defineEmits<{ pick: [s: Profile]; reset: [] }>();
const options = computed(() =>
  [...saved.value, ...builtins].filter(
    (s) => !props.video || !s.enhanced || s.plan.focus || s.plan.light,
  ),
);
function view(s: Profile) {
  const profile = copyProfile(s);
  if (props.video) profile.enhanced = false;
  return profile;
}
const selected = computed(() =>
  props.profile ? (options.value.find((o) => sameProfile(view(o), props.profile!))?.name ?? '') : '',
);
function change(e: Event) {
  const select = e.target as HTMLSelectElement;
  if (!select.value) emit('reset');
  else {
    const row = options.value.find((s) => s.name === select.value);
    if (row) emit('pick', view(row));
  }
}
const edit = ref(false),
  name = ref(''),
  removing = ref('');
function save() {
  if (!props.profile) return;
  try {
    putProfile(name.value, props.profile);
    name.value = '';
    edit.value = false;
    notify(tr('方案已保存到本机浏览器'));
  } catch (e) {
    warn(e);
  }
}
function remove() {
  try {
    storeProfiles(saved.value.filter((s) => s.name !== removing.value));
    removing.value = '';
    notify(tr('已删除方案，现有任务与收件设置保持原样'));
  } catch (e) {
    warn(e);
  }
}
</script>
<template>
  <div class="profile-picker">
    <div class="row">
      <select
        :aria-label="label || tr('识别方案')"
        :value="selected || (profile ? ' ' : '')"
        @change="change"
      >
        <option v-if="global" value="">{{ tr('沿用收件默认设置') }}</option>
        <option v-if="!selected && profile" value=" " disabled>
          {{ tr('自定义 · {0}', describe(profile)) }}
        </option>
        <option v-for="s of options" :key="s.name" :value="s.name">
          {{ builtins.includes(s) ? tr(s.name) : s.name }} · {{ describe(view(s)) }}
        </option>
      </select>
      <button
        v-if="manage"
        class="icon"
        :title="tr('保存或管理方案')"
        :aria-expanded="edit"
        @click="
          edit = !edit;
          removing = '';
        "
      >
        <BookmarkPlus />
      </button>
    </div>
    <div v-if="edit && manage" class="profile-manager">
      <div class="row">
        <input
          class="input"
          :placeholder="tr('输入方案名称')"
          :aria-label="tr('方案名称')"
          v-model="name"
          maxlength="24"
          @keydown.enter.prevent="save"
        />
        <button class="link" :disabled="!name.trim()" @click="save">{{ tr('保存方案') }}</button>
      </div>
      <small>{{ tr('保存在当前浏览器，只包含阈值、增强方式和重点区域。') }}</small>
      <div v-for="s in saved" :key="s.name" class="row">
        <button class="link" @click="emit('pick', view(s))" :title="describe(s)">
          <span class="ellipsis">{{ s.name }}</span>
        </button>
        <span class="grow"></span>
        <template v-if="removing === s.name"
          ><button class="link remove" @click="remove"><Check />{{ tr('确认删除') }}</button
          ><button class="icon" :title="tr('取消删除')" @click="removing = ''"><X /></button
        ></template>
        <button
          v-else
          class="icon remove"
          :title="tr('删除方案 {0}', s.name)"
          @click="removing = s.name"
        >
          <Trash2 />
        </button>
      </div>
    </div>
  </div>
</template>
