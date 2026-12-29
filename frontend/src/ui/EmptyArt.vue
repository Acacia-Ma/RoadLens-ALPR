<script setup lang="ts">
import {
  Check,
  Search,
  Plus,
  ArrowUp,
  ArrowLeftRight,
  Inbox,
  ArchiveRestore,
  Clock3,
} from '@lucide/vue';

const icons = {
  search: Search,
  done: Check,
  record: Plus,
  upload: ArrowUp,
  events: ArrowLeftRight,
  queue: Inbox,
  storage: ArchiveRestore,
  time: Clock3,
};
defineProps<{ kind: keyof typeof icons | 'chart' }>();
</script>
<template>
  <div class="empty-art" aria-hidden="true">
    <svg viewBox="0 0 152 92" fill="none" stroke-linecap="round" stroke-linejoin="round">
      <ellipse cx="77" cy="81" rx="48" ry="5" fill="var(--soft)" />
      <g stroke="currentColor" stroke-width="1.6">
        <circle cx="22" cy="23" r="2.5" opacity=".3" />
        <circle cx="134" cy="69" r="1.8" opacity=".55" />
        <rect
          x="45"
          y="10"
          width="65"
          height="55"
          rx="7"
          transform="rotate(10 77 38)"
          fill="var(--tint)"
          stroke="var(--illustration-line)"
        />
        <g transform="rotate(-7 74 48)">
          <rect
            x="33"
            y="20"
            width="79"
            height="58"
            rx="8"
            fill="var(--panel)"
            stroke="var(--illustration-line)"
          />
          <g fill="currentColor" stroke="none" opacity=".6">
            <circle cx="42" cy="28" r="1.6" />
            <circle cx="48" cy="28" r="1.6" />
            <circle cx="54" cy="28" r="1.6" />
          </g>
          <path d="M33 35h79" stroke="var(--illustration-line)" />
          <g v-if="kind === 'chart'" fill="currentColor" stroke="none">
            <rect x="44" y="56" width="8" height="13" rx="2" opacity=".32" />
            <rect x="57" y="45" width="8" height="24" rx="2" opacity=".66" />
            <rect x="70" y="51" width="8" height="18" rx="2" opacity=".54" />
            <rect x="83" y="41" width="8" height="28" rx="2" opacity=".9" />
          </g>
          <g v-else-if="kind === 'upload' || kind === 'queue' || kind === 'storage'">
            <path
              d="M42 67 57 49l13 13 12-18 21 23Z"
              fill="var(--tint)"
              stroke="var(--illustration-line)"
            />
            <circle cx="51" cy="45" r="3.6" fill="currentColor" opacity=".65" stroke="none" />
            <path d="m68 65 14-21 18 22" opacity=".7" />
          </g>
          <g v-else>
            <path d="M44 60v-3q0-3 3-5l3-6q1-3 4-3h13q3 0 4 3l3 6q3 1 3 5v6H44z" fill="var(--tint)" />
            <path d="M48 52h25m-24 5h3m17 0h3M48 64v3h4v-3m17 0v3h4v-3" />
            <path d="M85 47h15m-15 6h10m-10 6h7" stroke="var(--illustration-line)" stroke-width="2.5" />
          </g>
        </g>
      </g>
    </svg>
    <i v-if="kind !== 'chart'" :class="{ success: kind === 'done' }"><component :is="icons[kind]" /></i>
  </div>
</template>
<style scoped>
.empty-art {
  position: relative;
  width: 118px;
  color: var(--sub);
  --tint: var(--soft);
  margin-bottom: 2px;
  --illustration-line: color-mix(in srgb, var(--sub) 38%, var(--line));
}
.empty-art > svg {
  display: block;
  width: 100%;
  height: auto;
}
.empty-art i {
  position: absolute;
  right: 16%;
  bottom: 10%;
  width: 25%;
  aspect-ratio: 1;
  display: grid;
  place-items: center;
  border-radius: 50%;
  color: var(--panel);
  background: var(--text);
  box-shadow: 0 0 0 3px var(--panel);
}
.empty-art i.success {
  background: var(--success);
}
.empty-art i svg {
  width: 54%;
  height: 54%;
  stroke-width: 2.3;
}
.upload-drop .empty-art {
  width: 111px;
  margin: 0;
}
</style>
