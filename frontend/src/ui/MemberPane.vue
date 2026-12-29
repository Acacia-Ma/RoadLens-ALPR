<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, ref } from 'vue';
import { Check, Trash2, LoaderCircle, FileUp, Download } from '@lucide/vue';
import type { Member } from '../lib/types';
import { ui, closeDialog, memberIndex, notify, refresh, warn } from '../lib/workspace';
import { api, displayNumber, downloadCsv } from '../lib/api';
import { groups } from '../lib/traffic';
const original = memberIndex.value.get(ui.memberNumber);
const item = ref<Member>(
  original
    ? { ...original }
    : { number: ui.memberNumber, group: '常驻', note: '', expires: '', version: 0 },
);
const deleting = ref(false);
const loading = ref(false);
const preview = ref<Member[]>([]);
const overwrite = ref(false);
const updating = computed(() => preview.value.filter((m) => m.version).length);
const accepted = computed(() => preview.value.filter((m) => overwrite.value || !m.version));
const file = ref<HTMLInputElement>();
async function select() {
  const input = file.value;
  const selected = input?.files?.[0];
  if (!input || !selected) return;
  input.value = '';
  preview.value = [];
  overwrite.value = false;
  loading.value = true;
  try {
    if (selected.size > 1024 * 1024) throw Error(tr('名单大小不能超过 1 MiB'));
    const data = new FormData();
    data.set('file', selected);
    preview.value = (await api<{ rows: Member[] }>('registry/preview', data)).rows;
  } catch (e) {
    warn(e);
  } finally {
    loading.value = false;
  }
}
async function submit() {
  const type = ui.dialog;
  const rows = type === 'roster' ? accepted.value : [item.value];
  if (loading.value || !rows.length) return;
  loading.value = true;
  try {
    await api('registry', { rows, remove: deleting.value });
    await refresh();
    if (ui.dialog === type) closeDialog();
    notify(
      deleting.value
        ? tr('已移出车辆名单')
        : type === 'roster'
          ? tr('已导入 {0} 辆车', rows.length)
          : tr('车辆名单已保存'),
    );
  } catch (e) {
    warn(e);
  } finally {
    loading.value = false;
  }
}
</script>
<template>
  <template v-if="ui.dialog === 'roster'">
    <p>
      {{
        tr(
          '按顺序填写车牌号、分组、备注和有效期。可只填第一列，默认归入常驻组。每次最多 1,000 条，支持 UTF-8 和 GB18030 编码。',
        )
      }}
    </p>
    <input ref="file" type="file" hidden accept=".csv" @change="select" />
    <div class="row">
      <button class="button button--outline" :disabled="loading" @click="file?.click()">
        <FileUp />{{ tr('选择 CSV') }}
      </button>
      <button
        class="link"
        @click="downloadCsv(tr('车辆名单模板'), [[tr('车牌号'), tr('分组'), tr('备注'), tr('有效期')]])"
      >
        <Download />{{ tr('下载模板') }}
      </button>
    </div>
    <template v-if="preview.length">
      <strong>{{ tr('新增 {0} 条 · 已登记 {1} 条', preview.length - updating, updating) }}</strong>
      <div class="roster-preview">
        <div class="row" v-for="m in preview" :key="m.number">
          <strong>{{ displayNumber(m.number) }}</strong><span class="tag">{{ tr(m.group) }}</span>
          <small class="grow ellipsis" :title="m.note">{{ m.note }}</small>
          <small>{{ m.version ? (overwrite ? tr('更新') : tr('跳过')) : tr('新增') }}</small>
        </div>
      </div>
      <label v-if="updating" class="row"
        ><input type="checkbox" v-model="overwrite" />{{
          tr('用文件中的内容覆盖 {0} 条已有登记', updating)
        }}</label
      >
    </template>
    <footer>
      <button class="button button--outline" @click="closeDialog">{{ tr('取消') }}</button>
      <button class="button button--primary" :disabled="loading || !accepted.length" @click="submit">
        <LoaderCircle v-if="loading" class="spin" />{{ tr('确认导入 {0} 条', accepted.length) }}
      </button>
    </footer>
  </template>
  <template v-else-if="deleting">
    <p>
      {{ tr('将') }} <strong>{{ displayNumber(item.number) }}</strong>
      {{ tr('移出名单并清除对应的提醒处理状态。已识别的车牌和任务会保留。') }}
    </p>
    <footer>
      <button class="button button--outline" @click="deleting = false">{{ tr('返回') }}</button><button
        class="button button--danger"
        :disabled="loading"
        @click="submit"
      >
        {{ tr('确认移出') }}
      </button>
    </footer>
  </template>
  <template v-else>
    <form class="member-form" @submit.prevent="submit">
      <label
        >{{ tr('车牌号码')
        }}<input
          class="input"
          data-focus
          v-model.trim="item.number"
          :readonly="!!original"
          maxlength="24"
          :placeholder="tr('输入完整车牌号')"
          required
      /></label>
      <label
        >{{ tr('车辆分组')
        }}<select v-model="item.group">
          <option v-for="kind in groups" :key="kind" :value="kind">{{ tr(kind) }}</option>
        </select></label
      >
      <label
        >{{ tr('备注')
        }}<input
          class="input"
          v-model.trim="item.note"
          maxlength="120"
          :placeholder="tr('选填，例如 临时来访')"
      /></label>
      <label
        >{{ tr('有效期至')
        }}<input class="input" type="date" v-model="item.expires" min="1970-01-01" max="2099-12-31"
      /></label>
      <small>{{
        tr('留空表示长期有效。关注组会在「通行记录」里标出匹配项，包含已有记录。请核对原图后再处理。')
      }}</small>
      <footer>
        <button
          class="icon remove"
          type="button"
          :title="tr('移出名单')"
          v-if="original"
          @click="deleting = true"
        >
          <Trash2 />
        </button>
        <button type="button" class="button button--outline" @click="closeDialog">
          {{ tr('取消') }}
        </button>
        <button class="button button--primary" type="submit" :disabled="loading || !item.number">
          <LoaderCircle v-if="loading" class="spin" /><Check v-else />{{ tr('保存登记') }}
        </button>
      </footer>
    </form>
  </template>
</template>
