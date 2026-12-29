<script setup lang="ts">
import { tr } from '../lib/i18n';

import { ref, computed } from 'vue';
import type { Task, Plate, Change } from '../lib/types';
import { asset, crop, decision, date, stamp, percent, displayNumber, positionSource } from '../lib/api';
import { review, modal, ui, showVehicle, warn, closeDialog } from '../lib/workspace';
import { Check, SquarePen, Scan, CarFront } from '@lucide/vue';
const props = defineProps<{ task: Task; plate: Plate }>();
const number = ref(props.plate.number),
  note = ref(props.plate.note);
const busy = ref(false);
const revisions = computed(
  () => props.task.regionHistory?.filter((r) => r.idx === props.plate.idx) || [],
);
const history = computed(() => props.task.reviews?.filter((r) => r.idx === props.plate.idx) || []);
async function submit(action: Change['decision']) {
  if (busy.value) return;
  busy.value = true;
  try {
    const p = props.plate;
    await review(props.task, [
      {
        idx: p.idx,
        version: p.version,
        number: number.value.trim(),
        note: note.value.trim(),
        decision: action,
      },
    ]);
    if (ui.editPlate === p) closeDialog();
  } catch (e) {
    warn(e);
  } finally {
    busy.value = false;
  }
}
</script>
<template>
  <div class="zoomed-crop"><img :src="crop(plate)" :alt="tr('车牌放大图')" /></div>
  <div class="row">
    <strong class="plate-number">{{ displayNumber(plate.original) }}</strong><span class="tag"
      >{{ tr(plate.color) }} · {{ tr(plate.layout) }}</span
    ><span class="tag" :class="plate.decision">{{ decision[plate.decision] }}</span>
  </div>
  <div v-if="plate.chars?.length" class="char-list">
    <span v-for="(c, i) in plate.chars" :key="i" :class="{ uncertain: c < 0.8 }"
      >{{ plate.original[i] }}<small>{{ percent(c) }}</small></span
    >
  </div>
  <small v-if="plate.reasons.length" class="caution">{{
    plate.reasons.map((r) => tr(r)).join(' · ')
  }}</small>
  <div class="variants" v-if="plate.variants?.length">
    <small>{{ tr('同一轨迹的读数 · 共 {0} 帧', plate.hits) }}</small>
    <div class="variant-rows">
      <button
        v-for="(v, i) in plate.variants"
        :key="v.number"
        :class="{ picked: v.number === number }"
        :disabled="ui.dialog !== 'edit' || !v.number"
        @click="number = v.number"
      >
        <img
          v-if="v.frame !== undefined && plate.variants.length > 1"
          :src="asset(task, 'variant-' + plate.idx + '-' + i + '.jpg')"
          loading="lazy"
          :alt="tr('该读数对应的裁图')"
        />
        <span
          >{{ v.number || tr('未识别') }} × {{ v.hits
          }}<small v-if="v.at != null">{{
            tr('{0} · 第 {1} 帧', stamp(v.at, true), (v.frame || 0) + 1)
          }}</small></span
        >
        <Check v-if="number === v.number" />
      </button>
    </div>
  </div>
  <form v-if="ui.dialog === 'edit'" @submit.prevent="submit('confirmed')">
    <label
      >{{ tr('复核号码')
      }}<input
        class="input"
        type="text"
        v-model="number"
        data-focus
        required
        :aria-label="tr('复核号码')"
        autocomplete="off"
        maxlength="16"
        @focus="($event.target as HTMLInputElement).select()"
    /></label>
    <label
      >{{ tr('备注')
      }}<textarea
        v-model="note"
        rows="2"
        maxlength="200"
        :placeholder="tr('可选，记录修正依据')"
      ></textarea>
    </label>
    <small v-if="task.sample">{{ tr('确认或忽略后，此示例会保存到任务中心。') }}</small>
    <footer>
      <button class="button button--outline" type="button" :disabled="busy" @click="submit('ignored')">
        {{ tr('忽略此项') }}
      </button>
      <button class="button button--primary" :disabled="busy || !number.trim()">
        <Check />{{ tr('确认并保存') }}
      </button>
    </footer>
  </form>
  <template v-else>
    <dl class="details">
      <dt>{{ tr('当前号码') }}</dt>
      <dd>{{ plate.number || tr('未识别') }}</dd>
      <dt>{{ tr('定位来源') }}</dt>
      <dd>{{ positionSource(plate) }}</dd>
      <dt>{{ tr('检测分数') }}</dt>
      <dd>{{ percent(plate.score) }}</dd>
      <dt>{{ tr('文字均分') }}</dt>
      <dd>{{ percent(plate.ocr) }}</dd>
      <dt>{{ tr('颜色分数') }}</dt>
      <dd>{{ percent(plate.colorScore) }}</dd>
      <dt>{{ tr('位置 (x₁,y₁,x₂,y₂)') }}</dt>
      <dd>{{ plate.box?.join(', ') }}</dd>
      <template v-if="plate.at !== undefined"
        ><dt>{{ tr('视频定位') }}</dt>
        <dd>{{ tr('{0} · 第 {1} 帧', stamp(plate.at, true), (plate.frame || 0) + 1) }}</dd></template
      >
    </dl>
    <button v-if="plate.number" class="button button--outline" @click="showVehicle(plate.number)">
      <CarFront />{{ tr('查看同号档案') }}
    </button>
    <button
      v-if="task.kind !== 'video' && task.width && plate.box"
      class="button button--outline"
      @click="modal('region', task, plate)"
    >
      <Scan />{{ tr('调整四角并重新识别') }}
    </button>
    <template v-if="revisions.length">
      <h3>{{ tr('选区调整前') }}</h3>
      <div class="region-prior row" v-for="r in revisions" :key="r.version">
        <img :src="crop(r.prior)" class="crop" :alt="tr('历史裁图')" />
        <div>
          <strong>{{ displayNumber(r.prior.number) }}</strong><small
            >{{ positionSource(r.prior) }} · {{ date(r.changed, true) }}</small
          >
        </div>
      </div>
    </template>
    <template v-if="history.length">
      <h3>{{ tr('复核历史') }}</h3>
      <div class="review-log" v-for="r in history" :key="r.version">
        <small>{{ date(r.reviewed, true) }} · {{ decision[r.decision] }}</small>
        <p>{{ r.number }} {{ r.note }}</p>
      </div>
    </template>
    <footer>
      <button
        class="button button--outline"
        v-if="plate.version"
        :disabled="busy"
        @click="submit('pending')"
      >
        {{ tr('恢复原读数') }}</button><button
        class="button button--primary"
        @click="modal('edit', task, plate)"
      >
        <SquarePen />{{ tr('复核与修正') }}
      </button>
    </footer>
  </template>
</template>
