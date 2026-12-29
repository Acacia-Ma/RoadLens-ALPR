import type { Capture, Segment } from './types';

export type Evidence = Pick<Capture, 'captured' | 'timeSource'>;
export type FileSlot = { file: File; error?: string; task?: string; segment?: Segment };
export const video = (file: File) => /\.(mp4|m4v|mov|mkv|webm|avi)$/i.test(file.name);
export const supported = (file: File) => video(file) || /\.(jpe?g|webp|png|bmp)$/i.test(file.name);
export function validTime(value: number) {
  return Number.isSafeInteger(value) && value >= 0 && value < 4102444800000;
}

function timestamp(parts: string[], offset?: string) {
  const [y, m, d, h, i, s] = parts.map(Number);
  if (y < 1970 || y >= 2100 || m < 1 || m > 12 || d < 1 || d > 31 || h > 23 || i > 59 || s > 59)
    return null;
  const utc = new Date(Date.UTC(y, m - 1, d, h, i, s));
  if (utc.getUTCMonth() !== m - 1 || utc.getUTCDate() !== d) return null;
  let result: number;
  if (offset) {
    const match = /^([+-])(\d{2}):(\d{2})$/.exec(offset);
    if (
      !match ||
      Number(match[2]) > 14 ||
      Number(match[3]) >= 60 ||
      (match[2] === '14' && match[3] !== '00')
    )
      return null;
    result =
      utc.getTime() - (match[1] === '-' ? -1 : 1) * (Number(match[2]) * 60 + Number(match[3])) * 60000;
  } else {
    const local = new Date(y, m - 1, d, h, i, s);
    if (local.getHours() !== h || local.getDate() !== d) return null;
    result = local.getTime();
  }
  return validTime(result) ? result : null;
}
export function fileNameTime(name: string) {
  const hits = [
    ...name
      .normalize('NFKC')
      .matchAll(
        /(?:^|[^\d])((?:19|20)\d{2})[-_.]?(\d{2})[-_.]?(\d{2})[T _.-]?(\d{2})[-_.:]?(\d{2})[-_.:]?(\d{2})(?!\d)/g,
      ),
  ];
  if (hits.length !== 1) return null;
  return timestamp(hits[0].slice(1, 7));
}

// Only the original shooting timestamp and its optional UTC offset are read.
// All TIFF offsets are relative to this bounded JPEG APP1 segment.
function originalTime(view: DataView) {
  const order = view.getUint16(0),
    le = order === 0x4949;
  if (!le && order !== 0x4d4d) return null;
  const u16 = (pos: number) => view.getUint16(pos, le);
  const u32 = (pos: number) => view.getUint32(pos, le);
  if (u16(2) !== 42) return null;
  function find(dir: number, tag: number) {
    if (dir < 8 || dir + 2 > view.byteLength) return;
    const size = u16(dir);
    if (dir + 2 + 12 * size > view.byteLength) return;
    for (let n = 0; n < size; n++) {
      const pos = dir + 2 + n * 12;
      if (u16(pos) === tag) return pos;
    }
  }
  const base = u32(4);
  const pointer = find(base, 0x8769);
  const exif = pointer && u16(pointer + 2) === 4 && u32(pointer + 4) === 1 ? u32(pointer + 8) : base;
  function text(tag: number) {
    const pos = find(exif, tag) ?? find(base, tag);
    if (!pos || u16(pos + 2) !== 2) return '';
    const length = u32(pos + 4);
    if (length < 6 || length > 32) return '';
    const off = u32(pos + 8);
    if (off + length > view.byteLength) return '';
    let value = '';
    for (let n = 0; n < length; n++) {
      const c = view.getUint8(off + n);
      if (c === 0) break;
      value += String.fromCharCode(c);
    }
    return value.trim();
  }
  const raw = text(0x9003);
  const match = /^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})$/.exec(raw);
  if (!match) return null;
  return timestamp(match.slice(1), text(0x9011));
}
export function jpegTime(buffer: ArrayBuffer) {
  try {
    const bytes = new DataView(buffer);
    if (bytes.getUint16(0) !== 0xffd8) return null;
    let p = 2;
    while (p + 4 <= bytes.byteLength && bytes.getUint8(p) === 255) {
      while (bytes.getUint8(p) === 255) p++;
      const marker = bytes.getUint8(p++);
      if (marker === 0xda || marker === 0xd9) break;
      const length = bytes.getUint16(p);
      if (length < 2 || p + length > bytes.byteLength) break;
      if (
        marker === 0xe1 &&
        length >= 16 &&
        bytes.getUint32(p + 2) === 0x45786966 &&
        bytes.getUint16(p + 6) === 0
      ) {
        return originalTime(new DataView(buffer, p + 8, length - 8));
      }
      p += length;
    }
  } catch {
    return null;
  }
  return null;
}
export async function readTime(file: File): Promise<Evidence> {
  if (/\.jpe?g$/i.test(file.name)) {
    const captured = jpegTime(await file.slice(0, 1024 * 1024).arrayBuffer());
    if (captured != null) return { captured, timeSource: 'exif' };
  }
  const captured = fileNameTime(file.name);
  return captured == null ? { captured: null } : { captured, timeSource: 'filename' };
}
export async function sameFile(a: Blob, b: Blob, cancelled: () => boolean) {
  if (a.size !== b.size) return false;
  const chunk = 2 * 1024 ** 2;
  for (let off = 0; off < a.size; off += chunk) {
    if (cancelled()) return false;
    const [l, r] = await Promise.all([a, b].map((f) => f.slice(off, off + chunk).arrayBuffer()));
    if (l.byteLength !== r.byteLength || l.byteLength !== Math.min(a.size - off, chunk)) return false;
    const size = Math.floor(l.byteLength / 4);
    const x = new Uint32Array(l, 0, size),
      y = new Uint32Array(r, 0, size);
    for (let i = 0; i < size; i++) if (x[i] !== y[i]) return false;
    const lastL = new Uint8Array(l),
      lastR = new Uint8Array(r);
    for (let i = size * 4; i < l.byteLength; i++) if (lastL[i] !== lastR[i]) return false;
  }
  return true;
}
export async function duplicates(
  files: File[],
  progress: (n: number) => void,
  cancelled: () => boolean,
  scopes: string[] = [],
) {
  const count = new Map<number, number>();
  for (const file of files) count.set(file.size, (count.get(file.size) || 0) + 1);
  const matches = new Map<number, number>();
  const candidates = new Map<string, number[]>();
  for (const [i, file] of files.entries()) {
    if (cancelled()) break;
    progress(i + 1);
    if (!file.size || count.get(file.size) === 1) continue;
    // Fingerprint a small header to avoid comparing every same-size photo pair.
    // A full byte comparison is still required, even for identical headers.
    const prefix = await file.slice(0, 65536).arrayBuffer();
    const id =
      (scopes[i] ?? '') +
      ':' +
      file.size +
      ':' +
      Array.from(new Uint32Array(await crypto.subtle.digest('SHA-256', prefix))).join('-');
    const prior = candidates.get(id) || [];
    for (const n of prior) {
      if (cancelled()) return matches;
      if (await sameFile(file, files[n], cancelled)) {
        matches.set(i, n);
        break;
      }
    }
    if (!matches.has(i)) prior.push(i);
    candidates.set(id, prior);
  }
  return matches;
}
