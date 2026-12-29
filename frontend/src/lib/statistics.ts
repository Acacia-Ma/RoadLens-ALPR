import { tr } from './i18n';
import type { Task } from './types';

export function midnight(timestamp: number) {
  const d = new Date(timestamp);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
}

// Step by local calendar dates. An interval spanning a clock change may not have 24 hours.
export function daySeries(tasks: Task[], length: number, now: number) {
  const end = new Date(now);
  const rows = Array.from({ length }, (_, i) => {
    const day = new Date(end.getFullYear(), end.getMonth(), end.getDate() + i - length + 1);
    return {
      date: day.getTime(),
      name: day.getMonth() + 1 + '/' + day.getDate(),
      label: tr('{0} 月 {1} 日', day.getMonth() + 1, day.getDate()),
      tasks: [] as Task[],
      records: 0,
    };
  });
  const byDate = new Map(rows.map((r) => [r.date, r]));
  for (const t of tasks) {
    if (t.state !== 'done') continue;
    const bin = byDate.get(midnight(t.created));
    if (!bin) continue;
    bin.tasks.push(t);
    bin.records += t.plates.filter((p) => p.decision !== 'ignored').length;
  }
  return rows;
}

export function countScale(highest: number) {
  const power = 10 ** Math.max(0, Math.floor(Math.log10(Math.max(1, highest) / 4)));
  const step = ([1, 2, 3, 5, 8, 10].find((k) => k * power * 4 >= highest) ?? 10) * power;
  return [4, 3, 2, 1, 0].map((t) => t * step);
}

// Count the same saved records as the chart. An ignored read contributes to the
// review workload but does not represent a recognized plate.
export function taskMetrics(tasks: Task[]) {
  let records = 0,
    total = 0,
    pending = 0;
  const numbers = new Map<string, number>();
  for (const task of tasks) {
    for (const p of task.plates) {
      total++;
      if (p.decision === 'pending') pending++;
      if (p.decision === 'ignored') continue;
      records++;
      if (p.number) numbers.set(p.number, (numbers.get(p.number) ?? 0) + 1);
    }
  }
  return {
    count: tasks.length,
    records,
    numbers,
    pending,
    reviewRate: total ? (total - pending) / total : null,
  };
}

export function previousPeriod(tasks: Task[], first: number, days: number) {
  const end = new Date(first);
  end.setDate(end.getDate() - 1);
  const rows = daySeries(tasks, days, end.getTime());
  return {
    name: days === 1 ? rows[0].name : rows[0].name + ' – ' + rows[days - 1].name,
    ...taskMetrics(rows.flatMap((r) => r.tasks)),
  };
}

export function metricChange(current: number | null, previous: number | null, unit: string) {
  if (current == null || previous == null) return '—';
  const rate = unit === '个百分点';
  const change = rate ? Math.round((current - previous) * 1000) / 10 : current - previous;
  if (!change) return tr('持平');
  return (
    (change > 0 ? '+' : '−') + (rate ? Math.abs(change).toFixed(1) : Math.abs(change)) + ' ' + tr(unit)
  );
}
