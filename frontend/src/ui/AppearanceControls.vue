<script setup lang="ts">
import { tr } from '../lib/i18n';

import { Sun, Moon, Monitor, Check } from '@lucide/vue';
import type { AppearanceOptions } from '../lib/workspace';
import ToggleField from './ToggleField.vue';

const settings = defineModel<AppearanceOptions>({ required: true });
const themes = [
  { id: 'light', name: tr('浅色'), icon: Sun, faces: ['day'] },
  { id: 'dark', name: tr('深色'), icon: Moon, faces: ['night'] },
  { id: 'system', name: tr('跟随系统'), icon: Monitor, faces: ['day', 'night'] },
] as const;
const accents = [
  { id: 'teal', name: tr('青绿') },
  { id: 'blue', name: tr('湖蓝') },
  { id: 'amber', name: tr('暖橙') },
] as const;
</script>

<template>
  <section class="appearance">
    <div class="row">
      <h3 id="theme-label">{{ tr('界面主题') }}</h3>
      <small>{{ tr('实时预览，关闭可还原') }}</small>
    </div>
    <div class="scheme-list" role="radiogroup" aria-labelledby="theme-label">
      <label
        v-for="item in themes"
        :key="item.id"
        :data-preview="item.id"
        :class="{ picked: settings.theme === item.id }"
      >
        <input type="radio" v-model="settings.theme" name="appearance" :value="item.id" />
        <span class="theme-preview" aria-hidden="true">
          <svg
            v-for="face in item.faces"
            :key="face"
            :class="[face, { 'white-nav': !settings.inkNav }]"
            viewBox="0 0 128 72"
            preserveAspectRatio="none"
            fill="var(--mini-panel)"
          >
            <path d="M0 0h128v72H0z" fill="var(--mini-canvas)" />
            <path d="M0 0h30v72H0z" fill="var(--mini-rail)" />
            <path d="M30 0h98v12H30z" />
            <rect x="4" y="5" width="13" height="3" rx="1.5" fill="var(--mini-nav-line)" />
            <rect x="4" y="16" width="22" height="6" rx="1.6" fill="var(--mini-active)" />
            <path
              d="M6 28h16M6 35h14M6 42h16M6 59h13"
              stroke="var(--mini-nav-line)"
              stroke-width="2"
              stroke-linecap="round"
              opacity=".5"
            />
            <rect x="107" y="3" width="15" height="6" rx="2" fill="var(--mini-action)" />
            <rect x="36" y="17" width="29" height="3" rx="1.5" fill="var(--mini-ink)" />
            <rect x="36" y="24" width="86" height="32" rx="3" />
            <path d="M39 24H92V56H39Q36 56 36 53V27Q36 24 39 24" fill="var(--mini-scene)" />
            <path
              d="M59 35h-3v3m0 5v3h3m9 0h3v-3m0-5v-3h-3"
              fill="none"
              stroke="var(--mini-active)"
              stroke-width="1.5"
            />
            <path
              d="M98 31h15M98 41h12"
              stroke="var(--mini-ink)"
              stroke-width="2.4"
              stroke-linecap="round"
            />
            <rect x="97" y="48" width="20" height="4" rx="1.4" fill="var(--mini-action)" />
            <rect x="36" y="60" width="86" height="7" rx="2" />
          </svg>
        </span>
        <span class="theme-option"><component :is="item.icon" />{{ item.name }}</span>
      </label>
    </div>
    <div class="light-prefs">
      <div class="row palette">
        <span id="accent-label">{{ tr('浅色强调色') }}</span>
        <div role="radiogroup" aria-labelledby="accent-label">
          <label v-for="item in accents" :key="item.id" :data-hue="item.id" :title="item.name">
            <input
              type="radio"
              name="accent"
              v-model="settings.lightAccent"
              :value="item.id"
              :aria-label="item.name"
            />
            <i><Check v-if="settings.lightAccent === item.id" /></i>{{ item.name }}
          </label>
        </div>
      </div>
      <ToggleField class="density" v-model="settings.inkNav">
        {{ tr('深色侧栏') }}
        <template #description
          ><small>{{ tr('浅色主题下使用墨蓝导航') }}</small></template
        >
      </ToggleField>
    </div>
    <ToggleField class="density" v-model="settings.dense">
      {{ tr('紧凑表格') }}
      <template #description
        ><small>{{ tr('在电脑上显示更多行') }}</small></template
      >
    </ToggleField>
  </section>
</template>

<style scoped>
.appearance {
  container-type: inline-size;
}
.appearance > .row,
.palette {
  justify-content: space-between;
}
.appearance > .row small {
  font-size: 12px;
}
[role='radiogroup'] {
  display: flex;
}
[role='radiogroup'] label {
  display: flex;
  position: relative;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  min-width: 0;
  gap: 6px;
  font-weight: 500;
  color: var(--text);
}
[role='radiogroup'] input {
  position: absolute;
  z-index: 1;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
}
[role='radiogroup'] label:has(:focus-visible) {
  outline: 2px solid var(--focus);
  outline-offset: 3px;
  border-radius: 6px;
}
.scheme-list {
  gap: 14px;
  margin: 14px 2px 17px;
}
.scheme-list label {
  flex: 1;
  flex-direction: column;
}
.theme-option {
  display: flex;
  gap: 5px;
  font-size: 12px;
  align-items: center;
}
.theme-option svg {
  height: 14px;
  width: 14px;
}
.picked .theme-option {
  font-weight: 650;
  color: var(--primary-text);
}
.theme-preview {
  display: block;
  width: 100%;
  height: clamp(48px, 17cqw, 76px);
  border: 1px solid var(--edge);
  overflow: hidden;
  position: relative;
  border-radius: 7px;
}
.theme-preview svg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  forced-color-adjust: none;
}
.day {
  --mini-canvas: #e8eef5;
  --mini-panel: white;
  --mini-rail: #172b3b;
  --mini-scene: #adbfce;
  --mini-action: var(--day-action);
  --mini-active: var(--day-bright);
  --mini-ink: #47596c;
  --mini-nav-line: #e5f1fa;
}
.day.white-nav {
  --mini-rail: white;
  --mini-nav-line: #4f637e;
  --mini-active: var(--day-action);
}
.night {
  --mini-canvas: #151618;
  --mini-panel: #2b2d31;
  --mini-rail: #1e1f22;
  --mini-scene: #41454c;
  --mini-ink: #bdc5cd;
  --mini-nav-line: #c0c8d3;
  --mini-action: #eff1f5;
  --mini-active: #ff8c51;
}
.day + .night {
  clip-path: polygon(63% 0, 100% 0, 100% 100%, 37% 100%);
}
.scheme-list label:hover .theme-preview {
  border-color: var(--primary);
}
.picked .theme-preview {
  outline: 2px solid var(--signal);
  outline-offset: 1px;
}
.light-prefs {
  border-block: 1px solid var(--line);
  padding: 11px 0 12px;
  margin-bottom: 12px;
}
.palette {
  font-size: 13px;
  color: var(--ink);
  font-weight: 550;
  margin-bottom: 10px;
}
.palette [role='radiogroup'] {
  gap: 5px;
}
.palette label {
  padding: 5px 8px;
  min-height: 32px;
  font-size: 12px;
  border: 1px solid transparent;
  border-radius: 7px;
}
.palette label:hover {
  background: var(--soft);
}
.palette label:has(:checked) {
  background: var(--soft);
  color: var(--ink);
  border-color: var(--edge);
  font-weight: 640;
}
.palette i {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: white;
  background: var(--swatch);
  forced-color-adjust: none;
}
.palette i svg {
  width: 12px;
  height: 12px;
  stroke-width: 3;
}
[data-hue='teal'] {
  --swatch: var(--swatch-teal);
}
[data-hue='blue'] {
  --swatch: var(--swatch-blue);
}
[data-hue='amber'] {
  --swatch: var(--swatch-amber);
}
.density {
  display: flex;
  width: 100%;
  font-size: 13px;
  align-items: center;
}
.density :deep(.switch__control) {
  order: 1;
  margin-left: auto;
}
.density small {
  font-weight: 430;
}
@container (width < 344px) {
  .scheme-list {
    gap: 10px;
  }
  .palette {
    flex-wrap: wrap;
    gap: 6px;
  }
  .palette [role='radiogroup'] {
    gap: 1px;
  }
  .palette label {
    padding: 5px 4px;
    gap: 4px;
  }
  .density {
    gap: 6px;
  }
}
@container (width < 273px) {
  .theme-option {
    gap: 3px;
    font-size: 11px;
  }
  .density small {
    font-size: 11px;
  }
  .appearance > .row small {
    font-size: 11px;
  }
}
@media (forced-colors: active) {
  [role='radiogroup'] label:has(:checked) {
    outline: 2px solid Highlight;
    outline-offset: 1px;
    border-radius: 6px;
  }
}
</style>
