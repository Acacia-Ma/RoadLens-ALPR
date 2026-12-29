<script setup lang="ts">
import { tr } from '../lib/i18n';
import { PRODUCT } from '../lib/api';

import { computed, ref } from 'vue';
import { ui } from '../lib/workspace';
import SearchField from './SearchField.vue';

const groups = [
  {
    title: tr('常用操作'),
    keys: [
      [tr('新建识别'), 'N'],
      [tr('搜索车牌、文件或功能'), 'Ctrl K'],
      [tr('搜索当前列表'), '/'],
      [tr('粘贴图片'), 'Ctrl V'],
      [tr('连选同页任务'), tr('Shift 点击')],
      [tr('在任务文件名上快速预览'), 'Space'],
      [tr('预览上一项 / 下一项'), '← / →'],
      [tr('从预览打开工作台'), 'Enter'],
      [tr('快捷键与帮助'), '?'],
      [tr('关闭弹窗或退出专注视图'), 'Esc'],
    ],
  },
  {
    title: tr('工作台'),
    keys: [
      [tr('上一个 / 下一个文件'), '[ / ]'],
      [tr('切换专注视图'), 'W'],
      [tr('展开或收起素材栏'), 'G'],
      [tr('还原结果栏宽度'), tr('双击分隔线')],
      [tr('上一个 / 下一个车牌'), '← / →'],
      [tr('框选识别或调整车牌框'), 'R'],
      [tr('试算或选取视频时段'), 'T'],
    ],
  },
  {
    title: tr('查看画面'),
    keys: [
      [tr('放大选中车牌或还原'), 'D'],
      [tr('放大 / 缩小'), '+ / −'],
      [tr('以指针为中心缩放'), tr('Ctrl 滚轮')],
      [tr('适应窗口'), '0'],
      [tr('全屏'), 'F'],
      [tr('切换原图与标注'), 'Space'],
    ],
  },
  {
    title: tr('视频'),
    keys: [
      [tr('播放 / 暂停'), 'Space'],
      [tr('上一帧 / 下一帧'), ', / .'],
      [tr('截帧 / 剪辑片段'), 'S / X'],
      [tr('剪辑或试算起点 / 终点'), 'I / O'],
      [tr('试算中后退或前进 5 秒'), 'Shift ← / →'],
      [tr('过线计数 / 区域分析'), 'C / Z'],
    ],
  },
  {
    title: tr('复核'),
    keys: [
      [tr('修正选中号码'), 'E'],
      [tr('连续复核中确认 / 忽略'), 'Enter / Alt I'],
      [tr('跳过 / 退回上一项'), tr('Alt → / Alt 退格')],
      [tr('还原模型读数'), 'Alt R'],
    ],
  },
];
const query = ref('');
const keyboard = matchMedia('(pointer: fine)').matches;
const visible = computed(() => {
  const q = query.value
    .toLowerCase()
    .trim()
    .replace(/\s*\+\s*(?=\w)/g, ' ');
  if (!q) return groups;
  return groups
    .map(({ title, keys }) => ({
      title,
      keys: keys.filter(
        ([name, hotkey]) =>
          (title + name).toLowerCase().includes(q) ||
          hotkey
            .toLowerCase()
            .split(' / ')
            .some((k) => k.includes(q)),
      ),
    }))
    .filter((g) => g.keys.length);
});
</script>

<template>
  <SearchField :placeholder="tr('搜索操作或按键')" v-model="query" :focus-on-open="keyboard" />
  <div class="help-source">
    <a
      class="product-credit"
      href="https://github.com/Acacia-Ma/RoadLens-ALPR"
      target="_blank"
      rel="noopener noreferrer"
      >{{ PRODUCT }} {{ ui.system?.version }}</a
    >
    <a href="/api/license" target="_blank" rel="noopener noreferrer">AGPL-3.0</a>
    <a href="/api/notices" target="_blank" rel="noopener noreferrer">{{ tr('版权与来源') }}</a>
    <a
      class="source-download"
      href="/api/source"
      download
      :title="tr('包含模型与字体，约 150 MiB，不含工作区记录')"
      >{{ tr('下载源码') }}</a
    >
  </div>
  <div v-if="visible.length" class="help-list">
    <section v-for="group in visible" :key="group.title" :aria-label="group.title">
      <h3>{{ group.title }}</h3>
      <div v-for="[action, shortcut] in group.keys" :key="action" class="row">
        <span>{{ action }}</span><kbd class="kbd">{{ shortcut }}</kbd>
      </div>
    </section>
    <section v-if="!query.trim()" class="help-tips">
      <h3>{{ tr('核对与分享') }}</h3>
      <p>
        {{
          tr(
            '检测分数反映车牌的位置是否可靠，文字均分是字符识别分数的平均值。高分也可能误读，请对照原图核实。',
          )
        }}
      </p>
      <p>{{ tr('遮挡导出只覆盖已检测区域。分享前请检查画面，必要时手动补画遮挡区。') }}</p>
    </section>
  </div>
  <p v-else role="status" class="help-none">{{ tr('没有匹配的操作，请换个关键词。') }}</p>
  <small
    >© 2026 RoadLens-ALPR contributors · {{ tr('可按 AGPL 第 3 版再分发。本程序不提供担保。') }}</small
  >
</template>
