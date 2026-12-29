import { expect, test } from '@playwright/test';
import { firstCrossing, observed, observedBoxes, paths, trailPaths } from '../src/lib/crossings';
import { contains, validShape, visits } from '../src/lib/zones';
import type { Plate, Vertex } from '../src/lib/types';

const points: Vertex[] = [
  [1000, 1000],
  [8000, 1000],
  [8000, 8000],
  [1000, 8000],
];
test('区域支持凹多边形、边界和两种顶点方向，拒绝自交、重叠与极小面积', () => {
  expect(validShape(points)).toBeTruthy();
  const concave: Vertex[] = [
    [0, 0],
    [9000, 0],
    [9000, 2000],
    [3000, 2000],
    [3000, 9000],
    [0, 9000],
  ];
  expect(validShape(concave)).toBeTruthy();
  expect(contains(concave, 2000, 6000)).toBeTruthy();
  expect(contains(concave, 4500, 2000)).toBeTruthy();
  expect(contains(concave, 4500, 4500)).toBeFalsy();
  expect(contains([...points].reverse(), 5000, 5000)).toBeTruthy();
  for (const bad of [
    [points[0], points[2], points[3], points[1]],
    [
      [0, 0],
      [12, 0],
      [0, 12],
    ],
    [
      [0, 0],
      [8000, 0],
      [5000, 0],
      [0, 9000],
    ],
    [...points, points[0]],
    [
      [5000, 0],
      [5000, 5000],
      [-1, 5000],
    ],
  ]) {
    expect(validShape(bad as Vertex[])).toBeFalsy();
  }
});
test('区域估算须连续命中，容忍一次抖动、断开长空档、忽略手动排除的轨迹', () => {
  const run = [0, 1, 3, 4, 7, 8, 10, 13, 15, 18].map((frame) => ({ frame, x: 50, y: 50 }));
  const plates = [
    { idx: 0, decision: 'confirmed' },
    { idx: 1, decision: 'ignored' },
  ] as Plate[];
  const result = visits([run, run], plates, 100, 100, 10, { name: '测试', limit: 5, points });
  expect(result.map(({ first, last, hits, late }) => [first, last, hits, late])).toEqual([
    [0, 4, 4, true],
    [7, 10, 3, false],
  ]);
  expect(result[0].duration).toBe(0.5);
  expect(visits([run], plates, 1000, 100, 10, { name: '缩放', limit: 5, points })).toEqual([]);
});

test('遮挡插值帧不能当作实际观测，旧版无间隙信息仍可读取', () => {
  const track = Array.from({ length: 12 }, (_, frame) => ({ frame, x: 10, y: 20 }));
  const filtered = observed(track, {
    gaps: [
      [2, 6],
      [9, 11],
    ],
  } as Plate);
  expect(filtered.map((p) => p.frame)).toEqual([0, 1, 6, 7, 8, 11]);
  expect(observed(track, {} as Plate)).toBe(track);
});

test('计数与热力共用观测帧，跨遮挡断开轨迹线，保留原始遮挡框', () => {
  const plates = [
    {
      idx: 0,
      gaps: [
        [1, 2],
        [4, 5],
      ],
      decision: 'pending',
    },
    { idx: 1, decision: 'ignored' },
  ] as Plate[];
  const frames: import('../src/lib/types').Frame[] = [10, 20, 30, 60, 70, 80].map((x) => [
    [0, x, 0, x + 2, 4],
    [1, 0, 0, 2, 2],
  ]);
  const tracks = paths(frames, plates);
  expect(tracks[0].map((p) => p.frame)).toEqual([0, 2, 3, 5]);
  expect(firstCrossing(tracks[0], 'x', 50, 2)).toBeUndefined();
  expect(observedBoxes(frames[1], plates, 1)).toEqual([]);
  expect(observedBoxes(frames[3], plates, 3)).toEqual([[0, 60, 0, 62, 4]]);
  expect(observedBoxes(frames[4], plates, 4)).toEqual([]);
  expect(observedBoxes(frames[5], plates, 5)).toEqual([[0, 80, 0, 82, 4]]);
  expect(trailPaths(tracks, plates, 2)).toEqual([{ idx: 0, d: 'M11,2 M31,2 L61,2 M81,2' }]);
  expect(frames[1]).toHaveLength(2);
});
