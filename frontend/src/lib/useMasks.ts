import { tr } from './i18n';
import { computed, ref, type Ref } from 'vue';
import type { Box } from './types';
import { warn } from './workspace';

export function useMasks(regions: Ref<Box[]>, w: number, h: number, blocked: () => boolean) {
  const draft = ref<Box | null>(null);
  let origin: [number, number] | null = null;
  const all = computed(() => (draft.value ? [...regions.value, draft.value] : regions.value));
  function coords(e: PointerEvent): [number, number] {
    const bound = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const clamp = (n: number, max: number) => Math.round(Math.min(max, Math.max(0, n)));
    return [
      clamp(((e.clientX - bound.left) * w) / bound.width, w),
      clamp(((e.clientY - bound.top) * h) / bound.height, h),
    ];
  }
  function down(e: PointerEvent) {
    if (blocked() || origin || !e.isPrimary || e.button !== 0) return;
    if (regions.value.length >= 50) return warn(tr('最多补充 50 个区域'));
    origin = coords(e);
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  }
  function move(e: PointerEvent) {
    if (!origin || !e.isPrimary) return;
    const [x, y] = coords(e);
    const [a, b] = origin;
    draft.value = [Math.min(a, x), Math.min(b, y), Math.max(a, x), Math.max(b, y)];
  }
  function finish(e: PointerEvent) {
    if (!origin || !e.isPrimary) return;
    move(e);
    const rect = draft.value;
    if (!blocked() && rect && rect[2] > rect[0] && rect[3] > rect[1])
      regions.value = [...regions.value, rect];
    clear();
  }
  function clear() {
    draft.value = null;
    origin = null;
  }

  return { all, down, move, finish, clear };
}
