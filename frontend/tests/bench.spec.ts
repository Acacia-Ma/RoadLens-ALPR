import { test, expect } from '@playwright/test';
import { compareRows, diff, reference, totals, trialCsv, type Item, type Trial } from '../src/lib/bench';
import {
  decodeProfiles,
  stamp,
  validFocus,
  sameProfile,
  copyProfile,
  rangeFromTimes,
  previewAt,
} from '../src/lib/profiles';
import type { Task, Profile } from '../src/lib/types';

const profile: Profile = {
  threshold: 20,
  enhanced: true,
  plan: { light: true, focus: [120, 220, 5400, 9000] },
};
test('识别方案验证、独立快照及毫秒时间显示', () => {
  const raw = JSON.stringify([
    { ...profile, name: '南门' },
    null,
    { ...profile, threshold: 4, name: 'a' },
    { ...profile, name: 'b', plan: { light: 1 } },
    { ...profile, name: 'c', plan: { focus: [0, 1, 10001, 9000] } },
  ]);
  const p = decodeProfiles(raw);
  expect(p).toHaveLength(1);
  expect(sameProfile(p[0], profile)).toBeTruthy();
  const clone = copyProfile(p[0]);
  clone.plan.focus![0] = 0;
  expect(sameProfile(p[0], clone)).toBeFalsy();
  expect(decodeProfiles('{')).toEqual([]);
  expect(validFocus([4500, 5500, 5000, 6000])).toBeTruthy();
  expect(validFocus([4500, 5501, 5000, 6000])).toBeFalsy();
  expect(stamp(60, 24)).toBe('00:02.500');
  expect(stamp(90002, 25)).toBe('01:00:00.080');
});
test('选段可精确往返帧号和毫秒，支持跨小时、全角符号和非整数帧率', () => {
  expect(rangeFromTimes('2.001', '00:03.010', 89, 24)).toEqual({ start: 48, end: 73 });
  expect(rangeFromTimes('00：０２.２０８', '2.583', 89, 24)).toEqual({ start: 53, end: 62 });
  expect(rangeFromTimes('60:00', '01:00:00.080', 90002, 25)).toEqual({ start: 90000, end: 90002 });
  expect(rangeFromTimes('0', '0.001', 1, 1)).toEqual({ start: 0, end: 1 });
  for (const fps of [1, 23.976, 24, 29.97, 59.94, 240]) {
    const bad: number[] = [];
    for (let i = 0; i < 89; i++) {
      const s = rangeFromTimes(stamp(i, fps), stamp(i + 1, fps), 89, fps);
      if (s.start !== i || s.end !== i + 1) bad.push(i);
    }
    expect(bad).toEqual([]);
  }
  for (const value of [
    '24:61:00',
    '2:60',
    '0:1:1:1',
    '::',
    '1:0.0000',
    '1.6:',
    '-1',
    ' ',
    'NaN',
    '2e0',
    '99999999999999999',
  ])
    expect(() => previewAt(value, 20000000, 24)).toThrow();
  expect(() => previewAt('3.708', 89, 24)).toThrow(/片尾/);
  expect(() => rangeFromTimes('2.020', '2.010', 89, 24)).toThrow(/晚于/);
  expect(() => rangeFromTimes('0', '3.709', 89, 24)).toThrow(/片尾/);
  expect(() => rangeFromTimes('0', '1', 10, 0)).toThrow();
});
test('复核参照不纳入待确认项、无号码与全部忽略的图片', () => {
  const job = (decisions: string[]) =>
    ({
      plates: decisions.map((decision, i) => ({ decision, number: i === 1 ? '沪A88888' : '京A12345' })),
    }) as Task;
  expect(reference(job([]))).toBeNull();
  expect(reference(job(['ignored']))).toBeNull();
  expect(reference(job(['pending', 'confirmed']))).toBeNull();
  expect(reference(job(['confirmed', 'corrected', 'ignored']))).toEqual(['京A12345', '沪A88888']);
  const empty = job(['confirmed']);
  empty.plates[0].number = '';
  expect(reference(empty)).toBeNull();
});
test('同号多次只匹配相同次数，空读数和误读分别计入多出', () => {
  expect(diff(['沪A12345', '沪A12345', '湘D88888'], ['湘D88888', '沪A12345', '沪A12346', ''])).toEqual({
    found: 2,
    missing: ['沪A12345'],
    extra: ['沪A12346', ''],
    equal: false,
  });
  expect(diff(['B', 'A', 'A'], ['A', 'B', 'A']).equal).toBeTruthy();
});
function row(
  key: string,
  digest: string,
  truth: string[] | null,
  before: string[],
  after: string[],
): Item {
  const read = (numbers: string[]) => ({
    plates: numbers.map((number) => ({ number })),
    elapsed: 100,
    passes: 1,
    threshold: 0.3,
  });
  return {
    key,
    job: key,
    name: '图' + key,
    reference: truth,
    result: { digest, before: read(before), after: read(after), device: 'cpu', reused: false } as Trial,
  };
}
test('同一文件优先保留有参照的任务，冲突与失败单列，导出逐行吻合', () => {
  const items = [
    row('a', 'file1', null, ['A'], ['A', 'B']),
    row('b', 'file1', ['A', 'B'], ['A'], ['A', 'B']),
    row('c', 'file2', ['C'], ['C'], ['D']),
    row('d', 'file2', ['D'], ['C'], ['D']),
    row('e', 'file3', null, [], []),
    { key: 'f', name: '故障', reference: null, error: '缺少文件' },
  ];
  const rows = compareRows(items);
  expect(rows[0].repeat).toBe('图b');
  expect(rows[2].conflict).toBeTruthy();
  expect(rows[3].conflict).toBeTruthy();
  const summary = totals(rows);
  expect(summary).toMatchObject({
    count: 3,
    labeled: 1,
    refs: 2,
    conflicts: 1,
    duplicates: 2,
    failures: 1,
    changes: 2,
  });
  expect(summary.before).toMatchObject({
    detections: 2,
    ms: 300,
    found: 1,
    missing: 1,
    extra: 0,
    exact: 0,
  });
  expect(summary.after).toMatchObject({
    detections: 3,
    ms: 300,
    found: 2,
    missing: 0,
    extra: 0,
    exact: 1,
  });
  const exported = trialCsv(rows, profile);
  expect(exported).toHaveLength(7);
  expect(exported.every((r) => r.length === exported[0].length)).toBeTruthy();
  expect(exported[1]).toContain('重复素材');
  expect(exported[3]).toContain('同源参照冲突');
  expect(exported[6]).toContain('缺少文件');
});
