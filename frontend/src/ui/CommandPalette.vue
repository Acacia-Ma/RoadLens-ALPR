<script setup lang="ts">
import { tr, language } from '../lib/i18n';
import { pageNames, actionNames } from '../lib/commandNames';

import { computed, nextTick, ref, watch, onUnmounted, type Component } from 'vue';
import {
  Search,
  X,
  CornerDownLeft,
  CornerDownRight,
  Keyboard,
  Palette,
  Settings2,
  Plus,
  CarFront,
  Image,
  Film,
  Sun,
  Moon,
  ArrowUp,
  ArrowDown,
} from '@lucide/vue';
import { asset, date, includesText, label, searchJob } from '../lib/api';
import { normalizePlate } from '../lib/lookup';
import EmptyArt from './EmptyArt.vue';
import { pageIcons, sections } from '../lib/navigation';
import {
  dark,
  toggleTheme,
  closeDialog,
  importFiles,
  modal,
  navigate,
  openJob,
  showVehicle,
  ui,
  openDemo,
} from '../lib/workspace';

declare const __ROADLENS_SEARCH_LABELS__: Readonly<Record<string, string>>;

function command(source: string) {
  return {
    text: tr(source),
    alias: language.value === 'en' ? source : __ROADLENS_SEARCH_LABELS__[source],
  };
}

type Choice = {
  id: string;
  group: string;
  text: string;
  alias?: string;
  detail?: string;
  icon: Component;
  thumb?: string;
  key?: string;
  run: () => void;
};
const small = window.matchMedia('(max-width:445px)');
const compact = ref(small.matches);
function sync() {
  compact.value = small.matches;
}
small.addEventListener('change', sync);
onUnmounted(() => small.removeEventListener('change', sync));
const term = ref('');
const query = computed(() => term.value.trim());
const current = ref('');
const input = ref<HTMLInputElement>();
const scroller = ref<HTMLElement>();
const list = computed(() => {
  const q = query.value;
  const match = (text: string) => includesText(text, q);
  const results: Choice[] = [];
  const actions: Choice[] = [
    {
      id: 'create',
      group: tr('快捷操作'),
      ...command(actionNames.create),
      detail: tr('导入图片、视频或文件夹'),
      icon: Plus,
      key: 'N',
      run: () => importFiles([]),
    },
    {
      id: 'settings',
      group: tr('快捷操作'),
      ...command(actionNames.settings),
      detail: tr('检测阈值、模型与设备'),
      icon: Settings2,
      run: () => modal('settings'),
    },
    {
      id: 'appearance',
      group: tr('快捷操作'),
      ...command(actionNames.appearance),
      detail: tr('主题、强调色、侧栏与表格密度'),
      icon: Palette,
      run: () => modal('appearance'),
    },
    {
      id: 'theme',
      group: tr('快捷操作'),
      ...command(dark.value ? actionNames.light : actionNames.dark),
      icon: dark.value ? Sun : Moon,
      run: () => {
        toggleTheme();
        closeDialog();
      },
    },
    {
      id: 'help',
      group: tr('快捷操作'),
      ...command(actionNames.help),
      icon: Keyboard,
      key: '?',
      run: () => modal('help'),
    },
  ];
  const findPlate: Choice = {
    id: 'lookup-query',
    group: tr('查找车辆'),
    text: tr('以牌查车 · {0}', q),
    detail: tr('? 代替一位，* 代替多位'),
    icon: CarFront,
    run: () => showVehicle(q, false),
  };
  const plate = normalizePlate(q);
  const wildcard = /[?*]/.test(plate);
  if (wildcard) results.push(findPlate);
  let n = 0;
  for (const job of ui.jobs) {
    if (q && !searchJob(job, q)) continue;
    const numbers = job.plates.map((p) => p.number).filter(Boolean);
    const found = q ? job.plates.find((p) => p.number && match(p.number)) : undefined;
    const details = [
      found?.number || numbers.slice(0, 3).join(' / '),
      job.context?.station,
      date(job.created),
      job.state !== 'done' ? label[job.state] : '',
    ].filter(Boolean);
    results.push({
      id: 'task-' + job.id,
      group: q ? tr('任务') : tr('最近任务'),
      text: job.name,
      detail: details.join(' · '),
      icon: job.kind === 'video' ? Film : Image,
      thumb: job.state === 'done' ? asset(job, 'thumb.jpg') : undefined,
      run: () => openJob(job, found?.idx),
    });
    if (++n === (q ? 12 : 3)) break;
  }
  results.push(
    ...actions.filter(
      (a) =>
        match([a.text, a.alias, a.detail, a.key === '?' ? '?' : ''].join(' ')) &&
        !(a.id === 'create' && ui.uploading),
    ),
  );
  for (const section of sections) {
    const group = match(section.name) || match(__ROADLENS_SEARCH_LABELS__[section.name]);
    for (const id of section.items) {
      const page = command(pageNames[id]);
      if (group || match(page.text) || match(page.alias) || match(id)) {
        results.push({
          id: 'page-' + id,
          group: tr(section.name),
          ...page,
          icon: pageIcons[id],
          run: () => navigate(id),
        });
      }
    }
  }
  for (const demo of ui.system?.examples || []) {
    if (match(demo.name) || match(tr('{0} 示例素材', tr(demo.name))))
      results.push({
        id: 'demo-' + demo.id,
        group: tr('示例素材'),
        text: tr(demo.name),
        detail: demo.synthetic ? tr('AI 合成示例') : undefined,
        icon: demo.kind === 'video' ? Film : Image,
        thumb: '/api/examples/' + demo.id + '?thumb=1',
        run: () => openDemo(demo.id),
      });
  }
  // Page names and long filenames should not turn into nonsensical vehicle searches.
  if (
    !wildcard &&
    plate.length <= 12 &&
    (/^[\p{Script=Han}]?[A-Z0-9]+[\p{Script=Han}]?$/u.test(plate) || /^\p{Script=Han}$/u.test(plate))
  )
    results.push(findPlate);
  if (q) {
    const exact = results.findIndex(
      (item) =>
        !item.id.startsWith('task-') &&
        (item.text.toLowerCase() === q.toLowerCase() || item.alias?.toLowerCase() === q.toLowerCase()),
    );
    if (exact > 0 && !wildcard) results.unshift(...results.splice(exact, 1));
  }
  return results;
});
const active = computed<Choice | undefined>(
  () => list.value.find((o) => o.id === current.value) ?? list.value[0],
);
const optionId = (v: Choice) => 'choice-' + v.id;
watch(query, () => {
  current.value = '';
  if (scroller.value) scroller.value.scrollTop = 0;
});
function select(e: KeyboardEvent) {
  if (e.isComposing || e.keyCode === 229 || !active.value) return;
  if (e.key === 'Enter') {
    e.preventDefault();
    active.value.run();
    return;
  }
  const shift = e.key === 'ArrowDown' ? 1 : e.key === 'ArrowUp' ? -1 : 0;
  if (!shift) return;
  e.preventDefault();
  const all = list.value;
  current.value = all[(all.indexOf(active.value) + shift + all.length) % all.length].id;
  void nextTick(() => {
    if (active.value)
      document.getElementById(optionId(active.value))?.scrollIntoView({ block: 'nearest' });
  });
}
</script>
<template>
  <div class="command-line">
    <Search />
    <input
      class="input"
      data-focus
      ref="input"
      type="text"
      :aria-label="tr('搜索工作空间')"
      role="combobox"
      aria-autocomplete="list"
      aria-expanded="true"
      aria-controls="workspace-choices"
      :aria-activedescendant="active && optionId(active)"
      autocomplete="off"
      :placeholder="compact ? tr('车牌、文件、备注或功能') : tr('输入车牌号码、文件名、备注或页面名')"
      v-model="term"
      @keydown="select"
    />
    <button
      v-if="term"
      class="icon"
      :title="tr('清空搜索')"
      @click="
        term = '';
        input?.focus();
      "
    >
      <X />
    </button>
    <button class="command-close" type="button" :aria-label="tr('关闭搜索')" @click="closeDialog">
      <kbd class="kbd">Esc</kbd>
    </button>
  </div>
  <div
    class="command-items"
    role="listbox"
    :aria-label="tr('匹配项')"
    id="workspace-choices"
    ref="scroller"
  >
    <div v-if="!list.length" class="empty" role="presentation">
      <EmptyArt kind="search" /><strong>{{ tr('找不到匹配项') }}</strong>
      <span>{{ tr('试试部分车牌号、文件名、备注或功能名称。') }}</span>
    </div>
    <template v-for="(item, i) in list" :key="item.id">
      <h3 v-if="list[i - 1]?.group !== item.group" role="presentation">{{ item.group }}</h3>
      <button
        type="button"
        tabindex="-1"
        role="option"
        :id="optionId(item)"
        :aria-selected="active?.id === item.id"
        @mousemove="current = item.id"
        @mousedown.prevent
        @click="item.run()"
      >
        <i :class="{ withImage: !!item.thumb }"
          ><component :is="item.icon" /><img
            v-if="item.thumb"
            alt=""
            :src="item.thumb"
            loading="lazy"
            @error="($event.target as HTMLImageElement).hidden = true"
        /></i>
        <span class="ellipsis"
          >{{ item.text }}<small v-if="item.detail" class="ellipsis">{{ item.detail }}</small></span
        >
        <kbd class="kbd" v-if="item.key">{{ item.key }}</kbd>
        <CornerDownLeft v-if="active?.id === item.id" /><CornerDownRight v-else />
      </button>
    </template>
  </div>
  <div class="command-foot">
    <kbd class="kbd"><ArrowUp /></kbd><kbd class="kbd"><ArrowDown /></kbd>{{ tr('选择') }}
    <kbd class="kbd"><CornerDownLeft /></kbd>{{ tr('打开') }} <span class="grow"></span
    ><span aria-live="polite">{{
      query ? tr('{0} 个匹配项', list.length) : tr('支持搜索功能和内置示例')
    }}</span>
  </div>
</template>
