import { test, expect, type Page } from '@playwright/test';
import { readFile, realpath, writeFile } from 'node:fs/promises';
import { dirname, basename, join } from 'node:path';
import { tmpdir } from 'node:os';

const errors: string[] = [];
const go = async (p: Page) => {
  await p.goto('/');
  await expect(p.locator('.result')).toHaveCount(2, { timeout: 90000 });
};
const nav = (p: Page, item: string) => p.locator('nav').getByText(item, { exact: true }).click();
async function upload(p: Page, files: string[]) {
  await p.getByText('新建识别', { exact: true }).click();
  await p.locator('input[type=file]').setInputFiles(files);
  await p.getByRole('button', { name: /开始识别/ }).click();
  await expect(p).toHaveURL(/desk\/task/);
}
async function save(p: Page, choice: string) {
  await p.getByTitle('导出结果').click();
  await p.getByRole('dialog').getByText(choice, { exact: false }).first().click();
  const download = p.waitForEvent('download', { timeout: 60000 });
  await p.getByText('下载文件', { exact: true }).click();
  const item = await download;
  expect(item.suggestedFilename()).toMatch(/^RoadLens-ALPR-(?!RoadLens-ALPR-)/);
  expect(await item.failure()).toBeNull();
  const bytes = await readFile(await item.path());
  expect(bytes.length).toBeGreaterThan(100);
  return bytes;
}
async function decide(p: Page, action: string) {
  const question = p.getByRole('alertdialog');
  await expect(question).toBeVisible();
  await expect(question.getByRole('button', { name: '取消' })).toBeFocused();
  await question.getByRole('button', { name: action, exact: true }).click();
  await expect(question).toHaveCount(0);
}
test.beforeEach(async ({ page, request }) => {
  errors.length = 0;
  // Only this test server advertises temporary storage. Never clean a running user's catalog.
  const response = await request.get('/api/jobs');
  expect(response.headers()['x-roadlens-temporary-fixture']).toBe('1');
  const { jobs, registry } = await response.json();
  const headers = { 'X-RoadLens': '1' };
  if (jobs.length) {
    const cleanup = await request.post('/api/delete', {
      headers,
      data: { ids: jobs.map((job: { id: string }) => job.id) },
    });
    expect(cleanup.ok()).toBeTruthy();
  }
  const inventory = await request.get('/api/storage');
  expect(inventory.headers()['x-roadlens-temporary-fixture']).toBe('1');
  const { trash } = await inventory.json();
  if (trash.length) {
    const purged = await request.post('/api/trash/purge', { headers, data: { entries: trash } });
    expect(purged.ok()).toBeTruthy();
  }
  if (registry.length) {
    const cleanup = await request.post('/api/registry', {
      headers,
      data: { rows: registry, remove: true },
    });
    expect(cleanup.ok()).toBeTruthy();
  }
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('response', (res) => {
    if (res.status() >= 500) errors.push(res.url());
  });
});
test.afterEach(() => expect(errors).toEqual([]));

test('首屏真实模型输出、缩放、遮挡与导出', async ({ page: p }) => {
  await go(p);
  await expect(p.locator('.result .plate-number').first()).toContainText('沪A·6K219');
  await expect(p.locator('.result .plate-number').last()).toContainText('沪A·D58271');
  await p.getByText('遮挡', { exact: true }).click();
  await expect(p.locator('.mask .mark')).toHaveCount(2);
  await p.getByText('原图', { exact: true }).click();
  await expect(p.locator('.mark')).toHaveCount(0);
  await p.getByText('标注', { exact: true }).click();
  await p.getByTitle('放大 (+)').click();
  await expect(p.locator('.zoom')).toHaveText('125%');
  await p.locator('.mark').last().click();
  await expect(p.locator('.is-selected')).toContainText('沪A·D58271');
  await p.keyboard.press('ArrowLeft');
  await expect(p.locator('.is-selected')).toContainText('沪A·6K219');
  await p.locator('.char-toggle').first().click();
  await expect(p.locator('.char-list span')).toHaveCount(7);
  await p.getByTitle('导出结果').click();
  await p.getByText('遮挡图片', { exact: false }).first().click();
  await p.getByText(/预览并补充遮挡/).click();
  const bounds = await p.locator('.draw-area').boundingBox();
  await p.mouse.move(bounds!.x + 10, bounds!.y + 10);
  await p.mouse.down();
  await p.mouse.move(bounds!.x + 90, bounds!.y + 48);
  await p.mouse.up();
  await expect(p.locator('.draw-area > i')).toHaveCount(1);
  const pending = p.waitForRequest((r) => r.url().endsWith('/render'));
  const fileDownload = p.waitForEvent('download');
  await p.getByText('下载文件', { exact: true }).click();
  expect((await pending).postDataJSON().regions).toHaveLength(1);
  const image = await readFile(await (await fileDownload).path());
  expect(image.readUInt16BE(0)).toBe(0xffd8);
  const file = JSON.parse((await save(p, 'JSON 详情')).toString());
  expect(file.plates[0].points.length).toBe(4);
  expect(file.models['yolo26s-plate-detect.pt']).toMatch(/^edb14a05[a-f0-9]{56}$/);
  expect(file.models['plate_rec_color.pth']).toMatch(/^786833c1[a-f0-9]{56}$/);
  await nav(p, '任务中心');
  await expect(p.locator('tbody tr')).toHaveCount(0);
});

test('批量图片、改号、归档、复核、统计及删除', async ({ page: p }) => {
  await go(p);
  await upload(p, ['../material/imgs/double_yellow.jpg', '../material/imgs/single_green.jpg']);
  await expect(p.locator('.result .plate-number')).toContainText('京E·A5331');
  await expect(p.locator('.thumbnails .thumbnail')).toHaveCount(2);
  await p.locator('.thumbnails .thumbnail').last().click();
  await expect(p.locator('.result .plate-number')).toContainText('沪A·F71017');
  await p.getByText('修正', { exact: true }).click();
  await p.getByLabel('复核号码').fill('沪a·12345');
  await p.getByPlaceholder('可选，记录修正依据').fill('演示修正');
  await p.getByText('确认并保存', { exact: true }).click();
  await expect(p.locator('.result .plate-number')).toHaveText('沪A·12345');
  await p.reload();
  await expect(p.locator('.result .plate-number')).toHaveText('沪A·12345');
  const csv = await save(p, 'CSV 表格');
  expect(csv.toString()).toContain('沪A12345');
  expect(csv.toString()).toContain('沪AF71017');
  await nav(p, '车牌档案');
  await expect(p.locator('tbody tr')).toHaveCount(2);
  await p.getByPlaceholder('搜索号码、文件或复核备注').fill('演示修正');
  await expect(p.locator('tbody tr')).toHaveCount(1);
  await nav(p, '复核中心');
  await expect(p.getByLabel('当前号码')).toHaveValue('京EA5331');
  await p.getByText('确认并保存', { exact: true }).click();
  await expect(p.getByText('暂无待复核车牌')).toBeVisible();
  await nav(p, '数据统计');
  await expect(p.locator('.kpis strong')).toHaveText(['2', '2', '2', '100.0%']);
  await p.keyboard.press('Control+k');
  await p.getByRole('dialog').locator('input').fill('沪A12345');
  await p.getByRole('dialog').locator('input').press('Enter');
  await expect(p.locator('.result .plate-number')).toHaveText('沪A·12345');
  await nav(p, '任务中心');
  await p.getByLabel('选择本页已结束的任务').check();
  await p.getByText(/删除所选/).click();
  await p.getByRole('button', { name: '移入回收站', exact: true }).click();
  await expect(p.locator('tbody tr')).toHaveCount(0);
});

test('视频轨迹、候选读数、播放、定位与重载', async ({ page: p }) => {
  await go(p);
  await p.getByText('道路行车', { exact: true }).click();
  await expect(p.locator('.file-heading h2')).toHaveText('道路行车.mp4');
  await p.reload();
  await expect(p.locator('.video-moment')).toContainText('帧', { timeout: 90000 });
  await expect(p.locator('.result').first()).toContainText('多帧读数不一致');
  await p.getByTitle('播放', { exact: true }).click();
  await p.waitForFunction(() => document.querySelector('video')!.currentTime > 0);
  await p.locator('.video-moment').first().click();
  await expect.poll(() => p.locator('video').evaluate((v) => v.paused)).toBe(true);
  await p.getByTitle('查看识别详情').first().click();
  await expect(p.locator('.variants button')).toHaveCount(2);
  await expect
    .poll(() =>
      p
        .locator('.variants img')
        .evaluateAll((imgs) => imgs.filter((el) => (el as HTMLImageElement).naturalWidth > 0).length),
    )
    .toBe(2);
  await p.keyboard.press('Escape');
  const video = await save(p, '遮挡视频');
  expect(video.subarray(4, 8).toString()).toBe('ftyp');
});

test('模拟采集、快照、切页自动关闭摄像头', async ({ page: p }) => {
  await go(p);
  await nav(p, '实时相机');
  await p.getByText('开启相机', { exact: true }).click();
  await expect(p.locator('.live-label')).toContainText('ms');
  await p.getByText('保存快照', { exact: true }).click();
  await expect(p.locator('.snapshots img')).toBeVisible();
  const track = await p
    .locator('video')
    .evaluateHandle((v) => (v.srcObject as MediaStream).getVideoTracks()[0]);
  await nav(p, '任务中心');
  await expect.poll(() => track.evaluate((t) => t.readyState)).toBe('ended');
  await expect(p.getByText(/相机-.*jpg/)).toBeVisible();
});

test('相机画面经真实模型连续命中后只自动存一次', async ({ page: p }) => {
  await p.addInitScript(() => {
    // Feed the fixture through the browser's real video/canvas/JPEG pipeline.
    Object.defineProperty(navigator.mediaDevices, 'getUserMedia', {
      value: async () => {
        const img = new Image();
        img.src = '/api/examples/avenue';
        await img.decode();
        const canvas = document.createElement('canvas');
        canvas.width = img.width;
        canvas.height = img.height;
        const context = canvas.getContext('2d')!;
        const stream = canvas.captureStream(12);
        const timer = setInterval(() => {
          if (stream.active) context.drawImage(img, 0, 0);
          else clearInterval(timer);
        }, 85);
        return stream;
      },
    });
  });
  await go(p);
  await nav(p, '实时相机');
  await p.getByText('开启相机', { exact: true }).click();
  await expect(p.locator('.results-scroll')).toContainText('沪A·6K219');
  await expect(p.locator('.snapshots')).toHaveCount(0);
  let liveFrames = 0;
  p.on('response', (r) => {
    if (r.url().endsWith('/api/live') && r.ok()) liveFrames++;
  });
  await p.getByLabel('自动保存新号码').check();
  await expect(p.locator('.snapshots img')).toHaveCount(1);
  await expect.poll(() => liveFrames).toBeGreaterThanOrEqual(5);
  await expect(p.locator('.live-label')).toContainText('帧/秒');
  await p.getByText('停止采集', { exact: true }).click();
  await expect(p.locator('.snapshots button')).toHaveCount(1);
  await expect(p.locator('.snapshots button')).toContainText('沪A6K219');
});

test('窄屏导航、主题和设置持久化', async ({ page: p }) => {
  await p.setViewportSize({ width: 390, height: 844 });
  await go(p);
  await p.getByTitle('切换明暗主题').click();
  await p.getByTitle('切换导航').click();
  await p.getByTitle('识别设置').click();
  await p.locator('#sensitivity').press('ArrowRight');
  await expect(p.locator('#sensitivity')).toHaveValue('31');
  await p.getByText('保存设置', { exact: true }).click();
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await p.route('**/api/system', async (route) => {
    await gate;
    await route.continue();
  });
  await p.reload();
  await expect(p.locator('html')).toHaveAttribute('data-theme', 'dark');
  await p.locator('.import').click();
  release();
  await expect(p.locator('.result')).toHaveCount(2);
  await expect(p.locator('#import-confidence')).toHaveValue('31');
  await p.keyboard.press('Escape');
  for (const width of [320, 375, 430, 768, 1024, 1366, 1920]) {
    await p.setViewportSize({ width, height: 830 });
    await expect
      .poll(() => p.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width);
  }
});
test('车辆名单、CSV 预览、关注提醒与复核联动', async ({ page: p }) => {
  await go(p);
  await p.getByTitle('加入车辆名单').first().click();
  await expect(p.getByLabel('车牌号码')).toHaveValue('沪A6K219');
  await p.getByLabel('车辆分组').selectOption('关注');
  await p.getByPlaceholder('选填，例如 临时来访').fill('入口复查');
  await p.getByText('保存登记', { exact: true }).click();
  await expect(p.locator('.match-info')).toContainText('关注');
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p).toHaveURL(/desk\/task/);
  await nav(p, '车辆名单');
  await expect(p.locator('.registry tbody tr')).toHaveCount(1);
  await p.getByText('导入名单', { exact: true }).click();
  await p.locator('input[type=file]').setInputFiles({
    name: '车辆名单.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(
      '车牌号,分组,备注,有效期\r\n沪A6K219,常驻,跳过,\r\n沪AD58271,访客,兼职,2020-01-02',
    ),
  });
  await expect(p.locator('.roster-preview > div')).toHaveCount(2);
  await expect(p.locator('.roster-preview')).toContainText('跳过');
  await p.getByText('确认导入 1 条', { exact: true }).click();
  await expect(p.locator('.registry tbody tr')).toHaveCount(2);
  await expect(p.locator('tbody')).toContainText('已过期');
  await nav(p, '通行记录');
  await expect(p.locator('tbody')).toContainText('已过期');
  await p.getByRole('button', { name: '关注提醒' }).click();
  await expect(p.locator('tbody tr')).toHaveCount(1);
  await p.getByText('标记已处理').click();
  await expect(p.getByTitle('撤销处理')).toBeVisible();
  await p.reload();
  await p.getByRole('button', { name: '关注提醒' }).click();
  await expect(p.getByTitle('撤销处理')).toBeVisible();
  await p.getByTitle('撤销处理').click();
  await expect(p.getByText('标记已处理')).toBeVisible();
  await p.getByTitle('定位识别画面').click();
  await p.getByText('修正', { exact: true }).first().click();
  await p.getByLabel('复核号码').fill('沪A12345');
  await p.getByText('确认并保存', { exact: true }).click();
  await expect(p.locator('.plate-number').first()).toHaveText('沪A·12345');
  await nav(p, '通行记录');
  await p.getByRole('button', { name: '关注提醒' }).click();
  await expect(p.getByText('暂无匹配的关注车辆')).toBeVisible();
  await nav(p, '车辆名单');
  await p.getByRole('button', { name: '沪A·6K219' }).click();
  await p.getByTitle('移出名单').click();
  await p.getByText('确认移出').click();
  await expect(p.locator('.registry tbody tr')).toHaveCount(1);
});

test('分区增强、进出配对、修改点位与批量下载', async ({ page: p }) => {
  await go(p);
  for (const [side, time] of [
    ['in', '2026-05-15T08:10'],
    ['out', '2026-05-15T09:12:03'],
  ]) {
    await p.getByText('新建识别', { exact: true }).click();
    await p.locator('input[type=file]').setInputFiles('../material/imgs/avenue.png');
    if (side === 'in') await p.getByLabel('小车牌增强').check();
    await p.locator('summary').click();
    await p.getByLabel('点位名称').fill('东区');
    await p.getByLabel('通行方向').selectOption(side);
    await p.getByLabel('拍摄时间', { exact: true }).fill(time);
    const created = p.waitForResponse(
      (r) => r.request().method() === 'POST' && r.url().endsWith('/api/jobs'),
    );
    await p.getByRole('button', { name: /开始识别/ }).click();
    const id = (await (await created).json()).id;
    await expect(p).toHaveURL(new RegExp(id));
    await expect(p.locator('.result')).toHaveCount(2);
    if (side === 'in') {
      const result = JSON.parse((await save(p, 'JSON 详情')).toString());
      expect(result.passes).toEqual(5);
      expect(result.context.station).toBe('东区');
      expect(result.plates[0].window).toHaveLength(4);
    }
  }
  await nav(p, '通行记录');
  await expect(p.locator('tbody tr')).toHaveCount(4);
  await p.getByText('进出配对', { exact: true }).click();
  await expect(p.locator('.stay-table tbody tr')).toHaveCount(2);
  await expect(p.locator('.stay-table tbody tr').first()).toContainText('1 小时 2 分 3 秒');
  const csvDownload = p.waitForEvent('download');
  await p.getByText('导出 CSV').click();
  const report = await readFile(await (await csvDownload).path());
  expect(report.toString()).toContain('3723');
  await p.getByText('通行明细', { exact: true }).click();
  await p.getByTitle('编辑通行信息').first().click();
  await p.getByLabel('点位名称').fill('北区');
  await p.getByText('保存通行信息').click();
  await expect(p.locator('tbody')).toContainText('北区');
  await p.getByText('进出配对', { exact: true }).click();
  await expect(p.locator('.stay-table tbody tr')).toHaveCount(4);
  await expect(p.locator('.stay-table')).toContainText('缺少入口');
  await nav(p, '任务中心');
  await p.getByLabel('选择本页已结束的任务').check();
  await p.getByRole('button', { name: '通行信息', exact: true }).first().click();
  await p.getByLabel('点位名称').fill('西区');
  await p.getByText('保存通行信息').click();
  await expect(p.getByRole('dialog')).not.toBeVisible();
  await p.getByText(/批量导出/).click();
  await p.getByText('生成 ZIP').click();
  const wait = p.waitForEvent('download');
  await p.getByText('下载 ZIP', { exact: true }).click();
  const file = await readFile(await (await wait).path());
  expect(file.subarray(0, 2).toString()).toBe('PK');
  for (const name of [
    'report.html',
    'records.csv',
    'tasks.json',
    'crops/001-scene.jpg',
    'crops/002-1.jpg',
  ])
    expect(file.includes(Buffer.from(name))).toBe(true);
  await expect(p.locator('.bundle-status')).toHaveCount(0);
  await nav(p, '通行记录');
  for (const width of [320, 390, 768, 1440]) {
    await p.setViewportSize({ width, height: 820 });
    await expect
      .poll(() => p.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width);
    await expect
      .poll(() => p.locator('.table-scroll').evaluate((el) => el.scrollWidth - el.clientWidth))
      .toBeLessThanOrEqual(1);
  }
});
test('视频双向过线计数、跳帧与配置保存', async ({ page: p }) => {
  await go(p);
  await p.getByText('道路行车', { exact: true }).click();
  await expect(p.getByTitle('过线计数')).toBeVisible({ timeout: 90000 });
  await p.getByTitle('过线计数').click();
  await expect(p.locator('.cross-stats strong')).toHaveText(['1', '1', '0']);
  await p.locator('.event-list button').first().click();
  const frame = await p.getByLabel('计数视频帧').inputValue();
  expect(Number(frame)).toBeGreaterThan(45);
  await p.getByRole('button', { name: '横线', exact: true }).click();
  await expect(p.locator('.cross-stats strong')).toHaveText(['0', '0', '0']);
  await p.getByRole('button', { name: '竖线', exact: true }).click();
  const bounds = await p.locator('.count-media').boundingBox();
  await p.mouse.click(bounds!.x + bounds!.width * 0.54, bounds!.y + 45);
  await expect(p.locator('#line-pos')).toHaveValue('54');
  await expect(p.locator('.cross-stats strong')).toHaveText(['1', '1', '0']);
  const dl = p.waitForEvent('download');
  await p.getByRole('dialog').getByText('导出 CSV').click();
  const raw = await readFile(await (await dl).path());
  expect(raw.toString()).toContain('向左');
  await p.getByText('保存示例与计数线').click();
  await expect(p.getByRole('dialog')).not.toBeVisible();
  await expect(p).toHaveURL(/desk\/task/);
  await p.reload();
  await p.getByTitle('过线计数').click();
  await expect(p.locator('#line-pos')).toHaveValue('54');
  await expect(p.locator('.cross-stats strong')).toHaveText(['1', '1', '0']);
  await p.setViewportSize({ width: 320, height: 700 });
  const overflow = await p.locator('.count-dialog').evaluate((el) => el.scrollWidth - el.clientWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});

test('阈值漏检后手动框选补录、调整四角、历史与标注 ZIP', async ({ page: p, request }) => {
  const created = await request.post('/api/jobs', {
    headers: { 'X-RoadLens': '1' },
    multipart: {
      threshold: '0.95',
      file: {
        name: '漏检样例.png',
        mimeType: 'image/png',
        buffer: await readFile('../material/imgs/avenue.png'),
      },
    },
  });
  const id = (await created.json()).id;
  await p.goto('/#/desk/task/' + id);
  await p.getByText('手动框选车牌', { exact: true }).click();
  await p.locator('.region-photo img').evaluate((im: HTMLImageElement) => im.decode());
  await expect(p.locator('.region-photo')).toBeVisible();
  const box = (await p.locator('.region-photo').boundingBox())!;
  const pos = (x: number, y: number): [number, number] => [
    box.x + (x * box.width) / 1672,
    box.y + (y * box.height) / 941,
  ];
  await p.mouse.move(...pos(427, 532));
  await p.mouse.down();
  await p.mouse.move(...pos(627, 598), { steps: 12 });
  await p.mouse.up();
  await expect(p.getByLabel('选区确认号码')).toHaveValue('沪A6K219');
  await p.getByText('确认补录', { exact: true }).click();
  await expect(p.locator('.result')).toHaveCount(1);
  await expect(p.locator('.result .conf-row')).toHaveCount(0);
  await p.locator('.area-badge').click();
  await expect(p.locator('.area-detected')).toContainText('沪A·6K219');
  const pin = p.locator('.corner-pin').first();
  await pin.focus();
  await p.keyboard.press('ArrowRight');
  await expect(p.locator('.area-detected')).toBeVisible();
  await p.setViewportSize({ width: 390, height: 820 });
  await expect
    .poll(async () =>
      p.locator('.region-stage').evaluate((el) => {
        const stage = el.getBoundingClientRect();
        return [...el.querySelectorAll('.corner-pin')].every((b) => {
          const r = b.getBoundingClientRect();
          return r.x >= stage.x && r.right <= stage.right && r.y >= stage.y && r.bottom <= stage.bottom;
        });
      }),
    )
    .toBe(true);
  await p.locator('.area-form textarea').fill('复核左边缘');
  await p.getByText('确认调整', { exact: true }).click();
  await expect(p.getByRole('dialog')).toHaveCount(0);
  await p.setViewportSize({ width: 1440, height: 900 });
  await p.getByTitle('查看识别详情').click();
  await expect(p.locator('.region-prior img')).toHaveCount(1);
  await expect(p.locator('.review-log')).toHaveCount(2);
  await p.keyboard.press('Escape');
  const task = await (await request.get('/api/jobs/' + id)).json();
  expect(task.plates[0].score).toBeNull();
  expect(task.plates[0].points[0][0]).toBe(task.regionHistory[0].prior.points[0][0] + 1);
  await nav(p, '任务中心');
  await p.getByText('可导标注', { exact: true }).click();
  await p
    .getByText(/批量导出/)
    .first()
    .click();
  await p.getByText('标注数据集', { exact: false }).first().click();
  await p.getByText('生成 ZIP', { exact: true }).click();
  await expect(p.locator('.bundle-status')).toContainText('训练 1 张');
  const wait = p.waitForEvent('download');
  await p.getByText('下载 ZIP', { exact: true }).click();
  const download = await wait,
    data = await readFile(await download.path());
  expect(data.includes(Buffer.from('annotations.json'))).toBe(true);
  expect(data.includes(Buffer.from('ocr.tsv'))).toBe(true);
  expect(data.includes(Buffer.from('labels/train/scene-0001.txt'))).toBe(true);
  expect(data.includes(Buffer.from('data.yaml'))).toBe(false);
});
test('真实识别结果的精确查车、近似候选、在场去重和历史回看', async ({ page: p, request }) => {
  const headers = { 'X-RoadLens': '1' };
  const until = Date.now();
  const file = {
    name: '出入记录.jpg',
    mimeType: 'image/jpeg',
    buffer: await readFile('../material/imgs/double_yellow.jpg'),
  };
  async function record(minutes: number, direction: string, number: string, station = '南区') {
    const captured = until - minutes * 60000;
    const res = await request.post('/api/jobs', {
      headers,
      multipart: { file, context: JSON.stringify({ station, captured, direction }) },
    });
    const ref = '/api/jobs/' + (await res.json()).id;
    await expect
      .poll(async () => (await (await request.get(ref)).json()).state, { timeout: 60000 })
      .toBe('done');
    const checked = await request.post(ref + '/review', {
      headers,
      data: { changes: [{ idx: 0, version: 0, number, decision: 'confirmed' }] },
    });
    expect(checked.ok()).toBeTruthy();
  }
  await record(250, 'in', '京EA5331');
  await record(200, 'in', '京EA5331');
  await record(55, 'out', '京EA5331');
  await record(50, 'in', '京EA5332', '北区');
  await p.goto('/#/lookup');
  await p.getByLabel('查找车牌').fill('京ＥＡ?331');
  await expect(p.locator('.lookup-event')).toHaveCount(3);
  await p.getByLabel('查找车牌').fill('京EA5331');
  await p.getByLabel('匹配方式').selectOption('near');
  await expect(p.locator('.lookup-numbers button')).toHaveCount(2);
  await expect(p.locator('.lookup-event')).toHaveCount(3);
  await p.locator('.lookup-numbers button').last().click();
  await expect(p.locator('.lookup-event')).toHaveCount(1);
  await expect(p.locator('.history-info')).toContainText('北区');
  const output = p.waitForEvent('download');
  await p.getByTitle('导出同号记录 CSV').click();
  const text = (await readFile(await (await output).path())).toString('utf-8');
  expect(text).toContain('京EA5332');
  expect(text).not.toContain('京EA5331');
  await nav(p, '通行记录');
  await p.getByLabel('在场看板', { exact: true }).click();
  await expect(p.locator('.park-row')).toHaveCount(1);
  await expect(p.locator('.park-id')).toContainText('京E·A5332');
  await p.getByLabel('停留时限（分钟）').fill('30');
  await p.locator('[data-tab=late]').click();
  await expect(p.locator('.park-row')).toHaveCount(1);
  await p.locator('.park-series button').nth(23).click();
  await expect(p.locator('.park-id')).toContainText('京E·A5331');
  await expect(p.locator('.park-flags')).toContainText('连续入口');
  await p.getByText('回到当前', { exact: true }).click();
  await p.getByLabel('看板点位').selectOption('南区');
  await expect(p.locator('.park-row')).toHaveCount(0);
  await p.getByLabel('看板点位').selectOption('北区');
  await p.locator('.park-id').click();
  await expect(p.locator('.lookup-event')).toHaveCount(1);
  await expect(p.getByLabel('匹配方式')).toHaveValue('exact');
});
test('文件夹导入预览、重复文件、按文件分配时间与保留来源', async ({ page: p, request }, testInfo) => {
  const { mkdir, copyFile, writeFile } = await import('node:fs/promises');
  const folder = testInfo.outputPath('入口 素材');
  await mkdir(folder + '/分组', { recursive: true });
  await copyFile('../material/imgs/avenue.png', folder + '/分组/20260518_100000.png');
  await copyFile('../material/imgs/avenue.png', folder + '/分组/20260518_100001.png');
  await copyFile('../material/imgs/moto.png', folder + '/无拍摄时间.png');
  await writeFile(folder + '/排除.txt', '不支持的文件');
  await go(p);
  await p.getByText('新建识别', { exact: true }).click();
  const chooser = p.waitForEvent('filechooser');
  await p.getByText('选择文件夹', { exact: true }).click();
  await (await chooser).setFiles(folder);
  await expect(p.locator('.intake-item')).toHaveCount(3);
  await p.locator('summary').click();
  await p.getByLabel('点位名称').fill('东区');
  await p.getByLabel('通行方向').selectOption('in');
  await p.getByLabel('逐文件读取拍摄时间').check();
  await p.getByText('检查重复', { exact: true }).click();
  await p.getByText('移除 1 份重复', { exact: true }).click();
  await expect(p.locator('.intake-item')).toHaveCount(2);
  await p.getByText(/未指定 · 点击补录/).click();
  await p.locator('.intake-adjust').fill('2026-05-18T13:52:01');
  await p.getByRole('button', { name: /开始识别/ }).click();
  await expect
    .poll(
      async () =>
        (await (await request.get('/api/jobs')).json()).jobs.filter(
          (j: { state: string }) => j.state === 'done',
        ).length,
      { timeout: 60000 },
    )
    .toBe(2);
  const jobs = (await (await request.get('/api/jobs')).json()).jobs;
  const contexts = jobs.map((j: { context: { timeSource: string } }) => j.context);
  expect(contexts.map((c: { timeSource: string }) => c.timeSource).sort()).toEqual([
    'filename',
    'manual',
  ]);
  const times = await p.evaluate(() => [
    new Date(2026, 4, 18, 10, 0, 0).getTime(),
    new Date(2026, 4, 18, 13, 52, 1).getTime(),
  ]);
  expect(contexts.map((c: { captured: number }) => c.captured).sort()).toEqual(times);
  await nav(p, '任务中心');
  await expect(p.locator('.job-table .tag.done')).toHaveCount(2);
  await p.getByLabel('选择本页已结束的任务').check();
  await p.getByRole('button', { name: '通行信息', exact: true }).first().click();
  await p.getByLabel('点位名称').fill('西区');
  await p.getByText('保存通行信息').click();
  await expect(p.getByRole('dialog')).toHaveCount(0);
  const updated = (await (await request.get('/api/jobs')).json()).jobs;
  expect(
    updated.every(
      (j: { context: { station: string; timeSource: string } }) =>
        j.context.station === '西区' && !!j.context.timeSource,
    ),
  ).toBe(true);
});

test('视频逐帧定位、倍速、截帧下载、独立图片与回到原帧', async ({ page: p, request }) => {
  await go(p);
  await p.getByText('道路行车', { exact: true }).click();
  await expect(p.locator('.video-moment')).toBeVisible({ timeout: 90000 });
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const source = p.url().split('/').pop()!;
  await p.getByLabel('播放倍速').selectOption({ label: '0.5×' });
  await expect.poll(() => p.locator('video').evaluate((v) => v.playbackRate)).toBe(0.5);
  await p.getByTitle('下一帧', { exact: true }).click();
  await expect(p.locator('.frame-index')).toHaveText('第 2 帧');
  await p.keyboard.press('Comma');
  await expect(p.locator('.frame-index')).toHaveText('第 1 帧');
  await p.getByText('遮挡', { exact: true }).click();
  await expect(p.locator('.frame-take')).toBeDisabled();
  await p.getByText('标注', { exact: true }).click();
  await p.getByTitle('视频截帧', { exact: true }).click();
  await p.getByLabel('截取帧号').fill('100');
  await expect(p.getByText('另存并识别', { exact: true })).toBeDisabled();
  await p.getByLabel('截取帧号').fill('61');
  await expect(p.locator('.extracted span')).toHaveText('00:02.50');
  const wait = p.waitForEvent('download');
  await p.getByText('下载 JPG', { exact: true }).click();
  const raw = await readFile(await (await wait).path());
  expect([...raw.subarray(0, 2)]).toEqual([255, 216]);
  await p.getByLabel('小车牌增强').check();
  await p.getByText('另存并识别', { exact: true }).click();
  await expect(p.locator('.file-heading h2')).toContainText('-61.jpg');
  await expect(p.locator('.result .plate-number').first()).toHaveText('粤A·37SX1', { timeout: 60000 });
  const copy = p.url().split('/').pop()!;
  expect(copy).not.toEqual(source);
  const snap = await (await request.get('/api/jobs/' + copy)).json();
  expect(snap.frameSource).toMatchObject({ job: source, frame: 60, at: 2.5 });
  expect(snap.enhanced).toBeTruthy();
  await p.getByTitle('返回来源视频').click();
  await expect(p.locator('.frame-index')).toHaveText('第 61 帧');
  await p.setViewportSize({ width: 360, height: 760 });
  await expect(p.locator('.frame-take')).toBeInViewport();
  await p.setViewportSize({ width: 1440, height: 900 });
  await nav(p, '通行记录');
  await expect(p.locator('.pass-summary')).toContainText('1 条记录');
  const del = await request.post('/api/delete', {
    headers: { 'X-RoadLens': '1' },
    data: { ids: [source] },
  });
  expect(del.ok()).toBeTruthy();
  expect((await (await request.get('/api/jobs/' + copy + '/source')).body()).equals(raw)).toBeTruthy();
  await p.goto('/#/desk/task/' + copy);
  await expect(p.getByTitle('返回来源视频')).toBeDisabled();
  await expect(p.getByTitle('框选识别')).toBeEnabled();
});

test('任务中心等待可选任务，部分勾选反映真实状态', async ({ page: p, request }) => {
  const headers = { 'X-RoadLens': '1' };
  for (const name of ['one.jpg', 'two.jpg']) {
    const file = {
      name,
      mimeType: 'image/jpeg',
      buffer: await readFile('../material/imgs/double_yellow.jpg'),
    };
    const response = await request.post('/api/jobs', { headers, multipart: { file } });
    expect(response.status()).toBe(202);
  }
  await expect
    .poll(
      async () => {
        const { jobs } = await (await request.get('/api/jobs')).json();
        return jobs.filter((t: { state: string }) => t.state === 'done').length;
      },
      { timeout: 60000 },
    )
    .toBe(2);
  // Reproduce a browser with an in-flight stale catalog response even on a fast GPU.
  await p.route('**/api/jobs', async (route) => {
    const response = await route.fetch();
    const json = await response.json();
    for (const task of json.jobs) task.state = 'running';
    await route.fulfill({ response, json });
  });
  await p.goto('/#/queue');
  const all = p.getByLabel('选择本页已结束的任务');
  await expect(all).toBeDisabled();
  await p.unroute('**/api/jobs');
  await p.reload();
  await expect(all).toBeEnabled();
  await p.getByLabel('选择 one.jpg', { exact: true }).check();
  await expect(all).toHaveJSProperty('indeterminate', true);
  await all.check();
  await expect(p.locator('.job-table tbody input:checked')).toHaveCount(2);
  await all.uncheck();
  await expect(p.locator('.job-table tbody input:checked')).toHaveCount(0);
  await p.keyboard.press('Control+k');
  await p.getByPlaceholder('输入车牌号码、文件名、备注或页面名').fill('京EA*31');
  await p.keyboard.press('Enter');
  await expect(p.locator('.lookup-event')).toHaveCount(2);
});

test('多边形区域、轨迹热力、片段定位、CSV、重新加载与并发保存', async ({ page: p, request }) => {
  await go(p);
  await p.getByText('道路行车', { exact: true }).click();
  await p.getByTitle('区域分析').click({ timeout: 90000 });
  await expect(p.locator('.zone-at').first()).toBeVisible();
  await p.getByRole('button', { name: '热力' }).click();
  await expect(p.locator('.zone-media canvas')).toBeVisible();
  await expect
    .poll(() =>
      p.locator('.zone-media canvas').evaluate((node: HTMLCanvasElement) => {
        const pixels = node.getContext('2d')!.getImageData(0, 0, node.width, node.height).data;
        return pixels.some((v, i) => i % 4 === 3 && v > 128);
      }),
    )
    .toBe(true);
  await p.getByLabel('区域名称').fill('主车道');
  await p.locator('.zone-vertex').first().press('ArrowRight');
  await p.getByRole('button', { name: '添加区域' }).click();
  await p.getByRole('button', { name: '重新绘制' }).click();
  const rect = (await p.locator('.zone-media').boundingBox())!;
  for (const [x, y] of [
    [0.1, 0.2],
    [0.83, 0.2],
    [0.89, 0.93],
    [0.12, 0.93],
  ])
    await p.mouse.click(rect.x + rect.width * x, rect.y + rect.height * y);
  await p.getByRole('button', { name: '完成绘制' }).click();
  await expect(p.locator('.zone-vertex')).toHaveCount(4);
  await p.getByLabel('区域名称').fill('出口');
  await p.getByLabel('区域停留时限').fill('12.1');
  await p.getByLabel('区域停留时限').press('Tab');
  await p.getByLabel('仅达时限').check();
  await expect(p.locator('.zone-at')).toHaveCount(0);
  await p.getByLabel('仅达时限').uncheck();
  await p.getByTitle('回放停留片段').first().click();
  await expect
    .poll(async () => Number(await p.getByLabel('区域视频帧').inputValue()))
    .toBeGreaterThan(5);
  await p.getByTitle('定位片段首帧').first().click();
  await expect(p.getByLabel('区域视频帧')).toHaveValue('0');
  const download = p.waitForEvent('download');
  await p.getByRole('button', { name: '全部区域 CSV' }).click();
  const csv = (await readFile(await (await download).path())).toString();
  for (const s of ['主车道', '出口', '粤A37SX1', '时限内', '已达时限']) expect(csv).toContain(s);
  await p.getByRole('button', { name: '保存区域' }).click();
  await expect(p).toHaveURL(/desk\/task\//);
  const id = p.url().split('/').at(-1);
  const path = '/api/jobs/' + id;
  const saved = (await (await request.get(path)).json()).zones;
  expect(saved.items[0].points[0][0]).toBe(3410);
  expect(saved.items[1].limit).toBe(121);
  const stale = await request.patch(path, {
    headers: { 'X-RoadLens': '1' },
    data: { zones: { version: 0, items: [] } },
  });
  expect(stale.status()).toBe(409);
  await p.reload();
  await p.getByTitle('区域分析').click();
  await expect(p.locator('.zone-pill')).toHaveCount(2);
  await p.setViewportSize({ width: 390, height: 844 });
  await expect(p.locator('.zone-media')).toBeVisible();
  expect(await p.locator('.zone-dialog').evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(
    true,
  );
});

test('连续复核队列的改号、退回、跳过重看与保留复核历史', async ({ page: p, request }) => {
  await go(p);
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const path = '/api/jobs/' + p.url().split('/').at(-1);
  await nav(p, '复核中心');
  await p.getByTitle('开始连续复核').click();
  const edit = p.getByLabel('连续复核号码');
  await expect(edit).toHaveValue('沪A6K219');
  await edit.press('Alt+ArrowRight');
  await expect(edit).toHaveValue('沪AD58271');
  await edit.press('Alt+i');
  await expect(p.locator('.run-progress')).toContainText('已处理 1 / 2');
  await p.keyboard.press('Alt+Backspace');
  await expect(edit).toHaveValue('沪AD58271');
  await p.getByLabel('连续复核备注').fill('核对原始裁图');
  await edit.fill('沪AD58273');
  await edit.press('Enter');
  await p.getByRole('button', { name: /重看跳过项/ }).click();
  await expect(edit).toHaveValue('沪A6K219');
  await edit.press('Enter');
  await expect(p.locator('.run-over')).toContainText('确认 1 项 · 修正 1 项');
  await p.getByRole('button', { name: '完成复核' }).click();
  const job = await (await request.get(path)).json();
  expect(job.plates[1].decision).toBe('corrected');
  expect(job.plates[1].note).toBe('核对原始裁图');
  expect(job.plates[1].number).toBe('沪AD58273');
  expect(job.reviews).toHaveLength(4);
  await expect(p.getByText('暂无待复核车牌')).toBeVisible();
});

test('连续复核不覆盖另一个窗口的新号码', async ({ page: p, request }) => {
  await go(p);
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const path = '/api/jobs/' + p.url().split('/').at(-1);
  await nav(p, '复核中心');
  await p.getByTitle('开始连续复核').click();
  const edit = p.getByLabel('连续复核号码');
  await expect(edit).toHaveValue('沪A6K219');
  const update = await request.post(path + '/review', {
    headers: { 'X-RoadLens': '1' },
    data: { changes: [{ idx: 0, version: 0, decision: 'confirmed', number: '沪A65555' }] },
  });
  expect(update.ok()).toBeTruthy();
  await edit.press('Enter');
  await expect(p.locator('.run-over')).toContainText('没有覆盖已有记录');
  expect((await (await request.get(path)).json()).plates[0].number).toBe('沪A65555');
  await p.getByRole('button', { name: '跳过此项' }).click();
  await expect(edit).toHaveValue('沪AD58271');
});

test('回收站隐藏与恢复任务、下载工作区 ZIP、拒绝误清空', async ({ page: p, request }) => {
  await go(p);
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const path = '/api/jobs/' + p.url().split('/').at(-1);
  const trash = async () => {
    await nav(p, '任务中心');
    await p.getByTitle('更多操作').first().click();
    await p.getByRole('menuitem', { name: '移入回收站' }).click();
    await p.getByRole('button', { name: '移入回收站', exact: true }).click();
    await expect(p.locator('tbody tr')).toHaveCount(0);
    await p.getByTitle('回收站').click();
    await expect(p.locator('.storage-item')).toHaveCount(1);
  };
  await trash();
  expect((await request.get(path)).status()).toBe(404);
  await p.getByLabel('选择本页回收站任务').check();
  await p.getByRole('button', { name: '恢复所选' }).click();
  await expect(p.locator('.storage-item')).toHaveCount(0);
  expect((await request.get(path)).ok()).toBeTruthy();
  await p.getByRole('button', { name: '创建备份 ZIP' }).click();
  await decide(p, '创建备份');
  await expect(p.locator('.bundle-status')).toContainText('导出完成');
  const download = p.waitForEvent('download');
  await p.getByText('下载 ZIP', { exact: true }).click();
  const data = await readFile(await (await download).path());
  for (const name of ['manifest.json', 'catalog.json', 'results/view.jpg'])
    expect(data.includes(Buffer.from(name))).toBeTruthy();
  await trash();
  await p.getByTitle('永久删除', { exact: true }).click();
  await decide(p, '取消');
  await expect(p.locator('.storage-item')).toHaveCount(1);
  await p.getByTitle('永久删除', { exact: true }).click();
  await decide(p, '永久删除');
  await expect(p.locator('.storage-item')).toHaveCount(0);
  expect((await (await request.get('/api/storage')).json()).totals.trash).toBe(0);
});

test('自动收件从专用临时目录读取，多点位去重，原文件保留，暂停后停止收取', async ({
  page: p,
  request,
}) => {
  await go(p);
  await nav(p, '自动收件');
  await p.getByLabel('子目录 1').fill('A_in');
  await p.getByLabel('收件点位 1').fill('园区');
  await p.getByLabel('收件方向 1').selectOption('in');
  await p.getByText('添加收件目录', { exact: true }).click();
  await p.getByLabel('子目录 2').fill('A_out');
  await p.getByLabel('收件点位 2').fill('园区');
  await p.getByLabel('收件方向 2').selectOption('out');
  await p.getByText('保存并启用', { exact: true }).click();
  await decide(p, '启用收件');
  await expect(p.getByText('暂停收件', { exact: true })).toBeVisible();
  const response = await request.get('/api/inbox');
  expect(response.headers()['x-roadlens-temporary-fixture']).toBe('1');
  const root = await realpath((await response.json()).root);
  expect(basename(root)).toBe('inbox');
  expect(basename(dirname(root))).toMatch(/^roadlens-/);
  expect(dirname(dirname(root))).toBe(await realpath(tmpdir()));
  const source = await readFile('../material/imgs/double_yellow.jpg');
  for (const name of [
    'A_in/东门_20261226_130000.jpg',
    'A_out/东门_20261226_144500.jpg',
    'A_in/重复_20261226_130000.jpg',
  ]) {
    await writeFile(join(root, name), source, { flag: 'wx' });
  }
  await writeFile(join(root, 'A_in/空.jpg'), Buffer.alloc(0), { flag: 'wx' });
  await p.getByText('立即检查', { exact: true }).click();
  await expect(p.locator('.inbox-entry .tag.done')).toHaveCount(2, { timeout: 60000 });
  await expect(p.locator('.inbox-entry .tag.failed')).toHaveCount(1);
  await expect(p.locator('.inbox-entry .tag.pending')).toHaveCount(1);
  expect((await readFile(join(root, 'A_out/东门_20261226_144500.jpg'))).equals(source)).toBe(true);
  await p.getByText('暂停收件', { exact: true }).click();
  await expect(p.getByText('启用收件', { exact: true })).toBeVisible();
  expect((await (await request.get('/api/inbox')).json()).config.enabled).toBeFalsy();
  await nav(p, '任务中心');
  await p.getByLabel('按来源筛选').selectOption('inbox');
  await expect(p.locator('tbody tr')).toHaveCount(2);
  await nav(p, '通行记录');
  await p.getByText('进出配对', { exact: true }).click();
  await expect(p.locator('tbody')).toContainText('1 小时 45 分 0 秒');
});

test('上一项在其他窗口更新后退回不影响当前编辑', async ({ page: p, request }) => {
  await go(p);
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const path = '/api/jobs/' + p.url().split('/').at(-1);
  await nav(p, '复核中心');
  await p.getByTitle('开始连续复核').click();
  const edit = p.getByLabel('连续复核号码');
  await expect(edit).toHaveValue('沪A6K219');
  await edit.press('Enter');
  await expect(edit).toHaveValue('沪AD58271');
  await edit.fill('沪AD58273');
  const update = await request.post(path + '/review', {
    headers: { 'X-RoadLens': '1' },
    data: { changes: [{ idx: 0, version: 1, decision: 'confirmed', number: '沪A65555' }] },
  });
  expect(update.ok()).toBeTruthy();
  await edit.press('Alt+Backspace');
  await decide(p, '放弃并退回');
  await expect(p.locator('.run-message')).toContainText('当前输入已保留');
  await expect(edit).toHaveValue('沪AD58273');
  await edit.press('Enter');
  await expect(p.locator('.run-over')).toContainText('修正 1 项');
  const job = await (await request.get(path)).json();
  expect(job.plates.map((v: { number: string }) => v.number)).toEqual(['沪A65555', '沪AD58273']);
});

test('跨视频套用区域，预览并撤销，保留原任务和时限', async ({ page: p, request }) => {
  await p.goto('/#/desk/example/clip');
  await p.getByTitle('区域分析').waitFor({ timeout: 90000 });
  await p.keyboard.press('z');
  await p.getByLabel('区域名称').fill('前方车道');
  await p.getByLabel('区域停留时限').fill('2.3');
  await p.getByLabel('区域停留时限').press('Tab');
  await p.getByRole('button', { name: '保存区域' }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const first = '/api/jobs/' + p.url().split('/').at(-1);
  await p.goto('/#/desk/example/clip');
  await p.getByTitle('区域分析').waitFor({ timeout: 90000 });
  await p.keyboard.press('c');
  await expect(p.getByLabel('轨迹与计数线')).toBeVisible();
  await p.keyboard.press('Escape');
  await p.keyboard.press('z');
  await p.getByLabel('区域名称').fill('我的草稿');
  await p.getByTitle('套用其他视频的区域').click();
  await expect(p.getByLabel('选择区域来源视频')).toHaveValue(first.split('/').at(-1)!);
  await expect(p.locator('.zone-ref-regions')).toContainText('前方车道 · 2.3 秒');
  await expect(p.locator('.zone-ref-preview polygon')).toHaveCount(1);
  await p.setViewportSize({ width: 360, height: 750 });
  await expect(p.locator('.zone-dialog')).toBeVisible();
  expect(await p.locator('.zone-dialog').evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(
    true,
  );
  await p.getByRole('button', { name: '套用到本片' }).click();
  await expect(p.getByLabel('区域名称')).toHaveValue('前方车道');
  await expect(p.getByLabel('区域停留时限')).toHaveValue('2.3');
  await p.getByRole('button', { name: '撤销套用' }).click();
  await expect(p.getByLabel('区域名称')).toHaveValue('我的草稿');
  await p.getByTitle('套用其他视频的区域').click();
  await p.getByRole('button', { name: '套用到本片' }).click();
  await p.getByLabel('区域名称').fill('新片车道');
  await p.getByRole('button', { name: '保存区域' }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const second = '/api/jobs/' + p.url().split('/').at(-1);
  const a = await (await request.get(first)).json(),
    b = await (await request.get(second)).json();
  expect(second).not.toBe(first);
  expect(a.zones.items[0].name).toBe('前方车道');
  expect(b.zones.items[0]).toEqual({ ...a.zones.items[0], name: '新片车道' });
});

test('备份媒体检查指出异常文件、下载检查结果并重新检查', async ({ page: p, request }) => {
  await go(p);
  await upload(p, ['../material/imgs/double_yellow.jpg']);
  await expect(p.locator('.result').first()).toBeVisible();
  const id = p.url().split('/').at(-1)!;
  expect(id).toMatch(/^[a-f0-9]{32}$/);
  const status = await request.get('/api/inbox');
  expect(status.headers()['x-roadlens-temporary-fixture']).toBe('1');
  const root = await realpath(dirname((await status.json()).root));
  expect(basename(root)).toMatch(/^roadlens-/);
  expect(dirname(root)).toBe(await realpath(tmpdir()));
  const file = join(root, 'jobs', id, 'results', 'plate-0.jpg');
  expect(await realpath(file)).toBe(file);
  const original = await readFile(file);
  expect(original.readUInt16BE(0)).toBe(0xffd8);
  await nav(p, '存储与备份');
  await p.getByText('检查媒体文件', { exact: true }).click();
  await expect(p.locator('.audit-summary')).toContainText('未发现缺失或大小异常');
  try {
    await p.getByRole('button', { name: '核对文件内容' }).click();
    await expect(p.locator('.audit-digests')).toContainText('0 个无历史摘要');
    const damaged = Buffer.from(original);
    damaged[damaged.length - 3] ^= 1;
    await writeFile(file, damaged);
    await p.getByRole('button', { name: '再次核对内容' }).click();
    await expect(p.locator('.audit-entry')).toContainText('与识别时的内容不一致');
    await writeFile(file, Buffer.alloc(0));
    await p.getByText('重新检查', { exact: true }).click();
    await expect(p.locator('.audit-entry')).toContainText('文件为空');
    await p.getByLabel('仅异常任务').check();
    await p.getByLabel('搜索检查结果').fill('plate-0');
    await expect(p.locator('.audit-entry')).toHaveCount(1);
    const event = p.waitForEvent('download');
    await p.getByRole('button', { name: '导出检查 CSV' }).click();
    const csv = (await readFile(await (await event).path())).toString();
    for (const s of [id, 'results/plate-0.jpg', '文件为空']) expect(csv).toContain(s);
    await p.setViewportSize({ width: 320, height: 680 });
    expect(await p.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
  } finally {
    await writeFile(file, original);
  }
  await p.getByText('重新检查', { exact: true }).click();
  await expect(p.locator('.audit-summary')).toContainText('未发现缺失或大小异常');
  await p.getByLabel('搜索检查结果').fill('');
  await p.locator('.audit-entry').getByText('查看任务').click();
  await expect(p).toHaveURL(new RegExp(id + '$'));
});

async function takeDownload(p: Page, action: () => Promise<void>) {
  const pending = p.waitForEvent('download', { timeout: 60000 });
  await action();
  const d = await pending;
  expect(d.suggestedFilename()).toMatch(/^RoadLens-ALPR-(?!RoadLens-ALPR-)/);
  expect(await d.failure()).toBeNull();
  return readFile(await d.path());
}
test('片段导出按帧定位、键盘入出点、单帧、补画与标注确认', async ({ page: p }) => {
  await p.goto('/#/desk/example/clip');
  await expect(p.locator('.frame-clip')).toBeEnabled({ timeout: 90000 });
  await p.keyboard.press('x');
  const dialog = p.locator('.clip-dialog');
  const download = dialog.getByText('下载片段 MP4');
  await expect(download).toBeEnabled();
  await expect(dialog.locator('.mask .mark')).toHaveCount(1);
  const first = dialog.getByLabel('剪辑起始帧'),
    last = dialog.getByLabel('剪辑结束帧');
  await expect(first).toHaveValue('1');
  await p.keyboard.press('ArrowRight');
  await p.keyboard.press('i');
  await p.keyboard.press('o');
  await expect(first).toHaveValue('2');
  await expect(last).toHaveValue('2');
  await first.fill('3');
  await expect(download).toBeDisabled();
  await first.fill('2');
  await dialog.getByText('标注片段', { exact: true }).click();
  await download.click();
  await expect(p.getByRole('alertdialog')).toContainText('第 2');
  await p.keyboard.press('Escape');
  await expect(p.getByRole('alertdialog')).toHaveCount(0);
  await expect(download).toBeFocused();
  await expect(dialog).toBeVisible();
  await dialog.getByText('遮挡片段', { exact: true }).click();
  const media = await dialog.locator('.clip-media').boundingBox();
  await p.mouse.move(media!.x + 12, media!.y + 15);
  await p.mouse.down();
  await p.mouse.move(media!.x + 97, media!.y + 90);
  await p.mouse.up();
  await expect(dialog.locator('.clip-media>i')).toHaveCount(1);
  await p.setViewportSize({ width: 320, height: 690 });
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy();
  const payload = p.waitForRequest((r) => r.url().endsWith('/render'));
  const mp4 = await takeDownload(p, () => download.click());
  expect(mp4.toString('ascii', 4, 8)).toBe('ftyp');
  const args = (await payload).postDataJSON();
  expect(args).toMatchObject({ mode: 'redacted', clip: { start: 1, end: 2 } });
  expect(args.regions).toHaveLength(1);
  await expect(dialog).toHaveCount(0);
  await p.locator('.frame-clip').click();
  await dialog.getByText('标注片段', { exact: true }).click();
  await first.fill('85');
  await last.fill('89');
  const second = p.waitForRequest((r) => r.url().endsWith('/render'));
  expect(
    (
      await takeDownload(p, async () => {
        await download.click();
        await decide(p, '下载片段');
      })
    ).toString('ascii', 4, 8),
  ).toBe('ftyp');
  expect((await second).postDataJSON()).toMatchObject({
    mode: 'annotated',
    clip: { start: 84, end: 89 },
    regions: [],
  });
});

test('车流分析示例体验、逐帧回看、编号报告、保存及批量遮挡下载', async ({ page: p, request }) => {
  await p.goto('/#/flow');
  await p.getByText('分析示例', { exact: true }).click();
  await expect(p.locator('.flow-item')).toHaveCount(2, { timeout: 90000 });
  expect((await (await request.get('/api/jobs')).json()).jobs).toHaveLength(0);
  await expect(p.locator('.flow-notice')).toContainText('缺少拍摄时间');
  await expect(p.locator('.flow-hours')).toHaveCount(0);
  const report = await takeDownload(p, () => p.getByText('导出报告', { exact: true }).click());
  expect(report.toString()).toContain('P001');
  expect(report.toString()).not.toMatch(/粤A37SX1|道路行车|<script/i);
  await p.getByLabel('报告隐藏号码和文件名').uncheck();
  const plain = await takeDownload(p, () => p.getByText('导出报告', { exact: true }).click());
  expect(plain.toString()).toContain('粤A37SX1');
  await p.getByLabel('全选筛选事件').check();
  await expect(p.getByText('打包片段', { exact: true })).toBeDisabled();
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p.getByText('打包片段', { exact: true })).toBeEnabled();
  await expect(p.locator('.flow-batch strong')).toContainText('2 条 · 1 段');
  await p.getByLabel('合并重叠片段').uncheck();
  await expect(p.locator('.flow-batch strong')).toContainText('2 条 · 2 段');
  await p.getByLabel('合并重叠片段').check();
  const pack = p.waitForRequest((r) => r.url().endsWith('/bundles/clips'));
  await p.getByText('打包片段', { exact: true }).click();
  const packet = (await pack).postDataJSON();
  expect(packet.mode).toBe('redacted');
  expect(packet.clips).toHaveLength(1);
  expect(packet.clips[0].tracks).toEqual([[0, 0]]);
  const index = await takeDownload(p, () =>
    p
      .locator('.bundle-status')
      .getByText(/另存对照 CSV/)
      .click(),
  );
  expect(index.toString().match(/clip-001\.mp4/g)).toHaveLength(2);
  expect(index.toString()).toContain('粤A37SX1');
  const data = await takeDownload(p, () => p.getByText('下载 ZIP', { exact: true }).click());
  expect(data.toString('ascii', 0, 2)).toBe('PK');
  expect(data.includes(Buffer.from('clip-001.mp4'))).toBe(true);
  expect(data.includes(Buffer.from('粤A37SX1'))).toBe(false);
  await p.getByLabel('事件类型', { exact: true }).selectOption('line');
  await expect(p.locator('.flow-item')).toHaveCount(1);
  await expect(p.locator('.flow-batch')).toHaveCount(0);
  await p.getByLabel('片段前后秒数').selectOption('0');
  await p.getByText('剪辑', { exact: true }).click();
  await expect(p.locator('.clip-media line')).toHaveCount(1);
  const at = Number(await p.getByLabel('剪辑起始帧').inputValue());
  expect(at).toBeGreaterThan(45);
  await expect(p.getByLabel('剪辑结束帧')).toHaveValue(String(at));
  await p.keyboard.press('Escape');
  await p.getByText('原帧', { exact: true }).click();
  await expect(p.locator('.frame-index')).toHaveText('第 ' + at + ' 帧');
  await nav(p, '车流分析');
  await expect(p.locator('.flow-item')).toHaveCount(1);
  await expect(p.getByLabel('事件类型', { exact: true })).toHaveValue('line');
  await expect(p.getByLabel('片段前后秒数')).toHaveValue('0');
});
test('车流分析从任务中心多选、跨视频规则、时段过滤、窄屏与并发变化', async ({ page: p, request }) => {
  const headers = { 'X-RoadLens': '1' };
  const jobs: string[] = [];
  for (let i = 0; i < 2; i++) {
    await p.goto('/#/desk/example/clip');
    await p.getByTitle('区域分析').waitFor({ timeout: 90000 });
    if (!i) {
      await p.keyboard.press('z');
      await p.getByLabel('区域名称').fill('检测车道');
      await p.getByRole('button', { name: '保存区域' }).click();
    } else await p.getByText('保存示例', { exact: true }).click();
    await expect(p).toHaveURL(/desk\/task/);
    jobs.push(p.url().split('/').at(-1)!);
  }
  const captured = new Date(2026, 11, 21, 8, 10).getTime();
  const change = await request.post('/api/context', {
    headers,
    data: {
      changes: jobs.map((id, i) => ({
        id,
        version: 0,
        station: '东门',
        direction: 'in',
        captured: captured + i * 1000,
      })),
    },
  });
  expect(change.ok()).toBeTruthy();
  await p.goto('/#/queue');
  await p.getByLabel('选择本页已结束的任务').check();
  await p.getByRole('button', { name: '分析视频 (2)' }).click();
  await expect(p.locator('.flow-choice')).toContainText('已选 2 段');
  await p.getByLabel('拍摄起始日期').fill('2026-12-22');
  await expect(p.locator('.flow-video')).toHaveCount(0);
  await p.getByLabel('拍摄起始日期').fill('2026-12-21');
  await expect(p.locator('.flow-video')).toHaveCount(2);
  await p.getByText('统一计数线', { exact: true }).click();
  await p.getByLabel('统一计数线方向').selectOption('y');
  await expect(p.locator('.flow-preview line')).toHaveAttribute('y1', '5000');
  await p.getByText('套用规则', { exact: true }).click();
  await expect(p.locator('.flow-preview polygon')).toHaveCount(1);
  await p.setViewportSize({ width: 320, height: 720 });
  expect(await p.getByLabel('拍摄起始日期').evaluate((el) => el.clientWidth)).toBeGreaterThanOrEqual(
    110,
  );
  await p.getByText('开始分析', { exact: true }).click();
  await expect(p.locator('.flow-item')).toHaveCount(4);
  await expect(p.locator('.flow-notice')).toContainText('时间重叠');
  await expect(p.locator('.flow-metrics b')).toHaveText(['2', '1', '2', '2']);
  expect(
    await p.locator('.flow-page').evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
  ).toBeTruthy();
  await p.getByRole('button', { name: '分组汇总' }).click();
  await p.getByLabel('汇总时间粒度').selectOption('quarter');
  await expect(p.locator('.flow-group-table tbody tr')).toHaveCount(1);
  await expect(p.locator('.flow-group-table tbody td').nth(5)).toHaveText('2');
  await p.getByRole('button', { name: /区域停留 \(1\)/ }).click();
  await expect(p.locator('.flow-group-table tbody')).toContainText('检测车道');
  const groups = await takeDownload(p, () => p.getByRole('button', { name: '汇总 CSV' }).click());
  expect(groups.toString().split('\r\n')).toHaveLength(3);
  expect(groups.toString()).not.toContain('粤A37SX1');
  await p.locator('.flow-group-table').getByRole('button', { name: '查看' }).click();
  await expect(p.locator('.flow-item')).toHaveCount(2);
  await p.getByText('取消限定', { exact: true }).click();
  await expect(p.locator('.flow-item')).toHaveCount(4);
  const bins = p.locator('.flow-hist button:enabled');
  await expect(bins).toHaveCount(1);
  await bins.first().click();
  await expect(p.getByLabel('事件小时')).not.toHaveValue('-1');
  await p.getByLabel('过线方向和区域').selectOption({ label: '区域 · 检测车道' });
  await expect(p.locator('.flow-item')).toHaveCount(2);
  await p.locator('.flow-source-list button').first().click();
  await expect(p.locator('.flow-item')).toHaveCount(1);
  const csv = await takeDownload(p, () => p.getByText('明细 CSV', { exact: true }).click());
  expect(csv.toString().split('\r\n')).toHaveLength(2);
  expect(csv.toString()).toContain('检测车道');
  const second = await (await request.get('/api/jobs/' + jobs[1])).json();
  expect(second.zones).toBeFalsy();
  const updated = await request.post('/api/jobs/' + jobs[0] + '/review', {
    headers,
    data: { changes: [{ idx: 0, version: 0, decision: 'ignored' }] },
  });
  expect(updated.ok()).toBeTruthy();
  await expect(p.getByText('视频、复核记录或分析设置已更新')).toBeVisible();
  await p.getByText('重新分析', { exact: true }).click();
  await expect(p.locator('.flow-metrics b')).toHaveText(['1', '1', '1', '1']);
  await p.getByText('修改范围', { exact: true }).click();
  await expect(p.getByText('套用规则', { exact: true })).toHaveAttribute('aria-pressed', 'true');
});

test('移入回收站后可在原页撤销，恢复的任务仍保留原始识别结果', async ({ page: p, request }) => {
  await go(p);
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const path = '/api/jobs/' + p.url().split('/').at(-1);
  const saved = await (await request.get(path)).json();
  await nav(p, '任务中心');
  const trigger = p.getByTitle('更多操作').first();
  await trigger.click();
  await p.getByRole('menuitem', { name: '移入回收站' }).click();
  const prompt = p.getByRole('alertdialog');
  const cancel = prompt.getByRole('button', { name: '取消' });
  await expect(cancel).toBeFocused();
  await expect(prompt).toContainText(saved.name);
  await p.keyboard.press('Tab');
  await expect(prompt.getByRole('button', { name: '移入回收站' })).toBeFocused();
  await p.keyboard.press('Tab');
  await expect(cancel).toBeFocused();
  await p.keyboard.press('Escape');
  await expect(prompt).toHaveCount(0);
  await expect(trigger).toBeFocused();
  await expect(p.locator('.job-table tbody tr')).toHaveCount(1);
  await trigger.click();
  await p.getByRole('menuitem', { name: '移入回收站' }).click();
  await decide(p, '移入回收站');
  const undo = p.getByRole('button', { name: '撤销', exact: true });
  await expect(undo).toBeVisible();
  await expect(p.locator('.job-table tbody tr')).toHaveCount(0);
  expect((await request.get(path)).status()).toBe(404);
  await undo.click();
  await expect(undo).toHaveCount(0);
  await expect(p.locator('.job-table tbody tr')).toHaveCount(1);
  expect((await (await request.get(path)).json()).plates).toEqual(saved.plates);
  await p.getByTitle('关闭通知').last().click();
  await expect(p.locator('.notice')).toHaveCount(0);
});

test('首次使用从空页面预览，返回不入库，明确保存后回到原页面', async ({ page: p, request }) => {
  const route = async (name: string) => {
    await p.goto('/#/' + name);
    await expect(p.getByText('打开示例', { exact: true })).toBeVisible();
  };
  await p.setViewportSize({ width: 320, height: 660 });
  for (const page of ['queue', 'visits', 'library', 'stats', 'lookup', 'review']) {
    await route(page);
    await expect
      .poll(() => p.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(320);
    await expect(p.locator('.first-task img')).toBeVisible();
    await expect(p.getByRole('button', { name: '导入文件', exact: true })).toBeVisible();
  }
  await p.getByText('打开示例', { exact: true }).click();
  await expect(p.locator('.transport')).toBeVisible({ timeout: 90000 });
  await expect(p.getByText('保存并返回', { exact: true })).toBeVisible();
  await expect
    .poll(() => p.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(320);
  await p.getByTitle('返回复核中心', { exact: true }).click();
  await expect(p).toHaveURL(/#\/review$/);
  expect((await (await request.get('/api/jobs')).json()).jobs).toHaveLength(0);
  await p.setViewportSize({ width: 1440, height: 900 });
  await route('library');
  await p.getByText('打开示例', { exact: true }).click();
  await expect(p.locator('.result')).toHaveCount(2, { timeout: 90000 });
  await p.keyboard.press(']');
  await expect(p.getByText('保存示例', { exact: true })).toBeVisible({ timeout: 90000 });
  await expect(p.getByTitle('返回车牌档案', { exact: true })).toHaveCount(0);
  await route('stats');
  await p.getByText('打开示例', { exact: true }).click();
  await p.getByText('保存并返回', { exact: true }).click({ timeout: 90000 });
  await expect(p).toHaveURL(/#\/stats$/);
  await expect(p.locator('.stat-cards strong').first()).toHaveText('1');
  await expect(p.locator('.first-task')).toHaveCount(0);
  expect((await (await request.get('/api/jobs')).json()).jobs).toHaveLength(1);
});

test('任务快速预览显示视频真实代表帧，移入回收站后自动退出过期画面', async ({ page: p, request }) => {
  await p.goto('/#/desk/example/clip');
  await expect(p.locator('.video-moment').first()).toBeVisible({ timeout: 90000 });
  await p.getByText('保存示例', { exact: true }).click();
  await expect(p).toHaveURL(/desk\/task/);
  const id = p.url().split('/').at(-1)!;
  const job = await (await request.get('/api/jobs/' + id)).json();
  const best = job.plates[0].frame;
  await nav(p, '任务中心');
  await p.locator('.job-table .peek-button').click();
  const stage = p.locator('.peek-media');
  await expect(stage.locator('img')).toHaveAttribute(
    'src',
    '/api/jobs/' + id + '/frames/' + best + '.jpg',
  );
  await expect
    .poll(() => stage.locator('img').evaluate((el) => (el as HTMLImageElement).naturalWidth))
    .toBe(job.width);
  await expect(p.locator('.peek-time')).toContainText('第 ' + (best + 1) + ' 帧');
  await expect(stage.locator('.mark.chosen')).toBeVisible();
  await expect(p.locator('.peek-results button').first()).toHaveAttribute('aria-pressed', 'true');
  const del = await request.post('/api/delete', { headers: { 'X-RoadLens': '1' }, data: { ids: [id] } });
  expect(del.ok()).toBeTruthy();
  await expect(p.locator('.peek-stage')).toContainText('没有可预览的已完成任务');
  await expect(stage).toHaveCount(0);
  await p.keyboard.press('Escape');
  await expect(p.locator('.job-table')).toHaveCount(0);
  expect((await (await request.get('/api/jobs')).json()).jobs).toHaveLength(0);
});
