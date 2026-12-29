<script setup lang="ts">
import { language, loadingLanguage, setLanguage, tr } from './lib/i18n';

import { computed, onMounted, onUnmounted, ref, watch, nextTick } from 'vue';
import { pageIcons, sections } from './lib/navigation';
import {
  X,
  Sun,
  Moon,
  Plus,
  Languages,
  PanelLeft,
  Search,
  Menu,
  Settings2,
  Keyboard,
  TriangleAlert,
  ArrowUpFromLine,
  LoaderCircle,
  ChevronRight,
  ChevronDown,
  Cpu,
} from '@lucide/vue';
import {
  boot,
  warn,
  dark,
  toggleTheme,
  archive,
  memberIndex,
  closeDialog,
  engine,
  importFiles,
  modal,
  navigate,
  pendingReview,
  running,
  ui,
} from './lib/workspace';
import { PRODUCT, titles } from './lib/api';
import type { Page } from './lib/types';
import Workbench from './views/Workbench.vue';
import Camera from './views/Camera.vue';
import Inbox from './views/Inbox.vue';
import Storage from './views/Storage.vue';
import Jobs from './views/Jobs.vue';
import Library from './views/Library.vue';
import Lookup from './views/Lookup.vue';
import Statistics from './views/Statistics.vue';
import Overlay from './ui/Overlay.vue';
import NoticeToast from './ui/NoticeToast.vue';
import ActionPrompt from './ui/ActionPrompt.vue';
import { confirmation, answer } from './lib/confirmation';
import BundleStatus from './ui/BundleStatus.vue';
import QueueControl from './ui/QueueControl.vue';
import Registry from './views/Registry.vue';
import Visits from './views/Visits.vue';
import Flow from './views/Flow.vue';
import Bench from './views/Bench.vue';
import { passages } from './lib/traffic';

const small = window.matchMedia('(max-width: 1130px)');
const mobile = window.matchMedia('(max-width: 920px)');
const isSmall = ref(small.matches);
const isMobile = ref(mobile.matches);
const menuButton = ref<HTMLButtonElement>();
const drawer = ref<HTMLElement>();
const expanded = computed(() => (isSmall.value ? ui.sidebar : !ui.collapsed));
const compact = computed(() => !expanded.value && !isMobile.value);
const hint = ref<{ button: Element; text: string; top: number } | null>(null);
function navHint(event: PointerEvent | FocusEvent) {
  if (!compact.value || ('pointerType' in event && event.pointerType === 'touch')) return;
  const button = event.target instanceof Element ? event.target.closest('button[aria-label]') : null;
  setHint(button);
}
function setHint(button: Element | null) {
  const text = button?.getAttribute('aria-label');
  if (!button || !text) {
    hint.value = null;
    return;
  }
  const box = button.getBoundingClientRect();
  hint.value = { button, text, top: Math.max(24, Math.min(innerHeight - 24, box.top + box.height / 2)) };
}
// Tabbing to a button outside a short sidebar scrolls it into view after focusin.
function alignHint() {
  const button = hint.value?.button;
  if (!button) return;
  const box = button.getBoundingClientRect();
  const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
  setHint(button.contains(hit) && button.matches(':focus-visible, :hover') ? button : null);
}
async function toggleLanguage() {
  try {
    await setLanguage(language.value === 'en' ? 'zh' : 'en');
  } catch {
    warn(tr('载入英文界面失败，请检查本机服务后重试。'));
  }
}
const languageHint = computed(() => (language.value === 'en' ? '切换到中文' : 'Switch to English'));
watch(
  () => titles[ui.page],
  (title) => {
    document.title = title + ' · ' + PRODUCT;
  },
  { immediate: true },
);
watch(
  [compact, language, () => ui.dialog, () => ui.page, () => ui.focusDesk],
  () => (hint.value = null),
);
watch([() => ui.dialog, () => ui.page, () => ui.route], () => answer(false), { flush: 'sync' });
watch(confirmation, (question) => {
  if (question) {
    dragging.value = false;
    hint.value = null;
  }
});
function syncMenu() {
  ui.sidebar = false;
  isSmall.value = small.matches;
  isMobile.value = mobile.matches;
}
watch(
  () => ui.sidebar,
  async (open) => {
    await nextTick();
    if (open) {
      drawer.value?.querySelector<HTMLButtonElement>('[aria-current="page"]')?.focus();
    } else if (!ui.dialog) {
      menuButton.value?.focus({ preventScroll: true });
    }
  },
);
// Keep one return target even when a command opens a second dialog.
let returnFocus: HTMLElement | null = null;
watch(
  () => ui.dialog,
  async (kind, previous) => {
    if (kind && !previous) {
      const active = document.activeElement;
      returnFocus = active instanceof HTMLElement && active !== document.body ? active : null;
      return;
    }
    if (kind) return;
    await nextTick();
    if (ui.dialog || ui.sidebar) return;
    const target = returnFocus;
    returnFocus = null;
    if (target && isSmall.value && drawer.value?.contains(target))
      menuButton.value?.focus({ preventScroll: true });
    else if (target?.isConnected && !target.matches(':disabled') && target.getClientRects().length)
      target.focus({ preventScroll: true });
    else focusMain();
  },
);
function menuTab(event: KeyboardEvent) {
  if (!ui.sidebar || event.key !== 'Tab') return;
  const buttons = drawer.value?.querySelectorAll<HTMLButtonElement>('button:not([disabled])');
  if (!buttons?.length) return;
  const first = buttons[0],
    last = buttons[buttons.length - 1];
  if (document.activeElement === (event.shiftKey ? first : last)) {
    event.preventDefault();
    (event.shiftKey ? last : first).focus();
  }
}
const dragging = ref(false);
const alerts = computed(
  () =>
    passages(archive.value, memberIndex.value).filter((e) => e.group === '关注' && !e.plate.handled)
      .length,
);
const count = (p: Page) =>
  p === 'visits'
    ? alerts.value
    : p === 'review'
      ? pendingReview.value.length
      : p === 'queue'
        ? running.value.length
        : 0;
function navName(page: Page) {
  const total = count(page);
  if (!total) return titles[page];
  const note =
    page === 'review' ? tr('条待复核') : page === 'visits' ? tr('条待处理提醒') : tr('个进行中的任务');
  return `${titles[page]} · ${total} ${note}`;
}
const hardware = computed(() =>
  engine.value?.device?.startsWith('cuda')
    ? 'GPU · CUDA'
    : engine.value?.device
      ? 'CPU'
      : tr('本地推理'),
);
const badWeights = computed(
  () => !!engine.value && Object.values(engine.value.weights).some((m) => !m.valid),
);
function focusMain() {
  document.getElementById('workspace')?.focus({ preventScroll: true });
}
const status = computed(() => {
  if (!ui.online) return tr('服务离线');
  if (!engine.value) return tr('连接中');
  if (badWeights.value) return tr('权重异常');
  return { idle: tr('权重就绪'), loading: tr('加载模型'), ready: hardware.value, error: tr('加载失败') }[
    engine.value.state
  ];
});
function toggleMenu() {
  if (small.matches) ui.sidebar = !ui.sidebar;
  else ui.collapsed = !ui.collapsed;
}
function keys(e: KeyboardEvent) {
  if (confirmation.value || e.isComposing || e.keyCode === 229) return;
  const typing = (e.target as HTMLElement)?.matches('input,textarea,select,[contenteditable]');
  if (e.key === 'Escape') {
    hint.value = null;
    if (ui.tuning) {
      ui.tuning = false;
      return;
    }
    if (ui.dialog) closeDialog();
    ui.sidebar = false;
    dragging.value = false;
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    if (!ui.dialog) modal('search');
    return;
  }
  if (typing || ui.sidebar || ui.dialog || e.altKey || e.ctrlKey || e.metaKey) return;
  if (e.key === '/' && !e.repeat) {
    const input = document.querySelector<HTMLInputElement>(
      '#workspace .search-field__input:not(:disabled)',
    );
    if (input?.getClientRects().length) {
      e.preventDefault();
      input.focus();
      input.select();
    }
    return;
  }
  if (!e.repeat && (e.key === '?' || e.key.toLowerCase() === 'n')) {
    // The dialog can focus its search field before this key's input event fires.
    e.preventDefault();
    if (e.key === '?') modal('help');
    else importFiles([]);
  }
}
function drag(e: DragEvent) {
  if (!e.dataTransfer?.types.includes('Files')) return;
  e.preventDefault();
  if (!confirmation.value && !ui.tuning && (!ui.dialog || ui.dialog === 'import')) dragging.value = true;
}
function drop(e: DragEvent) {
  e.preventDefault();
  dragging.value = false;
  if (confirmation.value || ui.tuning || (ui.dialog && ui.dialog !== 'import')) return;
  const files = Array.from(e.dataTransfer?.files || []);
  if (files.length) importFiles(files);
}
function paste(e: ClipboardEvent) {
  if (confirmation.value || ui.dialog || (e.target as Element)?.matches('input,textarea')) return;
  const files = Array.from(e.clipboardData?.files || []).filter((f) => f.type.startsWith('image/'));
  if (files.length) importFiles(files);
}
function leave(e: DragEvent) {
  if (!e.relatedTarget) dragging.value = false;
}
onMounted(() => {
  void boot();
  for (const device of [small, mobile]) device.addEventListener('change', syncMenu);
  window.addEventListener('resize', alignHint);
  window.addEventListener('keydown', keys);
  window.addEventListener('dragover', drag);
  window.addEventListener('dragleave', leave);
  window.addEventListener('drop', drop);
  window.addEventListener('paste', paste);
});
onUnmounted(() => {
  answer(false);
  for (const device of [small, mobile]) device.removeEventListener('change', syncMenu);
  window.removeEventListener('resize', alignHint);
  window.removeEventListener('keydown', keys);
  window.removeEventListener('dragover', drag);
  window.removeEventListener('dragleave', leave);
  window.removeEventListener('drop', drop);
  window.removeEventListener('paste', paste);
});
</script>

<template>
  <div class="app" :class="{ compact, drawer: ui.sidebar, 'focus-view': ui.focusDesk }">
    <a
      class="skip-link"
      v-if="!ui.sidebar && !ui.dialog && !ui.focusDesk"
      href="#workspace"
      @click.prevent="focusMain"
      >{{ tr('跳至主要内容') }}</a
    >
    <div v-if="ui.sidebar" class="scrim" @click="ui.sidebar = false"></div>
    <aside
      ref="drawer"
      id="navigation"
      class="sidebar"
      :inert="!!ui.dialog || (isMobile && !ui.sidebar)"
      @keydown="menuTab"
      @pointerover="navHint"
      @pointerleave="hint = null"
      @focusin="navHint"
      @focusout="hint = null"
      @click.capture="hint = null"
      @scroll.capture="alignHint"
      :role="ui.sidebar ? 'dialog' : undefined"
      :aria-modal="ui.sidebar || undefined"
      :aria-label="tr('主导航')"
    >
      <div class="brand-row">
        <button class="brand" :aria-label="tr('RoadLens-ALPR 主页')" @click="navigate('desk')">
          <svg class="brand-mark" viewBox="0 0 40 40" aria-hidden="true" fill="none">
            <rect width="40" height="40" rx="11" fill="var(--brand-tile)" />
            <path
              d="M8 16V9h7m10 0h7v7m0 8v7h-7m-10 0H8v-7"
              stroke="white"
              stroke-width="2.6"
              stroke-linejoin="round"
            />
            <path d="M12 27 19 13h4l-7 14z" fill="var(--brand-stripe)" />
            <path d="m20 27 7-14h3l-7 14z" fill="white" />
          </svg>
          <span class="brand-name">RoadLens<b>-ALPR</b></span>
        </button>
        <button v-if="ui.sidebar" class="icon" :title="tr('关闭导航')" @click="ui.sidebar = false">
          <X />
        </button>
      </div>
      <div class="nav-body">
        <nav v-for="group in sections" :key="group.name" :aria-label="tr(group.name)">
          <h3>{{ tr(group.name) }}</h3>
          <button
            v-for="id in group.items"
            :key="id"
            :class="{ active: ui.page === id }"
            :aria-current="ui.page === id ? 'page' : undefined"
            :title="compact ? undefined : titles[id]"
            :aria-label="navName(id)"
            @click="navigate(id)"
          >
            <component :is="pageIcons[id]" /><span>{{ titles[id] }}</span>
            <b v-if="count(id)" :class="{ alert: id === 'visits' }">{{
              count(id) > 999 ? '999+' : count(id)
            }}</b>
          </button>
        </nav>
      </div>
      <nav class="utilities" :aria-label="tr('帮助和设置')">
        <button
          :title="compact ? undefined : tr('快捷键与帮助')"
          :aria-label="tr('快捷键与帮助')"
          @click="modal('help')"
        >
          <Keyboard /><span>{{ tr('快捷键与帮助') }}</span
          ><kbd class="kbd">?</kbd>
        </button>
        <button
          :title="compact ? undefined : tr('识别设置')"
          :aria-label="tr('识别设置')"
          @click="modal('settings')"
        >
          <Settings2 /><span>{{ tr('识别设置') }}</span>
        </button>
      </nav>
      <button
        class="model-block"
        :title="compact ? undefined : tr('查看模型与设备')"
        :aria-label="'YOLO26s · ' + status + tr(' · 查看模型与设备')"
        @click="modal('settings')"
      >
        <i
          ><Cpu /><i
            class="led"
            :class="{
              ok: ui.online && engine?.state === 'ready' && !badWeights,
              error: !ui.online || engine?.state === 'error' || badWeights,
            }"
          ></i
        ></i>
        <span
          ><strong>YOLO26s</strong><small>{{ status }}</small></span
        >
        <ChevronRight />
      </button>
    </aside>
    <div v-if="compact && hint" class="nav-hint" aria-hidden="true" :style="{ top: hint.top + 'px' }">
      {{ hint.text }}
    </div>
    <section class="app-main" :inert="ui.sidebar || !!ui.dialog">
      <header class="appbar">
        <button
          ref="menuButton"
          class="icon sidebar-toggle"
          :title="tr('切换导航')"
          aria-controls="navigation"
          :aria-expanded="expanded"
          @click="toggleMenu"
        >
          <PanelLeft class="desktop" /><Menu class="mobile" />
        </button>
        <h1>{{ titles[ui.page] }}</h1>
        <button
          class="quick-search"
          :title="tr('全局搜索')"
          :aria-label="tr('全局搜索')"
          aria-keyshortcuts="Control+k Meta+k"
          @click="modal('search')"
        >
          <Search /><span>{{ tr('搜索车牌、文件或功能') }}</span
          ><kbd class="kbd">Ctrl K</kbd>
        </button>
        <button
          class="language-switch"
          type="button"
          :title="languageHint"
          :aria-label="languageHint"
          :lang="language === 'en' ? 'zh-CN' : 'en'"
          :disabled="loadingLanguage"
          @click="toggleLanguage"
        >
          <Languages aria-hidden="true" />
          <span>{{ language === 'en' ? '中文' : 'English' }}</span>
          <small aria-hidden="true">{{ language === 'en' ? '中' : 'EN' }}</small>
        </button>
        <div class="theme-actions">
          <button
            class="icon theme"
            :title="tr('切换明暗主题')"
            :aria-pressed="dark"
            @click="toggleTheme"
          >
            <Sun v-if="dark" /><Moon v-else />
          </button>
          <button
            class="icon theme-more"
            :title="tr('外观设置')"
            aria-haspopup="dialog"
            :aria-expanded="ui.dialog === 'appearance'"
            @click="modal('appearance')"
          >
            <ChevronDown />
          </button>
        </div>
        <button
          class="button button--primary import"
          :title="tr('新建识别 (N)')"
          aria-keyshortcuts="n"
          @click="importFiles([])"
          :disabled="ui.uploading"
        >
          <LoaderCircle class="spin" v-if="ui.uploading" /><Plus v-else />
          <span>{{ ui.uploading ? tr('导入中') : tr('新建识别') }}</span>
        </button>
      </header>
      <main id="workspace" tabindex="-1">
        <div v-if="!ui.online" class="offline">
          <TriangleAlert />{{ tr('服务连接中断，正在重连。请确认本机服务正在运行。') }}
        </div>
        <QueueControl v-if="ui.booted && (ui.page === 'queue' || ui.schedule.paused)" />
        <div class="connecting" v-if="!ui.booted" role="status">
          <LoaderCircle class="spin" />{{ tr('正在连接本机服务') }}
        </div>
        <Workbench v-else-if="ui.page === 'desk'" />
        <Camera v-else-if="ui.page === 'camera'" />
        <Jobs v-else-if="ui.page === 'queue'" />
        <Library
          v-else-if="ui.page === 'library' || ui.page === 'review'"
          :review="ui.page === 'review'"
          :key="ui.page"
        />
        <Lookup v-else-if="ui.page === 'lookup'" />
        <Registry v-else-if="ui.page === 'registry'" /><Visits v-else-if="ui.page === 'visits'" />
        <Inbox v-else-if="ui.page === 'inbox'" />
        <Storage v-else-if="ui.page === 'storage'" />
        <Statistics v-else-if="ui.page === 'stats'" />
        <KeepAlive><Flow v-if="ui.booted && ui.page === 'flow'" /></KeepAlive>
        <KeepAlive><Bench v-if="ui.booted && ui.page === 'bench'" /></KeepAlive>
      </main>
    </section>
    <BundleStatus :inert="ui.sidebar || !!ui.dialog" />
    <Overlay v-if="ui.dialog" :key="ui.dialog" />
    <ActionPrompt v-if="confirmation" />
    <div v-if="dragging" class="drop-screen"><ArrowUpFromLine />{{ tr('松开以导入图片或视频') }}</div>
    <div class="toasts" aria-live="polite">
      <NoticeToast
        v-for="m in ui.messages"
        :key="m.id"
        :item="m"
        :blocked="!!ui.dialog || !!confirmation || ui.sidebar"
      />
    </div>
  </div>
</template>
