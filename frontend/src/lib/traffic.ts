import { tr, localizedLabels } from './i18n';
import type { Capture, Entry, Group, Member } from './types';
import { date } from './api';

export const groups: Group[] = ['常驻', '访客', '关注', '其他'];
export const gates = localizedLabels({ in: '入口', out: '出口', unknown: '未指定' });
export const blankCapture = (): Capture => ({ captured: null, station: '', direction: 'unknown' });
export const localDay = (when: number) => date(when, true).slice(0, 10);
export const inputTime = (ms: number | null) => (ms == null ? '' : date(ms, true).replace(' ', 'T'));
export const expired = (item: Member, ms = Date.now()) => !!item.expires && item.expires < localDay(ms);

export function eventTime({ job, plate }: Entry) {
  if (job.context?.captured == null) return job.created;
  return job.context.captured + Math.round(((plate.first || 0) / (job.fps || 1)) * 1000);
}
export function eventOf(entry: Entry, index: Map<string, Member>) {
  const { plate, job } = entry;
  const at = eventTime(entry);
  const member = index.get(plate.number);
  const group = member ? (expired(member, at) ? '已过期' : member.group) : '未登记';
  const station = job.context?.station || '';
  const direction = job.context?.direction || 'unknown';
  const captured = job.context?.captured != null;
  return {
    ...entry,
    at,
    member,
    group,
    station,
    direction,
    captured,
    pairable: !!(plate.number && station && captured && direction !== 'unknown'),
    key: job.id + ':' + plate.idx,
  };
}
export type Passage = ReturnType<typeof eventOf>;
export function passages(archive: Entry[], index: Map<string, Member>, includeFrames = false) {
  return archive
    .filter((e) => e.plate.decision !== 'ignored')
    .map((e) => eventOf(e, index))
    .filter((e) => includeFrames || !e.job.frameSource || e.pairable)
    .sort((a, b) => b.at - a.at);
}

// Pairing and occupancy must agree about simultaneous entry/exit records.
export function passageBatches(events: Passage[], until = Number.POSITIVE_INFINITY) {
  const ordered = events
    .filter((e) => e.pairable && e.at <= until && e.plate.decision !== 'ignored')
    .sort((a, b) => a.at - b.at || a.key.localeCompare(b.key));
  const batches: { id: string; entry: Passage; items: Passage[]; conflict: boolean }[] = [];
  const latest = new Map<string, (typeof batches)[number]>();
  for (const event of ordered) {
    const id = event.station + '\u0000' + event.plate.number;
    const same = latest.get(id);
    if (same?.entry.at === event.at) {
      same.items.push(event);
      same.conflict ||= same.entry.direction !== event.direction;
      if (event.plate.decision === 'pending') same.entry = event;
    } else {
      const batch = { id, entry: event, items: [event], conflict: false };
      batches.push(batch);
      latest.set(id, batch);
    }
  }
  return batches;
}

export interface Stay {
  conflict?: boolean;
  start?: Passage;
  end?: Passage;
  entry: Passage;
  elapsed?: number;
}
export function stays(events: Passage[]) {
  const trips: Stay[] = [];
  const pending = new Map<string, Passage>();
  for (const { id, items, conflict } of passageBatches(events)) {
    if (conflict) {
      const start = pending.get(id);
      if (start) trips.push({ start, entry: start });
      pending.delete(id);
      for (const e of items) {
        const side = e.direction === 'in' ? { start: e } : { end: e };
        trips.push({ ...side, entry: e, conflict: true });
      }
      continue;
    }
    for (const e of items) {
      const start = pending.get(id);
      if (e.direction === 'in') {
        if (start) trips.push({ start, entry: start });
        pending.set(id, e);
      } else {
        trips.push({ start, end: e, entry: e, elapsed: start ? e.at - start.at : undefined });
        pending.delete(id);
      }
    }
  }
  for (const start of pending.values()) trips.push({ start, entry: start });
  return trips.sort((a, b) => b.entry.at - a.entry.at);
}
export function elapsed(ms: number) {
  const secs = Math.floor(ms / 1000);
  const hours = Math.floor(secs / 3600);
  if (hours >= 24)
    return tr(
      '{0} 天 {1} 小时 {2} 分',
      Math.floor(hours / 24),
      hours % 24,
      Math.floor((secs % 3600) / 60),
    );
  return tr(
    '{0} 秒',
    (hours ? tr('{0} 小时 ', hours) : '') +
      (secs >= 60 ? tr('{0} 分 ', Math.floor((secs % 3600) / 60)) : '') +
      (secs % 60),
  );
}
