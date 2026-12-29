import { test, expect } from '@playwright/test';
import { breakdown, bucket, groupCsv, groupFields } from '../src/lib/flowGroups';
import type { Task, Frame, Plate, Zone } from '../src/lib/types';
import {
  measure,
  hourly,
  byTime,
  summarize,
  overlaps,
  cautions,
  eventClip,
  clipList,
  signature,
} from '../src/lib/flow';
import { report, flowCsv } from '../src/lib/flowReport';

const midnight = new Date(2026, 11, 25).getTime();
const zone: Zone = {
  name: '路口',
  limit: 4,
  points: [
    [0, 0],
    [10000, 0],
    [10000, 10000],
    [0, 10000],
  ],
};
const timeline: Frame[] = [20, 24, 46, 58, 64, 80].map((x) => [
  [0, x - 3, 40, x + 3, 60],
  [1, 97 - x, 40, 103 - x, 60],
  [2, 97 - x, 45, 103 - x, 55],
]);
function video(id = 'a', captured: number | null = midnight - 200) {
  return {
    id,
    name: '车辆-A.mp4',
    kind: 'video',
    state: 'done',
    width: 100,
    height: 100,
    frames: 6,
    fps: 10,
    context: { captured, station: '东门', direction: 'in', version: 1 },
    plates: [0, 1, 2].map(
      (idx) =>
        ({
          idx,
          first: 0,
          last: 5,
          hits: 6,
          gaps: [],
          number: '京A12345',
          decision: idx === 2 ? 'ignored' : 'confirmed',
          version: idx,
        }) as Plate,
    ),
    zones: { items: [zone], version: 1 },
  } as Task;
}
const fixture = (id = 'a', clock: number | null = midnight - 200) =>
  measure(video(id, clock), timeline, {});
test('车流分析统计方向、不同号码与跨日时段，缺时间不借用导入时间', () => {
  const result = fixture(),
    untimed = fixture('b', null);
  expect(result.events.map((e) => e.label)).toEqual(['路口', '路口', '向右', '向左']);
  expect(result.events[2].when).toBe(midnight);
  const all = [...untimed.events, ...result.events].sort(byTime);
  expect(all.at(-1)?.when).toBeNull();
  expect(summarize(all)).toEqual({ crossings: 4, numbers: 1, visits: 4, late: 4, missing: 4 });
  expect(hourly(all)[0]).toEqual({ line: 2, zone: 0 });
  expect(hourly(all)[23]).toEqual({ line: 0, zone: 2 });
  expect(cautions([result, untimed]).join('')).toContain('缺少拍摄时间');
});
test('车流分析沿用规则、临时覆盖、断帧和过期复核保护', () => {
  const t = video();
  const sig = signature(t);
  t.plates[0].gaps = [[1, 5]];
  t.plates[0].hits = 2;
  const r = measure(t, timeline, {});
  expect(r.events.every((e) => e.idx === 1)).toBeTruthy();
  expect(r.legacy).toBe(false);
  delete t.plates[0].gaps;
  expect(measure(t, timeline, {}).legacy).toBe(true);
  expect(signature(t)).toBe(sig);
  t.plates[0].version++;
  expect(signature(t)).not.toBe(sig);
  expect(measure(t, timeline, { line: { axis: 'y', position: 50 }, zones: [] }).events).toEqual([]);
  expect(measure(t, timeline, { line: { axis: 'x', position: 2 } }).events).toHaveLength(2);
  expect(t.zones!.items).toHaveLength(1);
  expect(() => measure(t, timeline.slice(0, 3), {})).toThrow(/轨迹长度/);
});
test('车流分析重叠提示覆盖嵌套视频，忽略相邻片段、其他点位、相反方向和未知时间', () => {
  const a = fixture('a', 1000);
  a.frames = 120;
  const b = fixture('b', 1200),
    c = fixture('c', 8400),
    d = fixture('d', 13000);
  const e = fixture('e', 12600);
  e.station = '西门';
  const f = fixture('f', 8400);
  f.gate = '出口';
  const g = fixture('g', null);
  const x = fixture('x', 8500);
  x.station = '';
  expect([...overlaps([b, c, e, f, x, d, g, a])].sort()).toEqual(['a', 'b', 'c']);
});
test('片段导出按源合并重叠或相邻片段，保留单帧、编号、顺序和复核版本', () => {
  const a = fixture('a'),
    b = fixture('b');
  const rows = [b, a];
  expect(eventClip(a.events[2], a, 0)).toMatchObject({ start: 2, end: 3, tracks: [[0, 0]] });
  expect(eventClip(a.events[3], a, 3)).toMatchObject({ start: 0, end: 6, tracks: [[1, 1]] });
  const events = [...a.events, ...b.events];
  const clips = clipList(events, rows, 1, true);
  expect(clips.map((c) => c.id)).toEqual(['b', 'a']);
  expect(clips[0].tracks).toEqual([
    [0, 0],
    [1, 1],
  ]);
  expect(clips[0].keys).toHaveLength(4);
  expect(clipList(events, rows, 1, false)).toHaveLength(8);
  const gap = (n: number) => ({ ...a.events[2], first: n, last: n, key: 'at' + n });
  expect(clipList([gap(5), gap(1), gap(0)], rows, 0, true).map((c) => [c.start, c.end])).toEqual([
    [0, 2],
    [5, 6],
  ]);
  const csv = flowCsv(events, rows, clips);
  expect(csv[1].slice(0, 4)).toEqual(['clip-002.mp4', 1, 6, 'a']);
  expect(csv[5].slice(0, 4)).toEqual(['clip-001.mp4', 1, 6, 'b']);
  expect(csv.every((row) => row.length === csv[0].length)).toBeTruthy();
});
test('车流分析离线报告转义外部文本，编号模式去除原号、文件名、错误正文', () => {
  const a = fixture(),
    attack = '<img src=x onerror=alert(1)>';
  a.station = attack;
  a.name = '车辆-A.mp4<script>globalThis.X=1</script>';
  const issues = [{ id: 'other', name: '车牌记录.mp4', error: '京A12345' }];
  const safe = report([a], a.events, issues, true, '已按号码筛选');
  expect(safe).not.toMatch(/<img|<script|车辆-A|京A12345|车牌记录/);
  expect(safe).toContain('P001');
  expect(safe).toContain('&lt;img');
  const plain = report([a], a.events.slice(2), issues, false, attack);
  expect(plain).not.toMatch(/<img|<script/);
  expect(plain).toContain('京A12345');
  expect(plain).toContain('车辆-A.mp4&lt;script&gt;');
  expect(plain).toContain('2 条事件');
});

test('车流分析按点位和时间分组，区分同名不同阈值、不同日期和未填点位', () => {
  const a = fixture('a'),
    b = fixture('b'),
    c = fixture('c', null);
  b.zones = [{ ...zone, limit: 9 }];
  c.station = '';
  const rows = [a, b, c];
  const events = rows.flatMap((r) => r.events);
  const setting = { by: 'site', period: 'quarter' } as const;
  const groups = breakdown(rows, events, setting);
  expect(groups).toHaveLength(5);
  const first = groups.find((g) => g.kind === 'line' && g.sources.size === 2)!;
  expect(groupFields(first)).toEqual(['2026-12-25 00:00', '东门 · 入口', 2, 4, 1, 2, 2, 0, 0]);
  expect(groups.filter((g) => g.time === '2026-12-24 23:45').map((g) => g.threshold)).toEqual([
    0.4, 0.9,
  ]);
  expect(groups.filter((g) => g.title === '未填点位 · V03')).toHaveLength(2);
  expect(bucket(midnight + 900000, 'quarter')).toBe('2026-12-25 00:15');
  expect(bucket(midnight + 900000, 'hour')).toBe('2026-12-25 00:00');
  expect(bucket(midnight, 'day')).toBe('2026-12-25');
  const csv = groupCsv(groups, setting);
  expect(csv.every((r) => r.length === csv[0].length)).toBeTruthy();
  expect(csv.flat().join('')).not.toMatch(/京A12345|车辆-A/);
  expect(csv.find((r) => r.includes('路口'))?.slice(-2)).toEqual(['0.60', '0.60']);
  const nextDay = fixture('d', midnight + 86400000);
  const other = fixture('e', midnight);
  other.gate = '出口';
  const more = [a, nextDay, other];
  const hits = more.flatMap((r) => r.events.filter((e) => e.kind === 'line'));
  expect(breakdown(more, hits, { by: 'all', period: 'day' })).toHaveLength(2);
  expect(breakdown(more, hits, { by: 'site', period: 'all' })).toHaveLength(2);
  expect(breakdown(more, hits, { by: 'source', period: 'all' })).toHaveLength(3);
});
