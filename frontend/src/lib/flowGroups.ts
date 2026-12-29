import { tr, localizedLabels } from './i18n';
import type { Analysis, FlowEvent } from './flow';
import { date } from './api';

export const periods = localizedLabels({
  all: '整个时段',
  day: '每天',
  hour: '每小时',
  quarter: '每 15 分钟',
});
export const dimensions = localizedLabels({
  site: '按点位和出入方向',
  source: '按视频',
  all: '合并所有视频',
});
export interface Grouping {
  period: keyof typeof periods;
  by: keyof typeof dimensions;
}
export const defaultGrouping: Grouping = { period: 'all', by: 'site' };
export interface GroupRow {
  title: string;
  time: string;
  kind: FlowEvent['kind'];
  area: string;
  threshold: number | null;
  keys: string[];
  sources: Set<string>;
  numbers: Set<string>;
  directions: Record<string, number>;
  late: number;
  duration: number;
  longest: number;
}
export function bucket(ms: number | null, period: Grouping['period']) {
  if (period === 'all') return tr('整个时段');
  if (ms === null) return tr('未填拍摄时间');
  const stamp = date(ms, true);
  if (period === 'day') return stamp.slice(0, 10);
  const m = period === 'quarter' ? Math.floor(Number(stamp.slice(14, 16)) / 15) * 15 : 0;
  return stamp.slice(0, 14) + String(m).padStart(2, '0');
}

export function breakdown(rows: Analysis[], events: FlowEvent[], setting: Grouping) {
  const groups = new Map<string, GroupRow>();
  const lookup = new Map(
    rows.map((r, i) => {
      const video = 'V' + String(i + 1).padStart(2, '0');
      const title =
        setting.by === 'all'
          ? tr('全部视频')
          : setting.by === 'source'
            ? video
            : r.station
              ? r.station + ' · ' + tr(r.gate)
              : tr('未填点位 · {0}', video);
      const key =
        setting.by === 'all'
          ? null
          : setting.by === 'source' || !r.station
            ? [r.id]
            : [r.station, r.gate];
      return [r.id, { r, title, key }] as const;
    }),
  );
  for (const e of events) {
    const { r, title, key } = lookup.get(e.id)!;
    const time = bucket(e.when, setting.period);
    const z = e.zone === undefined ? undefined : r.zones[e.zone];
    const area = z?.name || '';
    const threshold = z ? z.limit / 10 : null;
    const id = JSON.stringify([key, time, e.kind, area, threshold]);
    let g = groups.get(id);
    if (!g) {
      g = {
        title,
        time,
        kind: e.kind,
        area,
        threshold,
        keys: [],
        sources: new Set(),
        numbers: new Set(),
        directions: { 向左: 0, 向右: 0, 向上: 0, 向下: 0 },
        late: 0,
        duration: 0,
        longest: 0,
      };
      groups.set(id, g);
    }
    g.keys.push(e.key);
    g.sources.add(e.id);
    if (e.number) g.numbers.add(e.number);
    if (e.kind === 'line') g.directions[e.label]++;
    if (e.late) g.late++;
    g.duration += e.duration;
    g.longest = Math.max(g.longest, e.duration);
  }
  return [...groups.values()].sort((a, b) =>
    a.time === b.time
      ? a.title.localeCompare(b.title, 'zh-CN') ||
        a.kind.localeCompare(b.kind) ||
        a.area.localeCompare(b.area, 'zh-CN') ||
        (a.threshold || 0) - (b.threshold || 0)
      : a.time < b.time
        ? -1
        : 1,
  );
}

export const groupHead = {
  line: ['时段起点', '分组', '视频数', '过线次数', '不同号码', '向左', '向右', '向上', '向下'],
  zone: [
    '时段起点',
    '分组',
    '视频数',
    '区域',
    '阈值 (s)',
    '停留次数',
    '不同号码',
    '达阈值',
    '平均 (s)',
    '最长 (s)',
  ],
};
export function groupFields(g: GroupRow) {
  const base = [g.time, g.title, g.sources.size];
  if (g.kind === 'line')
    return [
      ...base,
      g.keys.length,
      g.numbers.size,
      ...['向左', '向右', '向上', '向下'].map((s) => g.directions[s]),
    ];
  return [
    ...base,
    g.area,
    g.threshold!,
    g.keys.length,
    g.numbers.size,
    g.late,
    (g.duration / g.keys.length).toFixed(2),
    g.longest.toFixed(2),
  ];
}
export function groupCsv(groups: GroupRow[], setting: Grouping) {
  return [
    [
      tr('汇总范围'),
      tr('时间粒度'),
      tr('时段起点'),
      tr('分组'),
      tr('视频数'),
      tr('事件'),
      tr('次数'),
      tr('不同号码'),
      tr('向左'),
      tr('向右'),
      tr('向上'),
      tr('向下'),
      tr('区域'),
      tr('阈值 (s)'),
      tr('达阈值'),
      tr('平均 (s)'),
      tr('最长 (s)'),
    ],
    ...groups.map((g) => {
      const cells = groupFields(g);
      return [
        dimensions[setting.by],
        periods[setting.period],
        ...cells.slice(0, 3),
        ...(g.kind === 'line'
          ? [tr('过线'), ...cells.slice(3), '', '', '', '', '']
          : [tr('停留'), ...cells.slice(5, 7), '', '', '', '', ...cells.slice(3, 5), ...cells.slice(7)]),
      ];
    }),
  ];
}
export function groupLabel(g: GroupRow) {
  return (
    g.title +
    ' · ' +
    g.time +
    ' · ' +
    (g.kind === 'line' ? tr('过线') : g.area + ' ≥ ' + g.threshold + ' s')
  );
}
