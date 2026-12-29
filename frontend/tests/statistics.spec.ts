import { test, expect } from '@playwright/test';
import type { Task } from '../src/lib/types';
import { midnight, daySeries, countScale, previousPeriod, metricChange } from '../src/lib/statistics.ts';

test('按本地自然日跨年聚合，剔除未完成任务和忽略记录，保留空白日', () => {
  const today = new Date(2027, 0, 2, 15, 2).getTime();
  const task = (created: number, state: Task['state'] = 'done') =>
    ({
      created,
      state,
      plates: [{ decision: 'pending' }, { decision: 'ignored' }, { decision: 'confirmed' }],
    }) as Task;
  const tasks = [
    task(new Date(2026, 11, 30, 23, 59, 59, 999).getTime()),
    task(new Date(2026, 11, 31).getTime()),
    task(new Date(2026, 11, 31, 23, 59, 59, 999).getTime()),
    task(today, 'cancelled'),
    task(today, 'queued'),
    task(today, 'running'),
    task(today, 'failed'),
    task(today),
    task(new Date(2027, 0, 3).getTime()),
  ];
  const series = daySeries(tasks, 3, today);
  expect(series.map((d) => [d.name, d.tasks.length, d.records])).toEqual([
    ['12/31', 2, 4],
    ['1/1', 0, 0],
    ['1/2', 1, 2],
  ]);
  expect(series[2].date).toBe(midnight(today));
  expect(tasks).toHaveLength(9);
  expect(daySeries([], 14, new Date(2024, 2, 1).valueOf()).at(-2)?.name).toBe('2/29');
});

test('趋势图刻度整齐，零数据仍可绘图，最大值不溢出', () => {
  for (const n of [0, 1, 3, 4, 5, 19, 37, 111, 8999, 10987654]) {
    const ticks = countScale(n);
    expect(ticks).toHaveLength(5);
    expect(ticks[0]).toBeGreaterThanOrEqual(n);
    expect(ticks[3]).toBeGreaterThan(0);
    expect(ticks).toEqual([4, 3, 2, 1, 0].map((i) => ticks[3] * i));
    expect(ticks.every(Number.isInteger)).toBeTruthy();
  }
});

test('上期使用相邻自然日，复核占比用百分点，忽略项只计入复核工作量', () => {
  const first = new Date(2027, 0, 1).getTime();
  const task = {
    state: 'done',
    created: first - 1,
    plates: [
      { decision: 'pending', number: '粤A12345' },
      { decision: 'ignored', number: '沪A99999' },
      { decision: 'corrected', number: '粤A12345' },
    ],
  } as Task;
  const prior = previousPeriod(
    [task, { ...task, state: 'running' }, { ...task, created: first }],
    first,
    7,
  );
  expect(prior.name).toBe('12/25 – 12/31');
  expect(prior.count).toBe(1);
  expect(prior.records).toBe(2);
  expect([...prior.numbers]).toEqual([['粤A12345', 2]]);
  expect(prior.pending).toBe(1);
  expect(prior.reviewRate).toBeCloseTo(2 / 3);
  expect(previousPeriod([], first, 1).reviewRate).toBeNull();
  expect(previousPeriod([], first, 1).name).toBe('12/31');
  expect(metricChange(0.5, prior.reviewRate, '个百分点')).toBe('−16.7 个百分点');
  expect(metricChange(0, null, '个百分点')).toBe('—');
  expect(metricChange(3, 0, '条')).toBe('+3 条');
  expect(metricChange(7, 7, '条')).toBe('持平');
});
