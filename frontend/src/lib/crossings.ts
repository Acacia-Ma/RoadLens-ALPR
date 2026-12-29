import type { CountLine, Frame, Plate } from './types';

export interface Center {
  frame: number;
  x: number;
  y: number;
}
export interface Crossing {
  plate: Plate;
  frame: number;
  forward: boolean;
  at: number;
}

export function observed(path: Center[], plate: Plate) {
  const gaps = plate.gaps;
  if (!gaps?.length) return path;
  let i = 0;
  return path.filter((p) => {
    while (i < gaps.length && p.frame >= gaps[i][1]) i++;
    return i >= gaps.length || p.frame < gaps[i][0];
  });
}

// The timeline also contains interpolated masks for privacy exports. Exclude
// them from analytics, while retaining the original frame numbers for seeking.
export function observedBoxes(row: Frame | undefined, plates: Plate[], frame: number) {
  return (row || []).filter(([idx]) => {
    const plate = plates[idx];
    if (!plate || plate.decision === 'ignored') return false;
    const gaps = plate.gaps;
    if (!gaps?.length) return true;
    let lo = 0,
      hi = gaps.length;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if (gaps[mid][1] <= frame) lo = mid + 1;
      else hi = mid;
    }
    return lo === gaps.length || frame < gaps[lo][0];
  });
}

export function trailPaths(tracks: Center[][], plates: Plate[], maxPoints: number) {
  return tracks.flatMap((path, idx) => {
    if (!path.length || plates[idx].decision === 'ignored') return [];
    const step = Math.max(1, Math.ceil(path.length / maxPoints));
    const commands: string[] = [];
    for (let i = 0; i < path.length; i++) {
      const p = path[i];
      const start = i === 0 || p.frame > path[i - 1].frame + 1;
      const end = i === path.length - 1 || p.frame + 1 < path[i + 1].frame;
      if (start || end || i % step === 0) commands.push((start ? 'M' : 'L') + p.x + ',' + p.y);
    }
    return [{ idx, d: commands.join(' ') }];
  });
}

export function paths(timeline: Frame[], plates: Plate[]) {
  const tracks: Center[][] = plates.map(() => []);
  timeline.forEach((row, frame) => {
    for (const [idx, x, y, r, b] of row) {
      tracks[idx]?.push({ frame, x: (x + r) / 2, y: (y + b) / 2 });
    }
  });
  return tracks.map((path, i) => observed(path, plates[i]));
}

// Track centers must stabilize on each side of a small deadband. Report the first
// crossing per track, using the sample nearest to the line as the replay frame.
export function firstCrossing(track: Center[], axis: CountLine['axis'], line: number, margin: number) {
  let stable = 0,
    pending = 0,
    run = 0,
    anchor = 0;
  for (let n = 0; n < track.length; n++) {
    if (n && track[n].frame > track[n - 1].frame + 1) run = 0;
    const delta = track[n][axis] - line;
    const side = Math.abs(delta) < margin ? 0 : Math.sign(delta);
    if (!side) {
      run = 0;
      pending = 0;
      continue;
    }
    if (side === stable) {
      anchor = n;
      run = 0;
      pending = 0;
      continue;
    }
    run = side === pending ? run + 1 : 1;
    pending = side;
    if (run < 2) continue;
    if (!stable) {
      stable = side;
      anchor = n;
      continue;
    }
    let nearest = track[anchor];
    for (let i = anchor + 1; i <= n; i++) {
      if (Math.abs(track[i][axis] - line) < Math.abs(nearest[axis] - line)) nearest = track[i];
    }
    return { frame: nearest.frame, forward: side > 0 };
  }
}

export function crossings(
  tracks: Center[][],
  plates: Plate[],
  axis: CountLine['axis'],
  line: number,
  margin: number,
  fps: number,
) {
  const events: Crossing[] = [];
  for (const plate of plates) {
    if (plate.decision === 'ignored') continue;
    const hit = firstCrossing(tracks[plate.idx] || [], axis, line, margin);
    if (hit) events.push({ plate, ...hit, at: hit.frame / fps });
  }
  return events.sort((a, b) => a.frame - b.frame);
}
