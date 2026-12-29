<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue';
import { Check, ScanLine, LoaderCircle, AlertCircle, Focus, ChevronRight } from '@lucide/vue';
import type { Task, Plate } from '../lib/types';
import { api, displayNumber, percent } from '../lib/api';
import { ui, syncSavedTask, notify, closeDialog, warn } from '../lib/workspace';
import RegionCanvas from './RegionCanvas.vue';

const props = defineProps<{ task: Task; plate: Plate | null }>();
const canvas = ref<InstanceType<typeof RegionCanvas>>();
const idx = ref(props.plate?.idx ?? -1);
const current = computed(() => props.task.plates.find((p) => p.idx === idx.value));
const previous = computed(
  () => props.task.regionHistory?.filter((h) => h.idx === idx.value).at(-1)?.prior,
);
function corners(p?: Plate) {
  if (p?.points?.length === 4) return p.points.map((point) => [...point]);
  if (!p?.box) return [];
  const [x, y, r, b] = p.box;
  return [
    [x, y],
    [r, y],
    [r, b],
    [x, b],
  ];
}
const points = ref(corners(current.value));
const layout = ref(current.value?.layout || '单层');
const number = ref(current.value?.number || '');
const note = ref(current.value?.note || '');
const touched = ref(current.value?.decision === 'corrected');
const busy = ref(false),
  moving = ref(false),
  reading = ref(false);
const error = ref('');
interface Preview {
  number: string;
  color: string;
  ocr: number;
  crop: string;
  chars: number[];
  overlap: number | null;
}
const preview = ref<Preview | null>(null);
let sequence = 0;
let timer = 0;
const geometry = () => ({
  points: points.value,
  idx: idx.value < 0 ? null : idx.value,
  layout: layout.value,
});
function select(value: number, keep = false) {
  idx.value = value;
  if (!keep) {
    points.value = corners(current.value);
    layout.value = current.value?.layout || '单层';
  }
  touched.value = current.value?.decision === 'corrected';
  note.value = current.value?.note || '';
  number.value = current.value?.number || '';
  nextTick(() => (points.value.length ? canvas.value?.focus() : canvas.value?.reset()));
}
function restore(p: Plate) {
  points.value = corners(p);
  layout.value = p.layout;
  touched.value = p.decision === 'corrected';
  number.value = p.number;
  nextTick(() => canvas.value?.focus());
}
watch(
  [points, layout, idx, moving],
  () => {
    window.clearTimeout(timer);
    const id = ++sequence;
    preview.value = null;
    error.value = '';
    reading.value = false;
    if (moving.value || points.value.length !== 4) return;
    reading.value = true;
    timer = window.setTimeout(async () => {
      try {
        const data = await api<Preview>('jobs/' + props.task.id + '/regions/preview', geometry());
        if (id !== sequence) return;
        preview.value = data;
        if (!touched.value) number.value = data.number;
      } catch (e) {
        if (id === sequence) error.value = (e as Error).message;
      } finally {
        if (id === sequence) reading.value = false;
      }
    }, 200);
  },
  { immediate: true },
);
onBeforeUnmount(() => {
  sequence++;
  window.clearTimeout(timer);
});
const canSave = computed(
  () =>
    !busy.value &&
    !moving.value &&
    !!preview.value &&
    preview.value.overlap === null &&
    number.value.trim().length >= 2,
);
async function save() {
  if (!canSave.value) return;
  busy.value = true;
  try {
    const res = await api<{ job: Task; idx: number }>('jobs/' + props.task.id + '/regions', {
      ...geometry(),
      version: current.value?.version,
      count: props.task.plates.length,
      save: !!props.task.sample,
      number: number.value,
      note: note.value,
    });
    await syncSavedTask(props.task, res.job);
    if (ui.current?.id === props.task.id) {
      ui.mode = 'annotated';
      ui.selection = res.idx;
    }
    if (ui.dialog === 'region' && ui.target?.id === props.task.id) closeDialog();
    notify(
      (idx.value < 0 ? tr('已补录 ') : tr('已更新 ')) + displayNumber(res.job.plates[res.idx].number),
    );
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="region-layout">
    <div class="area-main">
      <RegionCanvas
        ref="canvas"
        :task="task"
        :idx="idx"
        v-model="points"
        :busy="busy"
        @moving="moving = $event"
      />
      <div class="area-help">
        <small>{{
          tr('拖动四角校正透视。选中角点后，用方向键微调，按住 Shift 每次移动 5 像素。')
        }}</small>
        <small>{{ tr('滚轮缩放 · Alt 拖动平移') }}</small>
      </div>
    </div>
    <div class="area-form">
      <div class="row">
        <select
          :aria-label="tr('选区操作')"
          :value="idx"
          :disabled="busy"
          @change="select(Number(($event.target as HTMLSelectElement).value))"
        >
          <option value="-1">{{ tr('补录新车牌') }}</option>
          <option v-for="p in task.plates" :key="p.idx" :value="p.idx">
            {{
              tr(
                '调整 {0} · {1}{2}',
                String(p.idx + 1).padStart(2, '0'),
                displayNumber(p.number),
                p.decision === 'ignored' ? tr('（已忽略）') : '',
              )
            }}
          </option>
        </select>
        <button class="icon" :title="tr('放大选区')" :disabled="!points.length" @click="canvas?.focus()">
          <Focus />
        </button>
      </div>
      <div class="area-layout-choice">
        <button
          v-for="name in ['单层', '双层']"
          :key="name"
          :class="{ on: layout === name }"
          :disabled="busy"
          @click="layout = name"
        >
          {{ tr('{0}车牌', tr(name)) }}
        </button>
      </div>
      <div class="area-preview" aria-live="polite">
        <div v-if="preview" class="area-detected">
          <img :src="preview.crop" :alt="tr('选区校正裁图')" />
          <div class="row">
            <strong>{{ displayNumber(preview.number) }}</strong><small
              >{{ tr(preview.color) }} ·
              {{ preview.chars.length ? percent(preview.ocr) : tr('无读数') }}</small
            >
          </div>
        </div>
        <template v-else-if="error"
          ><AlertCircle /><span>{{ error }}</span></template
        >
        <template v-else-if="reading"
          ><LoaderCircle class="spin" /><span>{{ tr('正在识别选区') }}</span></template
        >
        <template v-else
          ><ScanLine /><span>{{
            moving ? tr('松开后自动识别') : tr('框选后在这里预览')
          }}</span></template
        >
      </div>
      <div v-if="preview?.overlap != null" class="area-overlap">
        <span>{{ tr('与第 {0} 项重叠，请避免重复计入档案。', preview.overlap + 1) }}</span>
        <button class="link" @click="select(preview.overlap, true)">
          {{ tr('改为调整第 {0} 项', preview.overlap + 1) }}<ChevronRight />
        </button>
      </div>
      <form @submit.prevent="save">
        <label
          ><span class="row"
            >{{ tr('确认号码') }}<span class="grow"></span
            ><button
              v-if="preview?.number && number !== preview.number"
              type="button"
              class="link"
              @click="
                number = preview.number;
                touched = false;
              "
            >
              {{ tr('采用本次读数') }}
            </button></span
          >
          <input
            class="input"
            type="text"
            v-model="number"
            maxlength="16"
            required
            autocomplete="off"
            :aria-label="tr('选区确认号码')"
            :placeholder="tr('可手动输入或修正')"
            :disabled="busy"
            @input="touched = true"
          />
        </label>
        <label
          >{{ tr('复核备注')
          }}<textarea
            v-model="note"
            :disabled="busy"
            rows="2"
            maxlength="200"
            :placeholder="tr('可选，记录调整依据')"
          ></textarea>
        </label>
        <div v-if="current" class="area-restore row">
          <button type="button" class="link" :disabled="busy" @click="restore(current)">
            {{ tr('还原当前选区') }}
          </button>
          <button v-if="previous" type="button" class="link" :disabled="busy" @click="restore(previous)">
            {{ tr('载入最初选区') }}
          </button>
        </div>
        <small v-if="task.sample">{{ tr('确认后会将示例一并存入任务中心。') }}</small>
        <small v-else-if="current?.decision === 'ignored'">{{
          tr('保存后此项将恢复为有效记录。')
        }}</small>
        <small v-else>{{
          current
            ? tr('保留旧裁图和复核历史，遮挡会覆盖新旧区域。')
            : tr('手动定位会计入档案，检测分数留空。')
        }}</small>
        <footer>
          <button type="button" class="button button--outline" :disabled="busy" @click="closeDialog">
            {{ tr('取消') }}
          </button>
          <button class="button button--primary" :disabled="!canSave">
            <LoaderCircle v-if="busy" class="spin" /><Check v-else />{{
              current ? tr('确认调整') : tr('确认补录')
            }}
          </button>
        </footer>
      </form>
    </div>
  </div>
</template>
