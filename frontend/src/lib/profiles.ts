import { readPreference } from './preferences';
import { tr, localizedLabels } from './i18n';
import { shallowRef } from 'vue';
import type { Box, Profile, Segment, Plan } from './types';

export type Named = Profile & { name: string };
export const builtins: Named[] = [
  { name: '标准', threshold: 30, enhanced: false, plan: {} },
  { name: '暗光补扫', threshold: 30, enhanced: false, plan: { light: true } },
  { name: '远景照片', threshold: 25, enhanced: true, plan: {} },
];
export const methods = localizedLabels({
  full: '全画面',
  tile: '图像分区',
  focus: '重点区域',
  light: '暗光补扫',
  'focus-light': '区域暗光补扫',
});
export function copyProfile(s: Profile): Profile {
  const plan: Plan = {};
  if (s.plan.light) plan.light = true;
  if (s.plan.focus) plan.focus = [...s.plan.focus];
  return { threshold: s.threshold, enhanced: s.enhanced, plan };
}
export function describe(s: Profile) {
  const labels = [s.threshold + '%'];
  if (s.enhanced) labels.push(tr('小车牌增强'));
  if (s.plan.focus) labels.push(tr('重点区域'));
  if (s.plan.light) labels.push(tr('暗光增强'));
  return labels.join(' · ');
}
export function describeSpan(s: Segment) {
  return tr('第 {0}–{1} 帧', s.start + 1, s.end);
}
export function stamp(index: number, fps: number) {
  const ms = Math.round((index / fps) * 1000);
  const field = (n: number) => String(n).padStart(2, '0');
  return (
    (ms >= 3600000 ? field(Math.floor(ms / 3600000)) + ':' : '') +
    field(Math.floor(ms / 60000) % 60) +
    ':' +
    field(Math.floor(ms / 1000) % 60) +
    '.' +
    String(ms % 1000).padStart(3, '0')
  );
}
// Parse the same millisecond precision we display. Snap displayed boundaries back
// to their exact frames before rounding a partial frame outwards.
function frameAt(value: string, total: number, fps: number, end: boolean) {
  const input = value.normalize('NFKC').trim();
  const parts = input.split(':');
  const seconds = parts.pop()!;
  if (
    !/^\d+(?:\.\d{1,3})?$/.test(seconds) ||
    parts.length > 2 ||
    parts.some((p) => !/^\d+$/.test(p)) ||
    (parts.length && !/^[0-5]?\d(?:\.|$)/.test(seconds)) ||
    (parts.length === 2 && !/^[0-5]?\d$/.test(parts[1]))
  ) {
    throw Error(tr('请填写秒数或时分秒，最多保留 3 位小数'));
  }
  if (!Number.isSafeInteger(total) || total < 1 || !Number.isFinite(fps) || fps < 1 || fps > 240)
    throw Error(tr('无法确定原视频时长'));
  const minutes = parts.reduce((acc, part) => acc * 60 + Number(part), 0);
  const ms = minutes * 60000 + Math.round(Number(seconds) * 1000);
  const limit = Math.round((total / fps) * 1000);
  if (!Number.isSafeInteger(ms) || ms > limit || (!end && ms === limit))
    throw Error(
      tr('{0}片尾 {1}', end ? tr('结束时间不能超过') : tr('开始时间应早于'), stamp(total, fps)),
    );
  const position = (ms * fps) / 1000;
  const nearest = Math.round(position);
  const frame =
    Math.round((nearest / fps) * 1000) === ms
      ? nearest
      : end
        ? Math.ceil(position)
        : Math.floor(position);
  return { frame, ms };
}
export function previewAt(value: string, total: number, fps: number) {
  return frameAt(value, total, fps, false).frame;
}
export function rangeFromTimes(from: string, to: string, total: number, fps: number): Segment {
  const first = frameAt(from, total, fps, false);
  const last = frameAt(to, total, fps, true);
  if (last.ms <= first.ms || last.frame <= first.frame) throw Error(tr('结束时间应晚于开始时间'));
  return { start: first.frame, end: last.frame };
}
export function validFocus(box?: Box) {
  return (
    Array.isArray(box) &&
    box.length === 4 &&
    box.every((n) => Number.isInteger(n) && n >= 0 && n <= 10000) &&
    box[2] - box[0] >= 500 &&
    box[3] - box[1] >= 500
  );
}
export function focusStyle(box: Box) {
  return {
    left: box[0] / 100 + '%',
    top: box[1] / 100 + '%',
    width: (box[2] - box[0]) / 100 + '%',
    height: (box[3] - box[1]) / 100 + '%',
  };
}
export function sameProfile(a: Profile, b: Profile) {
  return (
    a.threshold === b.threshold &&
    a.enhanced === b.enhanced &&
    !!a.plan.light === !!b.plan.light &&
    String(a.plan.focus) === String(b.plan.focus)
  );
}
const key = 'lens.profiles.v1';
export function decodeProfiles(raw: string | null): Named[] {
  try {
    const parsed = JSON.parse(raw || '[]');
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(
        (s) =>
          s &&
          typeof s.name === 'string' &&
          s.name.trim() &&
          s.name.length <= 24 &&
          typeof s.enhanced === 'boolean' &&
          Number.isInteger(s.threshold) &&
          s.threshold >= 5 &&
          s.threshold <= 95 &&
          s.plan &&
          typeof s.plan === 'object' &&
          !Array.isArray(s.plan) &&
          (s.plan.light === undefined || typeof s.plan.light === 'boolean') &&
          (s.plan.focus === undefined || validFocus(s.plan.focus)),
      )
      .slice(0, 30)
      .map((s) => ({ name: s.name, ...copyProfile(s) }));
  } catch {
    return [];
  }
}
export const saved = shallowRef<Named[]>(
  typeof window === 'undefined' ? [] : decodeProfiles(readPreference(key)),
);
if (typeof window !== 'undefined')
  window.addEventListener('storage', (e) => {
    if (e.key === key || e.key === null) saved.value = decodeProfiles(e.newValue);
  });
export function storeProfiles(rows: Named[]) {
  if (rows.length > 30) throw Error(tr('最多保存 30 个自定义方案'));
  try {
    localStorage.setItem(key, JSON.stringify(rows));
  } catch {
    throw Error(tr('方案未保存。请允许此站点存储数据或清理浏览器可用空间。'));
  }
  saved.value = rows;
}
export function putProfile(name: string, s: Profile) {
  const title = name.trim();
  if (!title || title.length > 24) throw Error(tr('请填写 1 至 24 个字符的名称'));
  if (
    [...builtins, ...saved.value].some((n) => n.name === title) ||
    builtins.some((n) => tr(n.name).toLowerCase() === title.toLowerCase())
  )
    throw Error(tr('名称已存在，请换一个名字'));
  storeProfiles([{ name: title, ...copyProfile(s) }, ...saved.value]);
}
