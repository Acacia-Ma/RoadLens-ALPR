import { readPreference, savePreference } from './preferences';
import { computed, onMounted, onUnmounted, ref, useTemplateRef } from 'vue';

const widthKey = 'lens.inspectorWidth';

// Store the preferred width, not the clamped value used on a smaller display.
export function useInspector() {
  const layout = useTemplateRef<HTMLElement>('layout');
  const total = ref(1120);
  const height = ref(0);
  const preferred = ref(Number(readPreference(widthKey)) || 0);
  const min = computed(() => (total.value >= 960 ? 330 : 306));
  const max = computed(() =>
    Math.max(min.value, Math.min(510, Math.round(total.value * 0.43), total.value - 495)),
  );
  const initial = computed(() => {
    // A wider inspector leaves room for plate crops on large monitors.
    const cap = Math.min(472, 424 + Math.max(0, Math.round((total.value - 1700) / 10)));
    return Math.min(cap, Math.round(total.value * 0.314));
  });
  function clamp(n: number) {
    return Math.min(max.value, Math.max(min.value, Math.round(n)));
  }
  const width = computed(() => clamp(preferred.value || initial.value));
  const origin = ref<{ id: number; x: number; width: number; previous: number }>();
  let observer: ResizeObserver;
  onMounted(() => {
    if (!layout.value) return;
    total.value = layout.value.clientWidth;
    observer = new ResizeObserver(([entry]) => {
      total.value = Math.round(entry.contentRect.width);
      height.value = Math.round(entry.contentRect.height);
    });
    observer.observe(layout.value);
  });
  onUnmounted(() => observer?.disconnect());

  function store(n: number) {
    preferred.value = n;
    if (n) savePreference(widthKey, String(n));
    else savePreference(widthKey);
  }
  function start(e: PointerEvent) {
    if (e.button !== 0 || origin.value) return;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    origin.value = { id: e.pointerId, x: e.clientX, width: width.value, previous: preferred.value };
  }
  function move(e: PointerEvent) {
    const from = origin.value;
    if (from?.id !== e.pointerId) return;
    preferred.value = from.x === e.clientX ? from.previous : clamp(from.width + from.x - e.clientX);
  }
  function finish(e: PointerEvent) {
    const from = origin.value;
    if (from?.id !== e.pointerId) return;
    if (e.type === 'pointerup') store(preferred.value);
    else preferred.value = from.previous;
    origin.value = undefined;
  }
  function key(e: KeyboardEvent) {
    const step = e.shiftKey ? 40 : 12;
    if (e.key === 'ArrowLeft') store(clamp(width.value + step));
    else if (e.key === 'ArrowRight') store(clamp(width.value - step));
    else if (e.key === 'Home') store(min.value);
    else if (e.key === 'End') store(max.value);
    else if (e.key === 'Enter') store(0);
    else return;
    e.preventDefault();
    e.stopPropagation();
  }

  const roomy = computed(() => total.value >= 1340 && height.value >= 810 && width.value >= 380);
  return { width, min, max, roomy, origin, start, move, finish, key, reset: () => store(0) };
}
