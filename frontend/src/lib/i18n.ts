import { ref } from 'vue';
import { loadEnglish, translate } from './english';

export type Language = 'zh' | 'en';
// color-mode.js resolves the saved preference before the first paint.
// Workers and non-browser clients keep the original wire labels.
export const language = ref<Language>(
  typeof document !== 'undefined' && document.documentElement.lang === 'en' ? 'en' : 'zh',
);

export const loadingLanguage = ref(false);

export async function setLanguage(next: Language, remember = true) {
  if (loadingLanguage.value) return;
  loadingLanguage.value = true;
  try {
    if (next === 'en') await loadEnglish();
  } finally {
    loadingLanguage.value = false;
  }
  language.value = next;
  document.documentElement.lang = next === 'en' ? 'en' : 'zh-CN';
  if (!remember) return;
  try {
    localStorage.setItem('lens.locale', next);
  } catch {
    // Private browsing can still switch languages for this tab.
  }
}

// Only translate interface copy and known system labels. User strings are
// passed as positional arguments and are never evaluated a second time.
export function tr(source: string, ...values: unknown[]): string {
  const message = language.value === 'en' ? translate(source) : source;
  if (!values.length) return message;
  return message.replace(/\{(\d+)(?::([^{}|]*)\|([^{}|]*))?\}/g, (_, i, one, many) =>
    one === undefined ? String(values[i] ?? '') : Number(values[i]) === 1 ? one : many,
  );
}

// Only built-in examples have a localized title. A saved job's filename is data,
// even when it happens to be identical to an example or a UI label.
export function sampleTitle(task?: { name: string; sample?: string | null }) {
  if (!task?.sample) return task?.name ?? '';
  const dot = task.name.lastIndexOf('.');
  return dot < 0 ? tr(task.name) : tr(task.name.slice(0, dot)) + task.name.slice(dot);
}

// Keep the stable enum keys used by filters, routes and API payloads. Each
// lookup in a Vue render or computed reads the current language.
export function localizedLabels<K extends string>(source: Record<K, string>): Record<K, string> {
  const result = {} as Record<K, string>;
  for (const key of Object.keys(source) as K[]) {
    Object.defineProperty(result, key, { enumerable: true, get: () => tr(source[key]) });
  }
  return result;
}

// Asynchronous inbox and job messages may have been written by an older
// build or a worker running without a browser locale. Keep them in storage.
export function systemText(message?: string | null): string {
  if (!message || language.value !== 'en') return message || '';
  const translated = tr(message);
  if (translated !== message) return translated;
  const patterns: [RegExp, string][] = [
    [/^文件过大，超过 (\d+ MiB)$/, '文件过大，超过 {0}'],
    [/^文件超过 (\d+) MiB$/, '文件超过 {0} MiB'],
    [/^单个文件不能超过 (\d+) MiB$/, '单个文件不能超过 {0} MiB'],
    [/^视频在第 (\d+) 帧中断，请检查源文件$/, '视频在第 {0} 帧中断，请检查源文件'],
    [
      /^模型缺失或校验不匹配，请恢复 backend\/model\/(.+)$/,
      '模型缺失或校验不匹配，请恢复 backend/model/{0}',
    ],
    [
      /^(.+) 与识别时的内容不一致，请先核对文件或从可信备份恢复$/,
      '{0} 与识别时的内容不一致，请先核对文件或从可信备份恢复',
    ],
  ];
  for (const [pattern, key] of patterns) {
    const found = pattern.exec(message);
    if (found) return tr(key, ...found.slice(1));
  }
  const backup = /^(.+)。请在「存储与备份」中检查媒体文件$/.exec(message);
  return backup ? tr('{0}。请在「存储与备份」中检查媒体文件', tr(backup[1])) : message;
}
