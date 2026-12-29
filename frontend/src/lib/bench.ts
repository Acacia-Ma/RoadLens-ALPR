import { tr, systemText } from './i18n';
import type { Task, Plate, Profile } from './types';
import { describe } from './profiles';

export const LIMIT = 50;
export type Side = 'before' | 'after';
export type Effort = { plates: Plate[]; passes: number; elapsed: number; threshold: number };
export type Trial = {
  before: Effort;
  after: Effort;
  device: string;
  reused: boolean;
  cold?: boolean;
  digest: string;
};
export type Source = {
  key: string;
  name: string;
  job?: string;
  sample?: string;
  version?: string;
  reference: string[] | null;
};
export type Item = Source & { result?: Trial; error?: string };
export type Delta = { found: number; missing: string[]; extra: string[]; equal: boolean };
export type RecordRow = Item & {
  repeat?: string;
  conflict?: boolean;
  changed?: boolean;
  before?: Delta;
  after?: Delta;
};

export function reference(job: Task) {
  const remaining = job.plates.filter((p) => p.decision !== 'ignored');
  if (
    !remaining.length ||
    !remaining.every((p) => (p.decision === 'confirmed' || p.decision === 'corrected') && p.number)
  )
    return null;
  return remaining.map((p) => p.number).sort();
}
export function version(t: Task) {
  return JSON.stringify(t.plates.map((p) => [p.idx, p.version, p.number, p.decision]));
}
export function sourceOf(t: Task): Source {
  return { key: t.id, name: t.name, job: t.id, version: version(t), reference: reference(t) };
}
export function diff(left: string[], right: string[]): Delta {
  const remaining = new Map<string, number>();
  for (const p of left) remaining.set(p, (remaining.get(p) || 0) + 1);
  const extra: string[] = [];
  let found = 0;
  for (const number of right) {
    const count = remaining.get(number) || 0;
    if (count) {
      remaining.set(number, count - 1);
      found++;
    } else extra.push(number);
  }
  const missing: string[] = [];
  for (const [number, n] of remaining) for (let i = 0; i < n; i++) missing.push(number);
  return { found, missing, extra, equal: !missing.length && !extra.length };
}
const numbers = (s: Effort) => s.plates.map((p) => p.number);
export function compareRows(items: Item[]): RecordRow[] {
  const unique = new Map<string, Item>();
  const conflicts = new Set<string>();
  for (const item of items) {
    const digest = item.result?.digest;
    if (!digest) continue;
    const existing = unique.get(digest);
    if (!existing || (!existing.reference && item.reference)) unique.set(digest, item);
    else if (item.reference && existing.reference && !diff(existing.reference, item.reference).equal)
      conflicts.add(digest);
  }
  return items.map((item) => {
    const result = item.result;
    if (!result) return item;
    const before = numbers(result.before),
      after = numbers(result.after);
    const representative = unique.get(result.digest)!;
    const change: RecordRow = { ...item, changed: !diff(before, after).equal };
    if (representative !== item) change.repeat = representative.name;
    if (conflicts.has(result.digest)) change.conflict = true;
    if (item.reference && !change.repeat && !change.conflict) {
      change.before = diff(item.reference, before);
      change.after = diff(item.reference, after);
    }
    return change;
  });
}
export function totals(rows: RecordRow[]) {
  const unique = rows.filter((r) => r.result && !r.repeat);
  const timed = unique.filter((r) => !r.result!.cold);
  const labeled = unique.filter((r) => r.after);
  function side(k: Side) {
    return {
      detections: unique.reduce((n, r) => n + r.result![k].plates.length, 0),
      ms: timed.reduce((n, r) => n + r.result![k].elapsed, 0),
      exact: labeled.filter((r) => r[k]!.equal).length,
      found: labeled.reduce((n, r) => n + r[k]!.found, 0),
      missing: labeled.reduce((n, r) => n + r[k]!.missing.length, 0),
      extra: labeled.reduce((n, r) => n + r[k]!.extra.length, 0),
    };
  }
  return {
    count: unique.length,
    timed: timed.length,
    labeled: labeled.length,
    refs: labeled.reduce((n, r) => n + r.reference!.length, 0),
    duplicates: rows.filter((r) => r.repeat).length,
    conflicts: unique.filter((r) => r.conflict).length,
    changes: unique.filter((r) => r.changed).length,
    failures: rows.filter((r) => r.error).length,
    before: side('before'),
    after: side('after'),
  };
}
function list(values: string[] | undefined) {
  return values?.map((v) => v || tr('未读出')).join(' / ') || '';
}
export function trialCsv(rows: RecordRow[], config: Profile) {
  return [
    [
      tr('文件名'),
      tr('来源'),
      tr('任务编号'),
      tr('统计口径'),
      tr('试算方式'),
      tr('重点区域（万分比）'),
      tr('复核参照'),
      tr('标准方案读数'),
      tr('当前方案读数'),
      tr('读数变化'),
      tr('标准命中'),
      tr('当前命中'),
      tr('标准缺少'),
      tr('当前缺少'),
      tr('标准多出'),
      tr('当前多出'),
      tr('标准耗时 ms'),
      tr('当前耗时 ms'),
      tr('含冷启动'),
      tr('复用标准结果'),
      tr('当前推理次数'),
      tr('设备'),
      tr('失败原因'),
    ],
    ...rows.map((r) => [
      r.sample ? tr(r.name) : r.name,
      r.sample ? tr('示例') : tr('任务'),
      r.job,
      r.error
        ? tr('失败')
        : r.conflict
          ? tr('同源参照冲突')
          : r.repeat
            ? tr('重复素材')
            : r.reference
              ? tr('计入复核对比')
              : tr('无参照'),
      describe(config),
      config.plan.focus?.join(' '),
      list(r.reference ?? undefined),
      r.result && list(numbers(r.result.before)),
      r.result && list(numbers(r.result.after)),
      r.error ? '' : r.changed ? tr('是') : tr('否'),
      r.before?.found,
      r.after?.found,
      list(r.before?.missing),
      list(r.after?.missing),
      list(r.before?.extra),
      list(r.after?.extra),
      r.result?.before.elapsed,
      r.result?.after.elapsed,
      r.result ? (r.result.cold ? tr('是') : tr('否')) : '',
      r.result ? (r.result.reused ? tr('是') : tr('否')) : '',
      r.result?.after.passes,
      r.result?.device,
      systemText(r.error),
    ]),
  ];
}
