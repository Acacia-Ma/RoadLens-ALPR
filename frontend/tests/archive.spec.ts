import { expect, test } from '@playwright/test';
import { byNumber, matcher, normalizePlate, validation } from '../src/lib/lookup';
import { HOUR, checkParking, parking, parkingNotes } from '../src/lib/parking';
import type { Passage } from '../src/lib/traffic';

let seq = 0;
function event(
  at: number,
  station: string,
  number: string,
  direction: 'in' | 'out',
  decision = 'confirmed',
  pairable = true,
) {
  return {
    at,
    station,
    direction,
    key: String(++seq),
    pairable,
    plate: { decision, number },
  } as Passage;
}
test('车牌检索规范化、通配符全号匹配与单字符差异', () => {
  expect(normalizePlate(' 沪Ａ · ６k-219')).toBe('沪A6K219');
  expect(matcher('ｋ２１', 'part')('沪A6K219')).toBe(true);
  expect(matcher('K21', 'exact')('沪A6K219')).toBe(false);
  expect(matcher('沪Ａ６Ｋ？１９', 'part')('沪A6K219')).toBe(true);
  expect(matcher('?19', 'part')('沪A6K219')).toBe(false);
  expect(matcher('*?19', 'part')('沪A6K219')).toBe(true);
  expect(matcher('沪**A*?*19*', 'part')('沪A6K219')).toBe(true);
  expect(matcher('沪[A]', 'part')('沪A6K219')).toBe(false);
  expect(validation('219', 'near')).toBeTruthy();
  expect(validation('沪A*', 'exact')).toBeTruthy();
  const similar = matcher('沪A6K219', 'near');
  for (const s of ['沪A6K219', '沪A6K21', '沪A6K218', '沪A6K2195', '沪A6K2A19', '沪6K219'])
    expect(similar(s)).toBe(true);
  for (const s of ['沪A6K2', '沪A6K280', '沪AA6K2198', '沪A6K291', '']) expect(similar(s)).toBe(false);
});
test('近似查车分组保留精确号码优先，忽略项不计入档案', () => {
  const groups = byNumber(
    [
      event(1, 'A', '沪A6K219', 'in'),
      event(2, 'B', '沪A6K218', 'in'),
      event(3, 'B', '沪A6K218', 'out'),
      event(4, 'A', '沪A6K219', 'out', 'ignored'),
    ],
    '沪A6K219',
    'near',
    true,
  );
  expect(groups.map((g) => g.number)).toEqual(['沪A6K219', '沪A6K218']);
  expect(groups[0].events).toHaveLength(1);
  expect(groups[1].events.map((e) => e.at)).toEqual([3, 2]);
});
test('看板按点位和截至时间重建，同号多次入场只计一次', () => {
  const t = 50 * HOUR;
  const data = [
    event(t - 27 * HOUR, 'A', '沪A12345', 'in'),
    event(t - 5 * HOUR, 'A', '沪A12345', 'in'),
    event(t - 3 * HOUR, 'A', '沪A12345', 'in'),
    event(t - 2 * HOUR, 'B', '沪A12345', 'in', 'pending'),
    event(t - 1 * HOUR, 'B', '沪A54321', 'out'),
    event(t + 1, 'A', '沪A12345', 'out'),
    event(t, 'A', '沪A45678', 'in', 'ignored'),
    event(t, 'A', '沪A12346', 'in', 'confirmed', false),
  ];
  const snap = parking(data, t);
  expect(snap.series).toHaveLength(25);
  expect(snap.series[0].count).toBe(1);
  expect(snap.series.at(-1)?.count).toBe(2);
  expect(snap.rows).toHaveLength(2);
  const a = parking(data, t, 'A').rows[0];
  expect(a.duration).toBe(3 * HOUR);
  expect(a.repeated).toBe(2);
  expect(a.multiSite).toBe(true);
  expect(checkParking(a)).toBe(true);
  expect(parkingNotes(a)).toEqual(['连续入口 × 3', '多点位未出']);
  expect(parking(data, t + 1, 'A').rows).toHaveLength(0);
  expect(parking(data, t + 1).rows[0].multiSite).toBe(false);
  expect(parking(data, t - 4 * HOUR).rows[0].repeated).toBe(1);
});
test('相同时刻冲突只进入待核对，后续明确事件可消解', () => {
  const data = [
    event(1, 'A', '沪A12345', 'in'),
    event(2, 'A', '沪A12345', 'in'),
    event(2, 'A', '沪A12345', 'out'),
  ];
  for (const rows of [data, [...data].reverse()]) {
    const snapshot = parking(rows, 2);
    expect(snapshot.rows).toHaveLength(0);
    expect(snapshot.series.at(-1)?.count).toBe(0);
    expect(snapshot.uncertain).toHaveLength(1);
    expect(parkingNotes(snapshot.uncertain[0])).toEqual(['同时进出']);
  }
  const next = parking([...data, event(3, 'A', '沪A12345', 'in')], 3);
  expect(next.uncertain).toHaveLength(0);
  expect(checkParking(next.rows[0])).toBe(false);
});

import { fileNameTime, jpegTime, sameFile } from '../src/lib/intake';

function exifBody() {
  const b = Buffer.alloc(84);
  b.write('II', 0);
  b.writeUInt16LE(42, 2);
  b.writeUInt32LE(8, 4);
  b.writeUInt16LE(1, 8);
  b.writeUInt16LE(0x8769, 10);
  b.writeUInt16LE(4, 12);
  b.writeUInt32LE(1, 14);
  b.writeUInt32LE(26, 18);
  b.writeUInt16LE(2, 26);
  b.writeUInt16LE(0x9003, 28);
  b.writeUInt16LE(2, 30);
  b.writeUInt32LE(20, 32);
  b.writeUInt32LE(56, 36);
  b.writeUInt16LE(0x9011, 40);
  b.writeUInt16LE(2, 42);
  b.writeUInt32LE(7, 44);
  b.writeUInt32LE(76, 48);
  b.write('2026:05:29 14:28:37\0', 56);
  b.write('+08:00\0', 76);
  const h = Buffer.from([255, 225, 0, 0, 69, 120, 105, 102, 0, 0]);
  h.writeUInt16BE(b.length + 8, 2);
  return Buffer.concat([h, b]);
}
test('文件名解析排除无效日历与歧义，EXIF 支持 UTC 偏移和损坏片段', () => {
  const valid = new Date(2024, 1, 29, 19, 30, 1).getTime();
  for (const name of ['cam-20240229_193001.jpg', '2024-02-29T19-30-01.jpg', '20240229193001.png'])
    expect(fileNameTime(name)).toBe(valid);
  for (const name of [
    '20230229_193001.jpg',
    '20240229_273001.jpg',
    '2024022919300123.jpg',
    '20240229_193001_20240229_203001.png',
  ])
    expect(fileNameTime(name)).toBeNull();
  const data = Uint8Array.from([255, 216, ...exifBody(), 255, 217]);
  expect(jpegTime(data.buffer)).toBe(Date.UTC(2026, 4, 29, 6, 28, 37));
  for (let i = 0; i < data.byteLength - 2; i++) expect(jpegTime(data.slice(0, i).buffer)).toBeNull();
  data.fill(255, 20, 36);
  expect(jpegTime(data.buffer)).toBeNull();
});
test('内容查重逐块核对，不漏掉最后一个字节且支持中途停止', async () => {
  const bytes = new Uint8Array(2 * 1024 ** 2 + 7);
  const a = new Blob([bytes]);
  expect(await sameFile(a, new Blob([bytes]), () => false)).toBe(true);
  bytes[bytes.length - 1] = 1;
  expect(await sameFile(a, new Blob([bytes]), () => false)).toBe(false);
  expect(await sameFile(a, a, () => true)).toBe(false);
});
