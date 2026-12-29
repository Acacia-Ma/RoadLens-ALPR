import type { Task, Frame, Decision, ClipSpan, CountLine, Zone, Plate } from './types';
import { paths, crossings } from './crossings';
import { visits } from './zones';
import { tr } from './i18n';
import { date } from './api';
import { gates } from './traffic';

export interface Rule {
  // The demo creates a temporary, localizable zone. User-defined names are data.
  demo?: boolean;
  source?: { id: string; version: string };
  line?: CountLine;
  zones?: Zone[];
}

export interface FlowEvent {
  key: string;
  id: string;
  kind: 'line' | 'zone';
  label: string;
  filterKey?: string;
  zone?: number;
  idx: number;
  number: string;
  version: number;
  decision: Decision;
  first: number;
  last: number;
  duration: number;
  late: boolean;
  when: number | null;
}
export interface Analysis {
  id: string;
  signature: string;
  name: string;
  station: string;
  gate: string;
  captured: number | null;
  frames: number;
  fps: number;
  line: CountLine;
  zones: Zone[];
  legacy: boolean;
  events: FlowEvent[];
}
export interface FlowIssue {
  id: string;
  name: string;
  error: string;
}
export type ProgressMessage = { result: Analysis } | { issue: FlowIssue };
export interface AnalysisRequest {
  jobs: { id: string; name: string }[];
  rule: Rule;
}
export function signature(t: Task) {
  return JSON.stringify([
    t.id,
    t.state,
    t.frames,
    t.fps,
    t.counter?.version,
    t.zones?.version,
    t.context?.version,
    t.plates.map((p) => [p.idx, p.version, p.decision]),
  ]);
}
export const defaultLine: CountLine = { axis: 'x', position: 50 };
export const sourceVersion = (t: Task) => [t.counter?.version || 0, t.zones?.version || 0].join(':');
export function borrowed(t: Task): Rule {
  return {
    source: { id: t.id, version: sourceVersion(t) },
    line: t.counter || defaultLine,
    zones: t.zones?.items || [],
  };
}
export function lineText(line: CountLine) {
  return tr(line.axis === 'x' ? '竖线' : '横线') + ' ' + line.position + '%';
}
export function measure(task: Task, timeline: Frame[], rule: Rule): Analysis {
  const { frames, fps, width: w, height: h, plates } = task;
  if (
    !frames ||
    !fps ||
    !w ||
    !h ||
    task.state !== 'done' ||
    task.kind !== 'video' ||
    timeline.length !== frames
  )
    throw Error('视频信息与轨迹长度不匹配');
  const captured = task.context?.captured ?? null;
  const line = rule.line || task.counter || defaultLine;
  const zones = rule.zones ?? task.zones?.items ?? [];
  const tracks = paths(timeline, plates);
  const events: FlowEvent[] = [];
  const alongX = line.axis === 'x',
    extent = alongX ? w : h;
  function event(p: Plate, first: number, last: number, tag: string) {
    return {
      key: [task.id, p.idx, tag, first].join(':'),
      id: task.id,
      idx: p.idx,
      number: p.number,
      version: p.version,
      decision: p.decision,
      first,
      last,
      when: captured === null ? null : captured + Math.round((first * 1000) / fps!),
    };
  }
  for (const c of crossings(
    tracks,
    plates,
    line.axis,
    (extent * line.position) / 100,
    Math.max(2, extent * 0.004),
    fps,
  )) {
    events.push({
      ...event(c.plate, c.frame, c.frame, 'l'),
      kind: 'line',
      label: alongX ? (c.forward ? '向右' : '向左') : c.forward ? '向下' : '向上',
      duration: 0,
      late: false,
    });
  }
  zones.forEach((z, i) => {
    for (const v of visits(tracks, plates, w, h, fps, z)) {
      events.push({
        ...event(v.plate, v.first, v.last, 'z' + i),
        kind: 'zone',
        label: z.name,
        zone: i,
        duration: v.duration,
        late: v.late,
      });
    }
  });
  events.sort((a, b) => a.first - b.first || a.idx - b.idx);
  return {
    id: task.id,
    signature: signature(task),
    name: task.name,
    station: task.context?.station || '',
    gate: gates[task.context?.direction || 'unknown'],
    captured,
    frames,
    fps,
    line,
    zones,
    legacy: plates.some(
      (p) =>
        p.decision !== 'ignored' &&
        !p.gaps &&
        p.hits != null &&
        p.first != null &&
        p.last != null &&
        p.last - p.first + 1 > p.hits,
    ),
    events,
  };
}

export function byTime(a: FlowEvent, b: FlowEvent) {
  if (a.when == null || b.when == null) return Number(a.when == null) - Number(b.when == null);
  return a.when - b.when;
}
export function summarize(events: FlowEvent[]) {
  const numbers = new Set<string>();
  let crossings = 0,
    late = 0,
    missing = 0;
  for (const e of events) {
    if (e.kind === 'line') {
      crossings++;
      if (e.number) numbers.add(e.number);
    }
    if (e.late) late++;
    if (e.when === null) missing++;
  }
  return { crossings, numbers: numbers.size, visits: events.length - crossings, late, missing };
}
export function hourly(events: FlowEvent[]) {
  const bins = Array.from({ length: 24 }, () => ({ line: 0, zone: 0 }));
  for (const e of events) if (e.when != null) bins[new Date(e.when).getHours()][e.kind]++;
  return bins;
}
// Track the longest interval so nested recordings cannot hide later overlaps.
export function overlaps(rows: Analysis[]) {
  const active = new Map<string, { id: string; end: number }>();
  const ids = new Set<string>();
  for (const r of rows
    .filter((r) => r.captured != null && r.station)
    .sort((a, b) => a.captured! - b.captured!)) {
    const key = JSON.stringify([r.station, r.gate]),
      end = r.captured! + Math.round((1000 * r.frames) / r.fps);
    const head = active.get(key);
    if (head && head.end > r.captured!) {
      ids.add(r.id);
      ids.add(head.id);
    }
    if (!head || end > head.end) active.set(key, { id: r.id, end });
  }
  return ids;
}
export function cautions(rows: Analysis[]) {
  const warnings: string[] = [];
  const overlap = overlaps(rows).size,
    legacy = rows.filter((r) => r.legacy).length,
    noClock = rows.filter((r) => r.captured == null).length;
  if (overlap)
    warnings.push(tr('{0} 段视频在同一点位、同一出入方向有时间重叠，可能重复计数。', overlap));
  if (noClock) warnings.push(tr('{0} 段视频缺少拍摄时间，事件只计入总量和分段统计。', noClock));
  if (legacy) warnings.push(tr('{0} 段旧视频缺少断帧记录，可能包含插值位置。建议重新识别。', legacy));
  return warnings;
}
export function localInstant(ms: number | null) {
  return ms === null
    ? ''
    : date(ms, true) + '.' + String(new Date(ms).getMilliseconds()).padStart(3, '0');
}

export interface EventClip extends ClipSpan {
  id: string;
  tracks: [number, number][];
  keys: string[];
}
export function eventClip(e: FlowEvent, r: Analysis, padding: number): EventClip {
  const n = Math.max(0, Math.round(r.fps * padding));
  return {
    id: e.id,
    start: Math.max(0, e.first - n),
    end: Math.min(r.frames, e.last + 1 + n),
    tracks: [[e.idx, e.version]],
    keys: [e.key],
  };
}
export function clipList(events: FlowEvent[], rows: Analysis[], padding: number, merge: boolean) {
  const clips: EventClip[] = [];
  const bySource = new Map<string, FlowEvent[]>();
  for (const e of events) {
    const group = bySource.get(e.id) || [];
    group.push(e);
    bySource.set(e.id, group);
  }
  for (const row of rows) {
    const group = bySource.get(row.id) || [];
    for (const e of group.sort((a, b) => a.first - b.first || a.idx - b.idx)) {
      const clip = eventClip(e, row, padding);
      const last = clips.at(-1);
      if (merge && last?.id === row.id && clip.start <= last.end) {
        last.end = Math.max(last.end, clip.end);
        if (!last.tracks.some(([idx]) => idx === e.idx)) last.tracks.push([e.idx, e.version]);
        last.keys.push(e.key);
      } else clips.push(clip);
    }
  }
  return clips;
}
