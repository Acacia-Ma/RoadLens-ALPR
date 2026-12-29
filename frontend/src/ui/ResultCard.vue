<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed, ref } from 'vue';
import {
  Copy,
  Scan,
  BookPlus,
  Search,
  ZoomIn,
  SquarePen,
  Check,
  Undo2,
  ArrowUpRight,
  ChevronDown,
  Timer,
  AlertCircle,
} from '@lucide/vue';
import type { Plate, Task } from '../lib/types';
import { copy, modal, review, warn, editMember, memberIndex, showVehicle } from '../lib/workspace';
import PlateReadout from '../ui/PlateReadout.vue';
import { displayNumber, percent, stamp, positionSource } from '../lib/api';
const props = defineProps<{
  plate: Plate;
  task: Task;
  active: boolean;
  highlighted: boolean;
  showCharacters?: boolean;
}>();
import { eventOf } from '../lib/traffic';
const matched = computed(() => eventOf({ job: props.task, plate: props.plate }, memberIndex.value));
const emit = defineEmits<{ select: []; zoom: [] }>();
const saving = ref(false);
const expanded = ref<boolean>();
const more = computed(() => !!props.plate.chars?.length && (expanded.value ?? !!props.showCharacters));
const verified = computed(() => props.plate.decision !== 'pending');
async function check() {
  const p = props.plate;
  saving.value = true;
  try {
    await review(props.task, [
      { idx: p.idx, version: p.version, decision: verified.value ? 'pending' : 'confirmed' },
    ]);
  } catch (e) {
    warn(e);
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <article
    class="result"
    :data-plate-color="plate.color"
    :class="{ highlighted, 'is-selected': active, ignored: plate.decision === 'ignored' }"
    @click="emit('select')"
  >
    <div class="row result-title">
      <span class="ordinal mono">{{ String(plate.idx + 1).padStart(2, '0') }}</span>
      <button class="plate-number" :title="plate.number" :aria-pressed="active">
        {{ displayNumber(plate.number) }}
      </button>
      <button class="icon" :title="tr('复制号码')" v-if="plate.number" @click.stop="copy(plate.number)">
        <Copy />
      </button>
      <button
        class="icon inspect"
        :title="tr('查看识别详情')"
        @click.stop="modal('inspect', task, plate)"
      >
        <ArrowUpRight />
      </button>
    </div>
    <PlateReadout :plate="plate">
      <template #crop="{ src }">
        <button class="zoom-crop" :title="tr('放大车牌或还原画面 (D)')" @click.stop="emit('zoom')">
          <img class="crop" :src="src" :alt="tr('放大车牌 {0}', displayNumber(plate.number))" />
          <ZoomIn />
        </button>
      </template>
      <button
        v-if="matched.member && plate.decision !== 'ignored'"
        class="match-info"
        :data-kind="matched.group"
        @click.stop="editMember(plate.number)"
      >
        <span>{{ tr('{0} · 名单匹配', tr(matched.group)) }}</span><small class="ellipsis">{{
          matched.member.note
        }}</small>
      </button>
      <template #recognition>
        <button
          class="char-toggle"
          :style="{ '--score': percent(plate.ocr) }"
          :title="tr('查看各字符识别分数')"
          @click.stop="expanded = !more"
          :aria-expanded="more"
          :disabled="!plate.chars?.length"
        >
          {{ tr('文字均分') }} <strong>{{ percent(plate.ocr) }}</strong><ChevronDown
            v-if="plate.chars?.length"
            :class="{ flipped: more }"
          />
        </button>
      </template>
      <template #area>
        <button class="area-badge" @click.stop="modal('region', task, plate)">
          <Scan />{{ tr('{0} · 调整四角', positionSource(plate)) }}
        </button>
      </template>
    </PlateReadout>
    <div class="char-list" v-if="more" @click.stop>
      <span v-for="(c, i) in plate.chars" :key="i" :class="{ uncertain: c < 0.8 }"
        >{{ plate.original[i] }}<small>{{ Math.round(c * 100) }}%</small></span
      >
    </div>
    <button v-if="plate.hits" class="video-moment">
      <Timer />{{ tr('{0} · {1} 帧', stamp(plate.at, true), plate.hits) }}
    </button>
    <small v-if="plate.reasons.length && !verified" class="caution"
      ><AlertCircle />{{ plate.reasons.map((r) => tr(r)).join(' · ') }}</small
    >
    <small v-if="plate.number !== plate.original">{{
      tr('原读数 {0}', plate.original || tr('未读出'))
    }}</small>
    <div class="row result-foot" @click.stop>
      <button
        v-if="plate.number.length > 1"
        class="track-vehicle"
        :title="tr('在历史记录中查询此车牌')"
        @click="showVehicle(plate.number)"
      >
        <Search /><span>{{ tr('查车') }}</span>
      </button>
      <button
        v-if="plate.number.length > 1"
        :aria-label="matched.member ? tr('编辑名单') : tr('加入车辆名单')"
        :title="matched.member ? tr('编辑名单') : tr('加入车辆名单')"
        @click="editMember(plate.number)"
      >
        <BookPlus /><span>{{ tr('名单') }}</span>
      </button>
      <span class="grow"></span>
      <button class="edit" @click="modal('edit', task, plate)" :title="tr('复核或修正')">
        <SquarePen />{{ tr('修正') }}
      </button>
      <button
        class="verify"
        v-if="plate.number.length > 1 || verified"
        :disabled="saving"
        :title="
          verified
            ? tr('恢复模型读数并重置复核状态')
            : task.sample
              ? tr('保存示例并确认号码')
              : tr('确认号码')
        "
        @click="check"
      >
        <Undo2 v-if="verified" /><Check v-else />{{ verified ? tr('重置') : tr('确认') }}
      </button>
    </div>
  </article>
</template>
