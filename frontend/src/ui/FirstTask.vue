<script setup lang="ts">
import { tr } from '../lib/i18n';

import { computed } from 'vue';
import { ArrowUpRight, Film, FolderPlus, Image } from '@lucide/vue';
import { importFiles, openDemo, ui } from '../lib/workspace';

const props = defineProps<{ page: 'queue' | 'library' | 'review' | 'stats' | 'visits' | 'lookup' }>();
const lessons = computed(() => ({
  queue: {
    sample: 'avenue',
    title: tr('还没有识别任务'),
    description: tr('导入图片或视频后，可以在这里看进度、调整顺序，或批量导出结果。'),
  },
  library: {
    sample: 'crossing',
    title: tr('建立车牌档案'),
    description: tr('保存识别结果后，就能按车牌、文件名或备注查找记录，点开裁图核对原始画面。'),
  },
  review: {
    sample: 'clip',
    title: tr('核对有分歧的读数'),
    description: tr('同一辆车在不同帧可能有多个读数。用这段行车视频查看候选号码，再逐条确认。'),
  },
  stats: {
    sample: 'street',
    title: tr('查看每日识别趋势'),
    description: tr(
      '保存一份任务后，查看有效车牌数和复核进度。点击日期、车牌颜色或来源，可查到对应记录。',
    ),
  },
  visits: {
    sample: 'electric',
    title: tr('记录车辆进出'),
    description: tr('导入时填写点位、方向和拍摄时间，也可以保存后再补录。同一地点的进出记录可以配对。'),
  },
  lookup: {
    sample: 'avenue',
    title: tr('按车牌追溯记录'),
    description: tr('保存识别结果后，用完整号码或记得的几个字符，查找同一辆车出现过的画面。'),
  },
}));
const lesson = computed(() => lessons.value[props.page]);
const sample = computed(() => ui.system?.examples.find((e) => e.id === lesson.value.sample));
function preview() {
  if (!sample.value) return;
  ui.sampleOrigin = { page: props.page, slug: sample.value.id };
  openDemo(sample.value.id);
}
</script>

<template>
  <div class="first-task">
    <button
      v-if="sample"
      class="sample-frame"
      @click="preview"
      :aria-label="tr('预览{0}示例', tr(sample.name))"
    >
      <img :src="'/api/examples/' + sample.id + '?thumb=1'" alt="" />
      <span
        ><Film v-if="sample.kind === 'video'" /><Image v-else />{{ tr(sample.name) }} ·
        {{ sample.synthetic ? tr('合成示例') : tr('示例') }}</span
      >
    </button>
    <div class="first-instructions">
      <h2>{{ lesson.title }}</h2>
      <p>{{ lesson.description }}</p>
      <div class="first-actions">
        <button class="button button--primary" @click="importFiles([])">
          <FolderPlus />{{ tr('导入文件') }}
        </button>
        <button v-if="sample" class="button button--outline" @click="preview">
          {{ tr('打开示例') }}<ArrowUpRight />
        </button>
      </div>
      <small v-if="sample">{{ tr('示例仅在保存后加入任务。') }}</small>
    </div>
  </div>
</template>

<style scoped>
.first-task {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: clamp(24px, 3.5vw, 50px);
  min-height: clamp(300px, 43dvh, 450px);
  padding: clamp(26px, 4vw, 58px);
  text-align: left;
}
.sample-frame {
  position: relative;
  width: min(41%, 310px);
  aspect-ratio: 16/9;
  background: var(--paper-dark);
  border-radius: 9px;
  isolation: isolate;
}
.sample-frame img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  border-radius: inherit;
}
.sample-frame span {
  position: absolute;
  left: 10px;
  bottom: 10px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: #161719dd;
  color: white;
  padding: 4px 8px;
  font-size: 12px;
  border-radius: 5px;
}
.sample-frame svg {
  width: 14px;
  height: 14px;
}
.first-instructions {
  max-width: 360px;
}
.first-instructions h2 {
  font-weight: 635;
  font-size: 19px;
  letter-spacing: -0.3px;
}
.first-instructions p {
  margin: 8px 0 18px;
  line-height: 1.8;
  font-size: 13.5px;
  color: var(--sub);
}
.first-actions {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-wrap: wrap;
}
.first-instructions small {
  display: block;
  margin-top: 12px;
  color: var(--sub);
  font-size: 12px;
}
@media (max-width: 740px) {
  .first-task {
    flex-direction: column;
    gap: 20px;
    padding: 24px 16px;
  }
  .sample-frame,
  .first-instructions {
    width: min(100%, 350px);
  }
  .first-instructions h2 {
    font-size: 17px;
  }
  .first-actions .button {
    flex: 1;
    padding-inline: 8px;
  }
}
</style>
