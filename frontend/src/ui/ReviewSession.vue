<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ask } from '../lib/confirmation';
import { computed, ref, onMounted, onBeforeUnmount, nextTick } from 'vue';
import {
  CircleCheck,
  Check,
  X,
  SkipForward,
  RotateCcw,
  Undo2,
  LoaderCircle,
  Flag,
  ZoomIn,
  ZoomOut,
  ArrowRight,
} from '@lucide/vue';
import { ApiError, api, asset, crop, date, decision, displayNumber, percent } from '../lib/api';
import { ui, refresh, closeDialog, warn, memberIndex } from '../lib/workspace';
import { normalizePlate } from '../lib/lookup';
import type { Task, Plate, Change } from '../lib/types';

interface Target {
  job: string;
  idx: number;
  version: number;
}
interface Saved extends Target {
  decision: Plate['decision'];
  note: string;
}
const todo = ref<Target[]>(ui.reviewSet.slice());
const size = todo.value.length;
const skipped = ref<Target[]>([]);
const done = ref<Saved[]>([]);
const totalPassed = ref(0);
const original = ref<Task>(),
  number = ref(''),
  note = ref(''),
  message = ref(''),
  error = ref(''),
  imgError = ref(false);
const busy = ref(false),
  loading = ref(false),
  zoom = ref(false),
  variant = ref(-1);
const editor = ref<HTMLInputElement>();
const target = computed(() => todo.value[0]);
const plate = computed(() => original.value?.plates[target.value?.idx]);
const reviewed = computed(() => done.value.filter((x) => x.decision !== 'ignored').length);
const revised = computed(() => done.value.filter((x) => x.decision === 'corrected').length);
const title = computed(() => normalizePlate(number.value));
const member = computed(() => memberIndex.value.get(title.value));
const ready = computed(() => !!plate.value && !busy.value && !loading.value && !error.value);
const image = computed(() => {
  const t = original.value,
    p = plate.value;
  if (!t || !p) return '';
  if (t.kind !== 'video') return asset(t, 'view.jpg');
  const best = p.variants?.[variant.value]?.frame ?? p.frame ?? 0;
  return '/api/jobs/' + t.id + '/frames/' + best + '.jpg';
});
const selectedCrop = computed(() => {
  const p = plate.value;
  if (!p) return '';
  if (variant.value >= 0) return asset(p.job, 'variant-' + p.idx + '-' + variant.value + '.jpg');
  return crop(p);
});
const best = computed(
  () => variant.value < 0 || plate.value?.variants?.[variant.value]?.frame === plate.value?.frame,
);
const previewStyle = computed(() => {
  const b = plate.value?.box,
    t = original.value;
  if (!b || !t?.width || !t.height || !zoom.value || !best.value) return {};
  const scale = Math.min(7, Math.max(1, (0.46 * t.width) / (b[2] - b[0])));
  const x = (b[0] + b[2]) / (2 * t.width),
    y = (b[1] + b[3]) / (2 * t.height);
  const shift = (v: number) => Math.min(0, Math.max(1 - scale, 0.5 - v * scale)) * 100;
  return { transform: 'translate(' + shift(x) + '%,' + shift(y) + '%) scale(' + scale + ')' };
});
let ticket = 0;
let mounted = true;
function focus() {
  void nextTick(() => {
    editor.value?.focus({ preventScroll: true });
    editor.value?.select();
  });
}
async function load() {
  const token = ++ticket;
  original.value = undefined;
  variant.value = -1;
  number.value = '';
  note.value = '';
  error.value = '';
  imgError.value = false;
  if (!target.value) {
    loading.value = false;
    return;
  }
  const next = target.value;
  loading.value = true;
  try {
    const task = await api<Task>('jobs/' + next.job);
    if (token !== ticket) return;
    const p = task.plates[next.idx];
    if (!p || p.decision !== 'pending' || p.version !== next.version) {
      error.value = tr('此项已被其他窗口修改，请跳过后在复核中心重新查看。');
      return;
    }
    original.value = task;
    number.value = p.number;
    note.value = p.note;
  } catch (e) {
    if (token === ticket) error.value = (e as Error).message;
  } finally {
    if (token === ticket) {
      loading.value = false;
      focus();
    }
  }
}
function use(i: number) {
  if (!ready.value) return;
  const p = plate.value;
  if (!p) return;
  variant.value = i;
  imgError.value = false;
  number.value = i < 0 ? p.original : p.variants?.[i]?.number || '';
  focus();
}
function skip() {
  if (busy.value || loading.value || !target.value) return;
  const item = todo.value.shift()!;
  if (error.value) totalPassed.value++;
  else skipped.value.push(item);
  message.value = error.value ? tr('已略过失效项') : tr('已跳过，稍后可重看');
  void load();
}
function repeat() {
  if (busy.value || todo.value.length || !skipped.value.length) return;
  todo.value = skipped.value.splice(0);
  message.value = tr('重新核对跳过项');
  void load();
}
async function update(item: Target, change: Omit<Change, 'idx' | 'version'>) {
  const saved = await api<Task>('jobs/' + item.job + '/review', {
    changes: [{ idx: item.idx, version: item.version, ...change }],
  });
  if (ui.current?.id === saved.id) ui.current = saved;
  void refresh().catch(warn);
  return saved.plates[item.idx];
}
async function submit(action: 'confirmed' | 'ignored') {
  if (!ready.value || !plate.value || !target.value) return;
  if (action === 'confirmed' && !title.value) {
    focus();
    return;
  }
  const prior = plate.value,
    item = target.value;
  busy.value = true;
  try {
    const p = await update(item, { decision: action, number: number.value, note: note.value });
    done.value.push({ ...item, note: prior.note, version: p.version, decision: p.decision });
    todo.value.shift();
    message.value = decision[p.decision] + ' ' + displayNumber(p.number);
    if (mounted && ui.dialog === 'session') await load();
  } catch (e) {
    if (e instanceof ApiError && (e.status === 409 || e.status === 404)) {
      error.value = tr('此项已修改或移除，本次提交没有覆盖已有记录。请跳过后重新查看。');
    } else warn(e);
    void refresh().catch(warn);
  } finally {
    busy.value = false;
    focus();
  }
}
async function undo() {
  const last = done.value.at(-1);
  if (!last || busy.value || loading.value) return;
  if (
    plate.value &&
    (number.value !== plate.value.number || note.value !== plate.value.note) &&
    !(await ask({
      title: tr('放弃修改并退回上一项？'),
      message: tr('当前输入还没有提交。退回后，上一项将恢复为待复核。'),
      action: tr('放弃并退回'),
    }))
  )
    return;
  busy.value = true;
  try {
    const changed = await update(last, { decision: 'pending', note: last.note });
    done.value.pop();
    todo.value.unshift({ job: last.job, idx: last.idx, version: changed.version });
    message.value = tr('上一项已退回待复核');
    if (mounted && ui.dialog === 'session') await load();
  } catch (e) {
    if (e instanceof ApiError && (e.status === 409 || e.status === 404)) {
      // Only the previous item is stale. Preserve the editor and its draft.
      done.value.pop();
      totalPassed.value++;
      message.value = tr('上一项已被修改或移除，无法退回。当前输入已保留。');
    } else warn(e);
    void refresh().catch(warn);
  } finally {
    busy.value = false;
    focus();
  }
}
function key(e: KeyboardEvent) {
  if (ui.dialog !== 'session' || e.isComposing || e.ctrlKey || e.metaKey) return;
  if (e.key === 'Enter' && !e.altKey && !(e.target as HTMLElement).closest('button,textarea')) {
    e.preventDefault();
    if (!e.repeat) void submit('confirmed');
    return;
  }
  if (!e.altKey) return;
  const code = e.code;
  if (!['KeyI', 'ArrowRight', 'Backspace', 'KeyR'].includes(code)) return;
  e.preventDefault();
  e.stopPropagation();
  if (e.repeat) return;
  if (code === 'KeyI') void submit('ignored');
  if (code === 'ArrowRight') skip();
  if (code === 'Backspace') void undo();
  if (code === 'KeyR') use(-1);
}
onMounted(() => {
  window.addEventListener('keydown', key);
  void load();
});
onBeforeUnmount(() => {
  mounted = false;
  ticket++;
  window.removeEventListener('keydown', key);
});
</script>
<template>
  <div class="run-progress">
    <div class="row">
      <b>{{ tr('本轮已处理 {0} / {1}', done.length, size) }}</b><small
        >{{ tr('待处理 {0} · 跳过 {1}', todo.length, skipped.length)
        }}<template v-if="totalPassed"> {{ tr('· 失效 {0}', totalPassed) }}</template></small
      >
    </div>
    <div class="run-meter">
      <span :style="{ width: (100 * done.length) / size + '%' }"></span
      ><i :style="{ width: (100 * (skipped.length + totalPassed)) / size + '%' }"></i>
    </div>
  </div>
  <div class="empty run-over" v-if="!todo.length">
    <CircleCheck />
    <h2>{{ skipped.length ? tr('本轮已浏览完毕') : tr('本轮复核结束') }}</h2>
    <span>{{
      tr('确认 {0} 项 · 修正 {1} 项 · 忽略 {2} 项', reviewed - revised, revised, done.length - reviewed)
    }}</span>
    <button v-if="skipped.length" class="button button--primary" @click="repeat">
      <RotateCcw />{{ tr('重看跳过项 ({0})', skipped.length) }}
    </button>
    <button v-else class="button button--primary" @click="closeDialog">{{ tr('完成复核') }}</button>
  </div>
  <div v-else-if="loading" class="empty run-over">
    <LoaderCircle class="spin" />{{ tr('加载下一项…') }}
  </div>
  <div v-else-if="error" class="empty run-over">
    <span>{{ error }}</span><button class="button button--outline" @click="load">{{ tr('重试') }}</button
    ><button class="button button--primary" @click="skip">{{ tr('跳过此项') }}<ArrowRight /></button>
  </div>
  <section class="run-layout" v-else-if="original && plate">
    <div class="run-media">
      <div class="row run-title">
        <b class="ellipsis" :title="original.name">{{ original.name }}</b>
        <small v-if="original.kind === 'video'">{{
          tr('第 {0} 帧', (plate.variants?.[variant]?.frame ?? plate.frame ?? 0) + 1)
        }}</small>
        <small v-else>{{ tr('第 {0} / {1} 项', plate.idx + 1, original.plates.length) }}</small>
        <button
          class="icon"
          :title="zoom ? tr('查看全图') : tr('放大车牌位置')"
          :disabled="!best || !plate.box"
          @click="zoom = !zoom"
        >
          <ZoomOut v-if="zoom" /><ZoomIn v-else />
        </button>
      </div>
      <div class="run-scene">
        <div
          :style="{
            aspectRatio: original.width! + '/' + original.height!,
            '--scene-width': Math.max(1, (45 * original.width!) / original.height!) + 'dvh',
          }"
        >
          <div class="run-picture" :style="previewStyle">
            <img :src="image" :key="image" :alt="tr('来源画面')" @error="imgError = true" />
            <svg
              v-if="plate.box && best"
              :viewBox="'0 0 ' + original.width + ' ' + original.height"
              preserveAspectRatio="none"
            >
              <rect
                :x="plate.box[0]"
                :y="plate.box[1]"
                :width="plate.box[2] - plate.box[0]"
                :height="plate.box[3] - plate.box[1]"
                fill="none"
                stroke="#ff742e"
                stroke-width="2"
                vector-effect="non-scaling-stroke"
              />
            </svg>
          </div>
        </div>
      </div>
      <small v-if="imgError" class="caution">{{ tr('来源画面无法打开，请先跳过并检查文件。') }}</small>
      <div class="run-meta row">
        <span>{{ original.context?.station || tr('未指定点位') }}</span>
        <span
          >{{ date(original.context?.captured ?? original.created, true) }} ·
          {{ original.context?.captured != null ? tr('拍摄') : tr('导入') }}</span
        >
      </div>
      <div v-if="plate.variants && plate.variants.length > 1" class="run-variants">
        <small>{{ tr('点击候选号码核对对应视频帧') }}</small>
        <div class="row">
          <button
            v-for="(v, i) in plate.variants"
            :key="i"
            :class="{ current: i === variant }"
            :disabled="busy"
            @click="use(i)"
          >
            {{ displayNumber(v.number) }} × {{ v.hits }}
          </button>
        </div>
      </div>
    </div>
    <div class="run-form">
      <div class="row">
        <h2>{{ tr('核对车牌') }}</h2>
        <small>{{ tr('模型读数 {0}', displayNumber(plate.original)) }}</small>
      </div>
      <div class="run-crop"><img :src="selectedCrop" :alt="tr('复核车牌裁图')" /></div>
      <div class="run-scores" v-if="best && plate.chars?.length">
        <span v-for="(c, i) in plate.chars" :key="i" :class="{ weak: c < 0.8 }"
          ><b>{{ plate.original[i] }}</b
          ><small>{{ Math.round(c * 100) }}%</small></span
        >
      </div>
      <small>{{
        tr(
          '{0} · {1} · 文字均分 {2}',
          tr(plate.color),
          tr(plate.layout),
          percent(plate.variants?.[variant]?.ocr ?? plate.ocr),
        )
      }}</small>
      <small class="caution" v-if="plate.reasons.length"
        ><Flag />{{ plate.reasons.map((r) => tr(r)).join(' · ') }}</small
      >
      <div class="row run-number">
        <input
          class="input"
          ref="editor"
          v-model="number"
          :disabled="busy"
          :placeholder="tr('输入车牌号')"
          :aria-label="tr('连续复核号码')"
          maxlength="16"
          autocomplete="off"
        />
        <button class="icon" :title="tr('还原模型读数 (Alt R)')" :disabled="busy" @click="use(-1)">
          <RotateCcw />
        </button>
      </div>
      <small class="run-match" v-if="member">{{
        tr('当前名单 · {0} {1}', tr(member.group), member.note)
      }}</small>
      <input
        class="input"
        type="text"
        v-model="note"
        :placeholder="tr('复核备注（选填）')"
        :aria-label="tr('连续复核备注')"
        maxlength="200"
        :disabled="busy"
      />
      <div class="run-actions">
        <button class="button button--outline" :disabled="busy" @click="skip">
          <SkipForward />{{ tr('跳过') }}
        </button>
        <button class="button button--outline" :disabled="busy" @click="submit('ignored')">
          <X />{{ tr('忽略') }}
        </button>
        <button class="button button--primary" :disabled="!ready || !title" @click="submit('confirmed')">
          <Check />{{ title && title !== plate.original ? tr('修正并继续') : tr('确认并继续') }}
        </button>
      </div>
    </div>
  </section>
  <footer class="run-footer">
    <button
      class="link"
      :title="tr('将最近一次操作退回待复核，保留操作历史')"
      :disabled="!done.length || busy || loading"
      @click="undo"
    >
      <Undo2 />{{ tr('退回上一项') }}
    </button>
    <small class="run-message">{{ message }}</small>
    <small>{{ tr('Enter 确认 · Alt + I 忽略 · Alt + → 跳过 · Alt + 退格 退回') }}</small>
  </footer>
</template>
