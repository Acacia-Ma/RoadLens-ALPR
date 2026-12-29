import { tr } from './i18n';
import type { Passage } from './traffic';
export type SearchMode = 'part' | 'exact' | 'near';
export const normalizePlate = (s: string) =>
  s
    .normalize('NFKC')
    .replace(/[·•.\s-]/g, '')
    .toUpperCase();

// Patterns are matched against one complete plate without evaluating regular expressions.
function glob(plate: string, pattern: string) {
  let i = 0,
    j = 0,
    star = -1,
    retry = 0;
  while (i < plate.length) {
    if (j < pattern.length && (pattern[j] === '?' || pattern[j] === plate[i])) {
      i++;
      j++;
    } else if (pattern[j] === '*') {
      star = j++;
      retry = i;
    } else if (star >= 0) {
      j = star + 1;
      i = ++retry;
    } else return false;
  }
  while (pattern[j] === '*') j++;
  return j === pattern.length;
}
function close(a: string, b: string) {
  if (Math.abs(a.length - b.length) > 1) return false;
  if (a.length < b.length) return close(b, a);
  let i = 0,
    j = 0,
    edits = 0;
  while (i < a.length) {
    if (a[i] === b[j]) {
      i++;
      j++;
      continue;
    }
    if (++edits > 1) return false;
    i++;
    if (a.length === b.length) j++;
  }
  return true;
}
export function validation(query: string, mode: SearchMode) {
  const q = normalizePlate(query);
  if (mode !== 'part' && /[?*]/.test(q)) return tr('使用 ? 或 * 时请选择「片段匹配」。');
  if (mode === 'near' && q.length < 4)
    return tr('请输入至少 4 位字符，可查找相差一次增、删或替换的号码。');
  return '';
}
export function matcher(query: string, mode: SearchMode) {
  const q = normalizePlate(query);
  const pattern = /[?*]/.test(q);
  const invalid = !!validation(query, mode);
  return (value: string) => {
    if (!value || invalid) return false;
    const s = normalizePlate(value);
    if (!q) return true;
    if (mode === 'exact') return s === q;
    if (mode === 'near') return close(s, q);
    return pattern ? glob(s, q) : s.includes(q);
  };
}
export interface Vehicle {
  number: string;
  events: Passage[];
  exact: boolean;
}
export function byNumber(events: Passage[], query: string, mode: SearchMode, frequency = false) {
  const matches = matcher(query, mode);
  const needle = normalizePlate(query);
  const map = new Map<string, Vehicle>();
  for (const e of events) {
    const number = normalizePlate(e.plate.number);
    if (!number || e.plate.decision === 'ignored' || !matches(number)) continue;
    if (!map.has(number)) map.set(number, { number, events: [], exact: number === needle });
    map.get(number)!.events.push(e);
  }
  for (const group of map.values()) group.events.sort((a, b) => b.at - a.at);
  return Array.from(map.values()).sort(
    (a, b) =>
      Number(b.exact) - Number(a.exact) ||
      (frequency ? b.events.length - a.events.length : 0) ||
      b.events[0].at - a.events[0].at ||
      a.number.localeCompare(b.number),
  );
}
