import { language, tr } from './i18n';
import { decision, PRODUCT, stamp } from './api';
import {
  breakdown,
  dimensions,
  periods,
  groupHead,
  groupFields,
  defaultGrouping,
  type Grouping,
} from './flowGroups';
import type { Analysis, FlowEvent, EventClip, FlowIssue } from './flow';
import { lineText, localInstant, summarize, cautions, hourly } from './flow';

export const clipName = (index: number) => 'clip-' + String(index + 1).padStart(3, '0') + '.mp4';
function sourceInfo(r: Analysis) {
  return [r.station || tr('未填点位'), tr(r.gate), localInstant(r.captured) || tr('未填拍摄时间')];
}
function eventFields(e: FlowEvent, r: Analysis) {
  return [
    e.idx + 1,
    decision[e.decision],
    e.kind === 'line' ? tr('过线') : tr('区域'),
    e.kind === 'line' ? tr(e.label) : e.label,
    localInstant(e.when),
    stamp(e.first / r.fps, true),
    e.first + 1,
    e.last + 1,
    e.zone == null ? '' : e.duration.toFixed(3),
    e.zone == null ? '' : r.zones[e.zone].limit / 10,
    e.zone == null ? '' : e.late ? tr('是') : tr('否'),
  ];
}
export function flowCsv(events: FlowEvent[], rows: Analysis[], clips?: EventClip[]) {
  const byId = new Map(rows.map((r) => [r.id, r]));
  const index = new Map<string, (string | number)[]>();
  clips?.forEach((c, i) => {
    for (const key of c.keys) index.set(key, [clipName(i), c.start + 1, c.end]);
  });
  return [
    [
      ...(clips ? [tr('片段文件'), tr('片段首帧'), tr('片段尾帧')] : []),
      tr('任务 ID'),
      tr('源视频'),
      tr('点位'),
      tr('方向'),
      tr('视频拍摄时间'),
      tr('车牌号码'),
      tr('轨迹序号'),
      tr('复核状态'),
      tr('事件'),
      tr('过线方向或区域'),
      tr('事件时间'),
      tr('视频位置'),
      tr('事件首帧'),
      tr('事件尾帧'),
      tr('停留秒数'),
      tr('阈值秒数'),
      tr('达到阈值'),
      tr('计数线'),
      tr('帧率'),
      tr('轨迹版本'),
    ],
    ...events.map((e) => {
      const r = byId.get(e.id)!;
      return [
        ...(index.get(e.key) || []),
        r.id,
        r.name,
        ...sourceInfo(r),
        e.number,
        ...eventFields(e, r),
        lineText(r.line),
        r.fps,
        e.version,
      ];
    }),
  ];
}
const esc = (x: unknown) =>
  String(x)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
function table(head: string[], body: (string | number)[][]) {
  return (
    '<table><thead><tr>' +
    head.map((c) => '<th>' + esc(c) + '</th>').join('') +
    '</tr></thead><tbody>' +
    body.map((r) => '<tr>' + r.map((c) => '<td>' + esc(c) + '</td>').join('') + '</tr>').join('') +
    '</tbody></table>'
  );
}
export function report(
  rows: Analysis[],
  events: FlowEvent[],
  issues: FlowIssue[],
  masked: boolean,
  scope: string,
  grouping: Grouping = defaultGrouping,
  style = '',
) {
  const groups = breakdown(rows, events, grouping);
  const sheets = (['line', 'zone'] as const).map((kind) => {
    const filtered = groups.filter((g) => g.kind === kind);
    if (!filtered.length) return '';
    return (
      '<h2>' +
      (kind === 'line' ? tr('方向流量') : tr('区域停留')) +
      ' · ' +
      dimensions[grouping.by] +
      ' · ' +
      periods[grouping.period] +
      '</h2><div>' +
      table(
        groupHead[kind].map((label) => tr(label)),
        filtered.map(groupFields),
      ) +
      '</div>'
    );
  });
  const total = summarize(events);
  const sources = new Map(rows.map((r, i) => [r.id, { r, name: 'V' + String(i + 1).padStart(2, '0') }]));
  const keys = new Map<string, string>();
  const plate = (n: string) => {
    if (!n) return tr('未读出');
    if (!masked) return n;
    if (!keys.has(n)) keys.set(n, 'P' + String(keys.size + 1).padStart(3, '0'));
    return keys.get(n)!;
  };
  const warnings = cautions(rows);
  const hour = hourly(events).flatMap((bin, i) =>
    bin.line + bin.zone
      ? [
          [
            String(i).padStart(2, '0') + ':00 – ' + String(i).padStart(2, '0') + ':59',
            bin.line,
            bin.zone,
          ],
        ]
      : [],
  );
  const parts = new Map<string, FlowEvent[]>();
  for (const e of events) {
    const list = parts.get(e.id) || [];
    list.push(e);
    parts.set(e.id, list);
  }
  const body = rows.map((r, i) => {
    const s = summarize(parts.get(r.id) || []);
    return [
      'V' + String(i + 1).padStart(2, '0') + (masked ? '' : ' · ' + r.name),
      ...sourceInfo(r),
      stamp(r.frames / r.fps, true),
      lineText(r.line),
      r.zones.map((z) => z.name + ' ≥ ' + z.limit / 10 + ' s').join(' / ') || '—',
      s.crossings,
      s.visits,
      s.late,
    ];
  });
  const details = events.map((e) => {
    const { r, name } = sources.get(e.id)!;
    return [
      name,
      plate(e.number),
      decision[e.decision],
      e.kind === 'line' ? tr('过线 · {0}', tr(e.label)) : tr('区域 · {0}', e.label),
      localInstant(e.when) || '—',
      stamp(e.first / r.fps, true),
      e.kind === 'line' ? e.first + 1 : e.first + 1 + ' – ' + (e.last + 1),
      e.kind === 'line' ? '—' : e.duration.toFixed(2) + ' s' + (e.late ? tr(' · 达阈值') : ''),
    ];
  });
  return [
    '<!doctype html><html lang="' +
      (language.value === 'en' ? 'en' : 'zh-CN') +
      '"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
    '<meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos; ; style-src &apos;unsafe-inline&apos;"><title>' +
      PRODUCT +
      ' · ' +
      tr('车流分析') +
      '</title>',
    '<style>' + style + '</style><body>',
    '<header><b>' +
      PRODUCT +
      '<span>YOLO26</span></b><time>' +
      tr('导出于') +
      ' ' +
      esc(localInstant(Date.now()).slice(0, 16)) +
      '</time></header><h1>' +
      tr('车流分析') +
      '</h1>',
    '<p>' +
      tr('{0} 段视频 · {1} 条事件 · ', rows.length, events.length) +
      esc(scope) +
      tr('。') +
      (masked
        ? tr('车牌及文件名已替换为本报告内的编号。点位、区域名称和时间仍可见。')
        : tr('包含车牌号码和文件名，请妥善保管。')) +
      '</p>',
    '<section>' +
      [
        [tr('过线次数'), total.crossings],
        [tr('不同过线号码'), total.numbers],
        [tr('区域停留'), total.visits],
        [tr('达到阈值'), total.late],
      ]
        .map(([label, count]) => '<span>' + label + '<b>' + count + '</b></span>')
        .join('') +
      '</section>',
    '<p>' +
      tr(
        '按筛选后的事件统计。每条轨迹仅计首次过线，过线号码按非空车牌去重。区域可重复进入，重叠区域分别计数。单次停留按首尾观测帧估算，不能直接判定违停。',
      ) +
      '</p>',
    ...warnings.map((w) => '<p>' + esc(w) + '</p>'),
    issues.length
      ? '<p>' +
        tr('有 {0} 段未能分析。', issues.length) +
        (masked
          ? ''
          : ' ' + esc(issues.map((i) => tr('{0}（{1}）', i.name, tr(i.error))).join(tr('、')))) +
        '</p>'
      : '',
    '<h2>' + tr('视频与规则') + '</h2><div>',
    table(
      [
        tr('视频'),
        tr('点位'),
        tr('出入'),
        tr('拍摄时间'),
        tr('时长'),
        tr('计数线'),
        tr('区域与阈值'),
        tr('过线次数'),
        tr('停留次数'),
        tr('达阈值'),
      ],
      body,
    ),
    '</div>',
    hour.length
      ? '<h2>' +
        tr('各小时事件数') +
        '</h2><p>' +
        tr('按事件开始时刻归入本地小时，同一小时跨日期合计。未填拍摄时间的事件不参与。') +
        '</p>' +
        table([tr('小时'), tr('过线次数'), tr('停留次数')], hour)
      : '',
    ...sheets,
    '<h2>' + tr('事件明细') + '</h2><div>',
    details.length
      ? table(
          [
            tr('视频'),
            tr('车牌'),
            tr('复核'),
            tr('事件'),
            tr('事件时间'),
            tr('视频位置'),
            tr('帧号'),
            tr('停留时长'),
          ],
          details,
        )
      : '<p>' + tr('此范围没有事件。') + '</p>',
    '</div><p>' +
      tr('帧号从 1 开始，含首尾帧。已忽略的轨迹不计。识别可能漏检或误读，请结合原片复核。') +
      '</p></body></html>',
  ].join('');
}
