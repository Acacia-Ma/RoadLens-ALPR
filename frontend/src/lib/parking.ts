import { tr } from './i18n';
import { passageBatches, type Passage } from './traffic';

export interface Parked {
  entry: Passage;
  duration: number;
  repeated: number;
  conflict: boolean;
  multiSite: boolean;
}
export const HOUR = 3_600_000;
export function parking(events: Passage[], until: number, station = '') {
  const batches = passageBatches(events, until);
  const parked = new Map<string, Parked>();
  const conflicts = new Map<string, Parked>();
  let count = 0,
    index = 0;
  const series = Array.from({ length: 25 }, (_, i) => {
    const at = until - (24 - i) * HOUR;
    while (index < batches.length && batches[index].entry.at <= at) {
      const { id, entry, conflict, items } = batches[index++];
      const prev = parked.get(id);
      const local = !station || station === entry.station;
      if (prev && local) count--;
      parked.delete(id);
      conflicts.delete(id);
      const row = { entry, conflict, multiSite: false, duration: until - entry.at, repeated: 0 };
      if (conflict) {
        conflicts.set(id, row);
      } else if (entry.direction === 'in') {
        row.repeated = (prev ? prev.repeated + 1 : 0) + items.length - 1;
        parked.set(id, row);
        if (local) count++;
      }
    }
    return { at, count };
  });
  const numbers = new Map<string, number>();
  for (const { entry: e } of parked.values())
    numbers.set(e.plate.number, (numbers.get(e.plate.number) || 0) + 1);
  const selected = (row: Parked) => !station || row.entry.station === station;
  const rows = Array.from(parked.values()).filter(selected);
  for (const row of rows) row.multiSite = (numbers.get(row.entry.plate.number) || 0) > 1;
  const uncertain = Array.from(conflicts.values()).filter(selected);
  return { series, rows, uncertain };
}
export const checkParking = (row: Parked) =>
  row.conflict || row.repeated > 0 || row.multiSite || row.entry.plate.decision === 'pending';
export function parkingNotes(row: Parked) {
  const msg = [];
  if (row.conflict) msg.push(tr('同时进出'));
  if (row.repeated) msg.push(tr('连续入口 × {0}', row.repeated + 1));
  if (row.multiSite) msg.push(tr('多点位未出'));
  if (row.entry.plate.decision === 'pending') msg.push(tr('号码待复核'));
  return msg;
}
