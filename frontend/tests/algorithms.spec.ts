import { expect, test } from '@playwright/test';
import { firstCrossing, paths, crossings } from '../src/lib/crossings';
import { elapsed, stays } from '../src/lib/traffic';
import type { Passage } from '../src/lib/traffic';
import type { Plate } from '../src/lib/types';

const points = (xs: number[]) => xs.map((x, frame) => ({ x, y: x, frame }));
test('抑制抖动，双向越线，仅计第一次，不计已忽略轨迹', () => {
  expect(firstCrossing(points([39, 40, 49, 51, 55, 50, 48, 31, 32]), 'x', 50, 2)).toBeUndefined();
  expect(firstCrossing(points([39, 40, 49, 51, 55, 56, 32, 31]), 'x', 50, 2)).toEqual({
    frame: 2,
    forward: true,
  });
  expect(firstCrossing(points([91, 80, 69, 60, 41, 30]), 'y', 50, 2)).toEqual({
    frame: 4,
    forward: false,
  });
  const plates = [
    { idx: 0, decision: 'ignored' },
    { idx: 1, decision: 'confirmed' },
  ] as Plate[];
  const tracks = paths(
    [25, 28, 48, 51, 55, 70].map((x) => [
      [0, x, 0, x + 2, 4],
      [1, x, 0, x + 2, 4],
    ]),
    plates,
  );
  expect(crossings(tracks, plates, 'x', 50, 2, 25)).toHaveLength(1);
});
test('同号跨点位不配对，连续入口保留未配对项，缺少时间排除', () => {
  const e = (at: number, station: string, direction: string, pairable = true) =>
    ({ at, station, direction, pairable, plate: { number: '京A12345' } }) as Passage;
  const result = stays([
    e(1, '甲', 'in'),
    e(2, '乙', 'out'),
    e(4, '甲', 'in'),
    e(5, '甲', 'out'),
    e(6, '乙', 'out', false),
  ]);
  expect(result).toHaveLength(3);
  expect(result[0].elapsed).toBe(1);
  expect(result[1].start).toBeUndefined();
  expect(result[2].end).toBeUndefined();
});

test('同时进出中断配对，保留原记录，不跨过冲突推算停留', () => {
  const e = (at: number, direction: string, key: string) =>
    ({ at, station: '南门', key, direction, pairable: true, plate: { number: '京A12345' } }) as Passage;
  const data = [
    e(10, 'in', 'a'),
    e(11, 'in', 'b'),
    e(11, 'out', 'c'),
    e(12, 'out', 'd'),
    e(13, 'in', 'e'),
    e(14, 'out', 'f'),
  ];
  const result = stays(data);
  expect(stays(data.reverse())).toEqual(result);
  expect(result).toHaveLength(5);
  expect(result.filter((t) => t.conflict).map((t) => t.entry.key)).toEqual(['b', 'c']);
  expect(result.filter((t) => t.elapsed != null).map((t) => t.entry.key)).toEqual(['f']);
  expect(result.filter((t) => t.elapsed == null && !t.conflict).map((t) => t.entry.key)).toEqual([
    'd',
    'a',
  ]);
});
test('长停留按天显示，未满一天保留秒', () => {
  expect(elapsed(86399999)).toBe('23 小时 59 分 59 秒');
  expect(elapsed(86400000)).toBe('1 天 0 小时 0 分');
  expect(elapsed(5068 * 3600000 + 3269000)).toBe('211 天 4 小时 54 分');
});
