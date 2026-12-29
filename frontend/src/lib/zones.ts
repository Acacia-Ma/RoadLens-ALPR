import { tr } from './i18n';
import type { Plate, Vertex, Zone } from './types';
import type { Center } from './crossings';

export const colors = ['#ff793d', '#26d7c7', '#9ba2ff', '#ffcf53', '#fa80ae', '#62da86'];
export function freshZone(index: number, used: Zone[]): Zone {
  let n = 1;
  while (used.some((z) => z.name.trim() === tr('区域 ') + n)) n++;
  const shift = [0, -1800, 1800, 0, -1300, 1300][index] || 0;
  const y = index >= 3 ? 1000 : 0;
  return {
    name: tr('区域 ') + n,
    limit: 10,
    points: [
      [3400 + shift, 3000 + y],
      [6600 + shift, 3000 + y],
      [7800 + shift, 8250 + y],
      [2200 + shift, 8250 + y],
    ],
  };
}
function cross(a: Vertex, b: Vertex, x: number, y: number) {
  return (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]);
}
function intersect(a: Vertex, b: Vertex, c: Vertex, d: Vertex) {
  for (let axis = 0; axis < 2; axis++) {
    if (
      Math.max(a[axis], b[axis]) < Math.min(c[axis], d[axis]) ||
      Math.max(c[axis], d[axis]) < Math.min(a[axis], b[axis])
    )
      return false;
  }
  return cross(a, b, ...c) * cross(a, b, ...d) <= 0 && cross(c, d, ...a) * cross(c, d, ...b) <= 0;
}
export function validShape(points: Vertex[]) {
  const n = points.length;
  if (n < 3 || n > 12 || new Set(points.map((p) => p.join(','))).size !== n) return false;
  let area = 0;
  for (let i = 0; i < n; i++) {
    const a = points[i],
      b = points[(i + 1) % n],
      c = points[(i + 2) % n];
    if (a.some((v) => !Number.isInteger(v) || v < 0 || v > 10000)) return false;
    if (cross(a, b, ...c) === 0 && (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0)
      return false;
    area += a[0] * b[1] - b[0] * a[1];
    for (let j = i + 2; j < n; j++) {
      if ((i > 0 || j < n - 1) && intersect(a, b, points[j], points[(j + 1) % n])) return false;
    }
  }
  return Math.abs(area) >= 100000;
}
export function contains(points: Vertex[], x: number, y: number) {
  let inside = false;
  for (let i = 0, j = points.length - 1; i < points.length; j = i++) {
    const a = points[i],
      b = points[j];
    if (
      cross(a, b, x, y) === 0 &&
      x >= Math.min(a[0], b[0]) &&
      x <= Math.max(a[0], b[0]) &&
      y >= Math.min(a[1], b[1]) &&
      y <= Math.max(a[1], b[1])
    )
      return true;
    if (a[1] > y !== b[1] > y && x < ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]) + a[0])
      inside = !inside;
  }
  return inside;
}
export interface Segment {
  plate: Plate;
  first: number;
  last: number;
  hits: number;
  duration: number;
  late: boolean;
}
// Only stable visits count. Allow one missing or outlying frame inside a visit,
// never extrapolate past the first/last in-zone observation.
export function visits(
  tracks: Center[][],
  plates: Plate[],
  width: number,
  height: number,
  fps: number,
  zone: Zone,
) {
  const found: Segment[] = [];
  const { points } = zone;
  if (!validShape(points) || !(fps > 0 && width > 0 && height > 0)) return found;
  const xs = points.map((p) => p[0]),
    ys = points.map((p) => p[1]);
  const l = Math.min(...xs),
    r = Math.max(...xs),
    u = Math.min(...ys),
    b = Math.max(...ys);
  for (const plate of plates) {
    if (plate.decision === 'ignored') continue;
    let first = -1,
      last = -1,
      hits = 0;
    const flush = () => {
      if (hits >= 2) {
        const duration = (last - first + 1) / fps;
        found.push({ plate, first, last, hits, duration, late: duration * 10 + 1e-8 >= zone.limit });
      }
      hits = 0;
    };
    for (const p of tracks[plate.idx] || []) {
      const x = (p.x * 10000) / width,
        y = (p.y * 10000) / height;
      if (x < l || x > r || y < u || y > b || !contains(points, x, y)) continue;
      if (p.frame - last > 2 || (hits === 1 && p.frame - last > 1)) flush();
      if (!hits) first = p.frame;
      hits++;
      last = p.frame;
    }
    flush();
  }
  return found.sort((a, b) => a.first - b.first || a.plate.idx - b.plate.idx);
}

// Heat intensity is proportional to the number of observed plate centers nearby.
export function paintHeat(
  canvas: HTMLCanvasElement,
  tracks: Center[][],
  plates: Plate[],
  width: number,
  height: number,
) {
  const scale = 320 / Math.max(width, height);
  const w = (canvas.width = Math.max(1, Math.round(width * scale))),
    h = (canvas.height = Math.max(1, Math.round(height * scale)));
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const counts = new Uint32Array(w * h),
    smooth = new Float32Array(w * h);
  for (const plate of plates) {
    if (plate.decision === 'ignored') continue;
    for (const p of tracks[plate.idx] || []) {
      const x = Math.min(w - 1, Math.max(0, Math.round(p.x * scale))),
        y = Math.min(h - 1, Math.max(0, Math.round(p.y * scale)));
      counts[y * w + x]++;
    }
  }
  const radius = 14;
  const kernel = Array.from({ length: radius + 1 }, (_, n) => Math.exp((-n * n) / 58));
  // Separable kernel keeps rendering time bounded even for a long clip.
  for (let i = 0; i < counts.length; i++) {
    if (!counts[i]) continue;
    const x = i % w;
    for (let d = Math.max(-radius, -x); d <= Math.min(radius, w - 1 - x); d++)
      smooth[i + d] += counts[i] * kernel[Math.abs(d)];
  }
  const field = new Float32Array(w * h);
  let peak = 0;
  for (let i = 0; i < smooth.length; i++) {
    if (!smooth[i]) continue;
    const y = Math.floor(i / w);
    for (let d = Math.max(-radius, -y); d <= Math.min(radius, h - 1 - y); d++) {
      const pos = i + d * w;
      field[pos] += smooth[i] * kernel[Math.abs(d)];
      peak = Math.max(peak, field[pos]);
    }
  }
  if (!peak) return;
  const image = ctx.createImageData(w, h),
    colors = [
      [13, 64, 210],
      [11, 174, 244],
      [51, 232, 153],
      [255, 231, 65],
      [251, 62, 31],
    ];
  for (let i = 0; i < field.length; i++) {
    const value = Math.sqrt(field[i] / peak);
    if (value < 0.04) continue;
    const n = Math.min(3, Math.floor(value * 4)),
      t = value * 4 - n;
    for (let j = 0; j < 3; j++) image.data[i * 4 + j] = colors[n][j] * (1 - t) + colors[n + 1][j] * t;
    image.data[i * 4 + 3] = Math.min(215, value * 390);
  }
  ctx.putImageData(image, 0, 0);
}
