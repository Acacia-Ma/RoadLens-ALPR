<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed } from 'vue';
import { stations } from '../lib/workspace';
import { gates, inputTime } from '../lib/traffic';
import type { Capture } from '../lib/types';
defineProps<{ hideTime?: boolean }>();
const entry = defineModel<Capture>({ required: true });
const time = computed({
  get: () => inputTime(entry.value.captured),
  set: (value: string) => {
    const ms = Date.parse(value);
    entry.value.captured = Number.isFinite(ms) ? ms : null;
  },
});
</script>
<template>
  <div class="capture-fields">
    <label
      >{{ tr('点位名称')
      }}<input
        class="input"
        list="known-stations"
        v-model.trim="entry.station"
        maxlength="40"
        :placeholder="tr('例如 东区停车场')"
    /></label>
    <datalist id="known-stations"><option v-for="s in stations" :key="s" :value="s"></option></datalist>
    <label
      >{{ tr('通行方向')
      }}<select v-model="entry.direction">
        <option v-for="(name, key) in gates" :key="key" :value="key">{{ name }}</option>
      </select></label
    >
    <label v-if="!hideTime" class="wide"
      >{{ tr('拍摄时间') }}
      <input
        class="input"
        type="datetime-local"
        v-model="time"
        step="1"
        min="1970-01-01T00:00:00"
        max="2099-12-31T23:59:59"
      />
    </label>
  </div>
</template>
