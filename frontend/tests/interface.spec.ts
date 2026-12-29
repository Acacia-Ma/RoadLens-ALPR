import { test, expect, type Page, type APIRequestContext } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import type { Member, Task } from '../src/lib/types';

const errors: string[] = [];
const headers = { 'X-RoadLens': '1' };

test.beforeEach(async ({ page, request }) => {
  errors.length = 0;
  const status = await request.get('/api/system');
  expect(status.headers()['x-roadlens-temporary-fixture']).toBe('1');
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('response', (r) => {
    if (r.status() >= 500) errors.push(r.url());
  });
});
test.afterEach(() => expect(errors).toEqual([]));

async function desk(page: Page) {
  await page.goto('/#/desk/example/avenue');
  await expect(page.locator('.result .plate-number')).toHaveCount(2, { timeout: 90000 });
}

async function example(request: APIRequestContext): Promise<Task> {
  const response = await request.post('/api/examples/avenue', { headers, data: {} });
  expect(response.ok()).toBeTruthy();
  const sample: Task = await response.json();
  let job = sample;
  await expect
    .poll(
      async () => {
        job = await (await request.get('/api/jobs/' + sample.id)).json();
        return job.state;
      },
      { timeout: 90000 },
    )
    .toBe('done');
  return { ...job, sample: null };
}

// Only the browser sees this alternative catalog. No timestamp or saved result is rewritten.
async function catalog(page: Page, jobs: Task[], registry: Member[] = []) {
  await page.route('**/api/jobs', async (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    const response = await route.fetch();
    const actual = await response.json();
    await route.fulfill({ response, json: { ...actual, jobs, registry } });
  });
}

test('框与结果联动，拖动及键盘调宽可恢复，素材栏偏好独立保留', async ({ page: p }) => {
  await desk(p);
  const split = p.getByRole('separator', { name: '调整识别结果栏宽度' });
  const width = () => split.evaluate((el) => Number(el.getAttribute('aria-valuenow')));
  const initial = await width();
  await p.locator('.result').last().hover();
  await expect(p.locator('.mark.highlight')).toHaveAccessibleName('沪A·D58271');
  await p.locator('.mark').first().hover();
  await expect(p.locator('.result.highlighted')).toContainText('沪A·6K219');
  await split.press('ArrowLeft');
  await expect.poll(width).toBe(initial + 12);
  await expect(p.locator('.is-selected')).toHaveCount(0);
  const box = (await split.boundingBox())!;
  await p.mouse.move(box.x + box.width / 2, box.y + 24);
  await p.mouse.down();
  await p.mouse.move(box.x + box.width / 2 - 34, box.y + 24, { steps: 5 });
  await p.mouse.up();
  await expect.poll(width).toBe(initial + 46);
  await p.keyboard.press('g');
  await expect(p.locator('#material-strip')).toBeHidden();
  await p.reload();
  await expect(split).toHaveAttribute('aria-valuenow', String(initial + 46));
  await expect(p.locator('.fold-strip')).toHaveAttribute('aria-expanded', 'false');
  await p.setViewportSize({ width: 390, height: 790 });
  await expect(split).toBeHidden();
  await p.setViewportSize({ width: 1440, height: 900 });
  await expect.poll(width).toBe(initial + 46);
  await split.press('Enter');
  await expect.poll(width).toBe(initial);
  await split.press('End');
  await expect.poll(width).toBe(Number(await split.getAttribute('aria-valuemax')));
  await split.dblclick();
  await expect.poll(width).toBe(initial);
  await p.locator('.fold-strip').click();
  await expect(p.locator('.thumbnail')).toHaveCount(7);
});

test('窄屏长文件名、点位和备注不挤掉行尾操作，新能源车牌保持一行', async ({ page: p, request }) => {
  const job = await example(request);
  job.name = '东门匝道_20261226_090918_南区车库_抓拍影像_123456789.jpg';
  const station = '高新区产业园东门地下一层停车场入口二号双向车道测试点位';
  job.context = { station, captured: job.created, direction: 'in' };
  const registry: Member[] = job.plates.map(({ number }) => ({
    number,
    group: '关注',
    version: 1,
    expires: '',
    note: '长备注包含多个汉字和标点，车队临时登记。'.repeat(3),
  }));
  await catalog(p, [job], registry);
  const table = p.locator('main .table-scroll');
  for (const route of ['library', 'visits']) {
    await p.goto('/#/' + route);
    await expect(table.locator('tbody tr')).toHaveCount(2);
    await expect(table.getByTitle(job.name, { exact: true })).toHaveCount(2);
    if (route === 'visits') await expect(table.getByTitle(station, { exact: true })).toHaveCount(2);
    for (const width of [320, 390, 781, 921, 1131, 1281, 1440]) {
      await p.setViewportSize({ width, height: 830 });
      await expect
        .poll(() => table.evaluate((el) => el.scrollWidth - el.clientWidth))
        .toBeLessThanOrEqual(1);
      const number = table.locator('.file-cell strong').filter({ hasText: '沪A·D58271' });
      await expect
        .poll(() =>
          number.evaluate((el) => el.clientHeight / parseFloat(getComputedStyle(el).lineHeight)),
        )
        .toBeLessThan(1.2);
    }
  }
});

test('搜索面板兼容输入法和方向键，能定位具体车牌、直达页面和新建识别', async ({ page: p, request }) => {
  const job = await example(request);
  await catalog(p, [job]);
  await p.goto('/#/queue');
  await expect(p.locator('.job-table tbody tr')).toHaveCount(1);
  const sidebar = p.getByTitle('切换导航');
  await sidebar.click();
  const review = p.locator('.nav-body').getByRole('button', { name: /复核中心.*2 条待复核/ });
  await review.hover();
  const tip = p.locator('.nav-hint');
  await expect(tip).toContainText('复核中心 · 2 条待复核');
  await p.keyboard.press('Escape');
  await expect(tip).toBeHidden();
  await p.mouse.move(780, 20);
  await review.focus();
  await expect(tip).toBeVisible();
  await p.keyboard.press('Tab');
  await expect(tip).toHaveText('车辆名单');
  await p.setViewportSize({ width: 1140, height: 620 });
  await p.locator('.nav-body').getByRole('button', { name: '数据统计' }).focus();
  await p.keyboard.press('Tab');
  await expect(tip).toHaveText('存储与备份');
  await expect(tip).toBeInViewport();
  await p.setViewportSize({ width: 1440, height: 900 });
  await sidebar.click();
  await expect(tip).toBeHidden();
  const input = p.getByRole('combobox', { name: '搜索工作空间' });
  await p.keyboard.press('Control+k');
  await expect(input).toBeFocused();
  await expect(p.locator('.app-main')).toHaveAttribute('inert', '');
  await input.fill('不存在的功能名');
  await expect(p.getByText('找不到匹配项')).toBeVisible();
  await input.press('Enter');
  await expect(input).toBeFocused();
  await input.fill('沪A·D58271');
  await expect(p.getByRole('listbox').getByRole('option', { selected: true })).toContainText(
    '沪AD58271',
  );
  await input.dispatchEvent('keydown', { key: 'Enter', isComposing: true });
  await expect(input).toBeFocused();
  await input.press('Enter');
  await expect(p.locator('.result.is-selected .plate-number')).toHaveText('沪A·D58271');
  await p.getByTitle('全局搜索').click();
  await input.fill('工作空间');
  await input.press('ArrowDown');
  await expect(input).toHaveAttribute('aria-activedescendant', 'choice-page-camera');
  await input.press('ArrowDown');
  await input.press('Enter');
  await expect(p).toHaveURL(/#\/queue$/);
  await p.getByTitle('全局搜索').click();
  await input.fill('新建识别');
  await input.press('Enter');
  await expect(p.getByRole('dialog')).toHaveAccessibleName('新建识别');
  await p.keyboard.press('Escape');
  await expect(p.getByRole('dialog')).toHaveCount(0);
  await expect(p.getByTitle('全局搜索')).toBeFocused();
  await expect(p.locator('.app-main')).not.toHaveAttribute('inert', '');
});

test('主题实时跟随系统，保存紧凑表格，窄屏菜单焦点可返回', async ({ page: p }) => {
  await p.emulateMedia({ colorScheme: 'dark' });
  await desk(p);
  const html = p.locator('html');
  await expect(html).toHaveAttribute('data-theme', 'light');
  await p.getByTitle('识别设置').click();
  await p.getByRole('radio', { name: '跟随系统' }).check();
  await p.getByRole('checkbox', { name: /紧凑表格/ }).check();
  await p.getByText('保存设置', { exact: true }).click();
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await p.reload();
  await expect(html).toHaveClass(/dense-tables/);
  await p.emulateMedia({ colorScheme: 'light' });
  await expect(html).toHaveAttribute('data-theme', 'light');
  await p.emulateMedia({ colorScheme: 'dark' });
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await p.setViewportSize({ width: 375, height: 850 });
  const menu = p.getByTitle('切换导航');
  await menu.click();
  await expect(p.locator('nav [aria-current=page]')).toBeFocused();
  await p.keyboard.press('Escape');
  await expect(menu).toBeFocused();
  await expect(p.locator('#navigation')).toHaveAttribute('inert', '');
  await menu.click();
  await p.setViewportSize({ width: 1370, height: 850 });
  await expect(p.locator('.app-main')).not.toHaveAttribute('inert', '');
  await expect(p.locator('.drawer')).toHaveCount(0);
});

test('网格与列表共享选择，数字文件名排序、跨页跳转和处理队列互不干扰', async ({ page: p, request }) => {
  const job = await example(request);
  const tasks = Array.from({ length: 14 }, (_, i) => ({
    ...job,
    id: 'view-' + i,
    batch: 'batch-' + i,
    created: job.created - i * 1000,
    name: '入口' + (14 - i) + '.jpg',
    plates: i === 8 ? job.plates : job.plates.slice(0, 1),
  }));
  await p.route('**/api/jobs/view-*/assets/thumb.jpg', (r) =>
    r.continue({
      url: r
        .request()
        .url()
        .replace(/view-\d+/, job.id),
    }),
  );
  await catalog(p, tasks);
  await p.goto('/#/queue');
  const rows = p.locator('.job-table tbody tr');
  await expect(rows).toHaveCount(12);
  await p.getByTitle('网格视图').click();
  await p.getByLabel('选择 入口14.jpg', { exact: true }).check();
  await p.getByLabel('任务排序').selectOption('file');
  await expect(rows.first()).toContainText('入口1.jpg');
  await expect(rows.nth(9)).toContainText('入口10.jpg');
  await p.getByLabel('跳转至指定页').selectOption('2');
  await expect(rows).toHaveCount(2);
  await expect(rows.last().getByRole('checkbox')).toBeChecked();
  await p.getByTitle('列表视图').click();
  await expect(p.locator('.job-selection')).toContainText('已选择 1 项');
  await p.getByLabel('任务排序').selectOption('count');
  await expect(rows.first()).toContainText('入口6.jpg');
  await p.getByTitle('网格视图').click();
  await p.getByLabel('任务状态').getByText('处理中', { exact: true }).click();
  await expect(p.locator('.job-sort')).toHaveText('按队列顺序');
  await expect(p.locator('.job-selection')).toHaveCount(0);
  await p.reload();
  await expect(p.getByTitle('网格视图')).toHaveAttribute('aria-pressed', 'true');
  for (const width of [320, 375, 480, 481, 768, 1024, 1366]) {
    await p.setViewportSize({ width, height: 820 });
    await expect(p.locator('.job-tools .tabs button').last()).toBeInViewport();
    await expect
      .poll(() => p.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(width);
  }
});

test('统计可逐日筛选，图表和 CSV 使用同一组有效记录，空日期仍可清除', async ({ page: p, request }) => {
  const job = await example(request);
  const noon = (day: number) => new Date(2026, 2, day, 12).getTime();
  await p.clock.setFixedTime(new Date(noon(16)));
  const catalogJobs: Task[] = [
    { ...job, id: 'today', created: noon(16), name: '今天.png' },
    {
      ...job,
      id: 'yesterday',
      created: noon(15),
      name: '昨天.jpg',
      kind: 'camera',
      plates: [
        { ...job.plates[0], decision: 'confirmed' },
        { ...job.plates[1], decision: 'ignored' },
      ],
    },
    { ...job, id: 'failed', created: noon(15), state: 'failed' },
    { ...job, id: 'older', created: noon(8) },
  ];
  await catalog(p, catalogJobs);
  await p.goto('/#/stats');
  const metrics = p.locator('.kpis strong');
  await expect(metrics).toHaveText(['2', '3', '2', '50.0%']);
  const bars = p.locator('.bin');
  await expect(bars).toHaveCount(7);
  await bars.last().press('ArrowLeft');
  await expect(bars.nth(5)).toBeFocused();
  await p.keyboard.press('Enter');
  await expect(metrics).toHaveText(['1', '1', '1', '100.0%']);
  await expect(p.locator('.source-bar.camera')).toContainText('100.0%');
  await expect(p.locator('.legend-list button')).toHaveCount(1);
  await expect(p.locator('.ranking .rank')).toHaveCount(1);
  const pending = p.waitForEvent('download');
  await p.getByText('导出当天记录', { exact: true }).click();
  const file = await pending;
  const text = await readFile(await file.path(), 'utf-8');
  expect(text.split('\r\n')).toHaveLength(2);
  expect(text).toContain('昨天.jpg');
  expect(text).not.toContain('今天.png');
  expect(text).not.toContain(job.plates[1].number);
  await p.getByTitle('后一天').click();
  await expect(metrics).toHaveText(['1', '2', '2', '0.0%']);
  await p.getByTitle('前一天').click();
  await p.locator('.ranking .rank').first().click();
  await expect(p.locator('.stat-scope')).toContainText('3 月 15 日');
  await expect(p.locator('.plate-table tbody tr')).toHaveCount(1);
  await expect(p.locator('.plate-table tbody tr')).toContainText('昨天.jpg');
  await p.getByText('返回统计', { exact: true }).click();
  await expect(metrics).toHaveText(['1', '1', '1', '100.0%']);
  await p.locator('.legend-list button').first().click();
  await expect(p.locator('.stat-scope')).toContainText('蓝色');
  await expect(p.locator('.plate-table tbody tr')).toHaveCount(1);
  await p.getByText('返回统计', { exact: true }).click();
  await bars.first().click();
  await expect(metrics).toHaveText(['0', '0', '0', '—']);
  await expect(p.getByText('导出当天记录', { exact: true })).toBeDisabled();
  await p.keyboard.press('Escape');
  await expect(metrics).toHaveText(['2', '3', '2', '50.0%']);
  await p.getByText('近 14 天', { exact: true }).click();
  await expect(metrics).toHaveText(['3', '5', '2', '33.3%']);
  await expect(bars).toHaveCount(14);
  await p.getByText('近 30 天', { exact: true }).click();
  await expect(bars).toHaveCount(30);
  await bars.last().press('Home');
  await expect(bars.first()).toBeFocused();
  await bars.first().press('End');
  await expect(bars.last()).toBeFocused();
});

test('导入前仅在浏览器生成可见图片预览，视频保留图标，取消后回收临时地址', async ({ page: p }) => {
  await desk(p);
  let posts = 0;
  p.on('request', (r) => {
    if (r.method() === 'POST' && r.url().endsWith('/api/jobs')) posts++;
  });
  await p.evaluate(() => {
    const original = URL.revokeObjectURL;
    const released: string[] = [];
    Object.assign(window, { released });
    URL.revokeObjectURL = (url) => {
      released.push(url);
      original.call(URL, url);
    };
  });
  await p.keyboard.press('n');
  await p
    .locator('.intake-dialog input[type=file]')
    .setInputFiles([
      '../material/imgs/avenue.png',
      '../material/test.mp4',
      '../material/imgs/double_yellow.jpg',
    ]);
  await expect(p.locator('.intake-summary')).toContainText('3 份素材');
  const images = p.locator('.intake-preview img');
  await expect(images).toHaveCount(2);
  await expect
    .poll(() =>
      images.evaluateAll((imgs) => imgs.every((el) => (el as HTMLImageElement).naturalWidth > 0)),
    )
    .toBeTruthy();
  const urls = await images.evaluateAll((imgs) => imgs.map((el) => (el as HTMLImageElement).src));
  expect(urls.every((url) => url.startsWith('blob:'))).toBeTruthy();
  await p.keyboard.press('Escape');
  await expect(p.getByRole('dialog')).toHaveCount(0);
  const released = await p.evaluate(() => (window as unknown as { released: string[] }).released);
  expect(released).toEqual(expect.arrayContaining(urls));
  expect(posts).toBe(0);
});

test('相机定格锁住已分析帧并忽略迟到结果，快照沿用旧阈值，恢复后采用新参数', async ({ page: p }) => {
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

  let count = 0,
    requests = 0;
  p.on('request', (request) => {
    if (request.url().endsWith('/api/live')) requests++;
  });
  let respond!: () => void;
  const blocked = new Promise<void>((done) => {
    respond = done;
  });
  await p.route('**/api/live', async (route) => {
    // Keep request bodies observable, but let the browser own every subsequent transfer.
    if (count >= 2) return route.continue();
    const response = await route.fetch();
    count++;
    if (count === 2) {
      const job = await response.json();
      await blocked;
      await route.fulfill({ response, json: { ...job, elapsed: 999999, plates: [] } });
    } else await route.fulfill({ response });
  });
  await p.goto('/#/camera');
  await expect(p.locator('.camera-welcome')).toBeVisible();
  await p.getByText('开启相机', { exact: true }).click();
  try {
    await expect.poll(() => count, { timeout: 90000 }).toBe(2);
    await p.locator('.camera-view .mark').first().click();
    const frozen = p.getByAltText('已定格的识别画面');
    await expect(frozen).toBeVisible();
    await expect(p.locator('.live .result.is-selected')).toContainText('沪A·6K219');
    const frame = await frozen.getAttribute('src');
    expect(frame).toMatch(/^blob:/);
    const late = p.waitForResponse((r) => r.url().endsWith('/api/live'));
    respond();
    await late;
    await p.locator('#liveThreshold').fill('48');
    await expect(p.locator('.live .result')).toHaveCount(2);
    await expect(p.locator('.live-label')).not.toContainText('999999');
    const posted = p.waitForRequest((r) => r.url().endsWith('/api/jobs') && r.method() === 'POST');
    await p.getByText('保存快照', { exact: true }).click();
    expect((await posted).postDataBuffer()?.toString('latin1')).toContain(
      'name="threshold"\r\n\r\n0.3\r\n',
    );
    await expect(p.locator('.snapshots img').first()).toBeVisible({ timeout: 90000 });
    expect(requests).toBe(2);
    const next = p.waitForRequest((r) => r.url().endsWith('/api/live'));
    await p.getByText('继续分析', { exact: true }).click();
    expect((await next).postDataBuffer()?.toString('latin1')).toContain(
      'name="threshold"\r\n\r\n0.48\r\n',
    );
    await expect(frozen).toHaveCount(0);
    await expect(p.locator('.live-label')).toContainText('ms');
    await p.getByText('定格画面', { exact: true }).click();
    await expect(frozen).toBeVisible();
    const track = await p
      .locator('.camera-canvas video')
      .evaluateHandle((v) => (v as HTMLVideoElement).srcObject as MediaStream);
    await p.getByText('停止采集', { exact: true }).click();
    const atStop = requests;
    await expect(frozen).toHaveCount(0);
    expect(
      await track.evaluate((stream) => stream.getTracks().every((t) => t.readyState === 'ended')),
    ).toBe(true);
    await expect(p.locator('.camera-welcome')).toBeVisible();
    expect(
      await p.locator('.camera-canvas video').evaluate((v) => (v as HTMLVideoElement).srcObject),
    ).toBeNull();
    // Observe several capture intervals after stopping, including a potential late response.
    await p.waitForTimeout(550);
    expect(requests).toBe(atStop);
    await expect(p.locator('.live .result')).toHaveCount(0);
  } finally {
    respond();
    await p.unrouteAll({ behavior: 'wait' });
  }
});

test('从全屏画面调用快捷搜索后，输入框可用且关闭时恢复焦点', async ({ page: p }) => {
  await desk(p);
  const full = p.getByTitle('全屏 (F)');
  await full.click();
  await expect(p.locator('.viewer.fullscreen')).toBeVisible();
  await expect(p.getByTitle('退出全屏 (F)')).toHaveAttribute('aria-pressed', 'true');
  await p.keyboard.press('Control+k');
  await expect(p.getByRole('combobox', { name: '搜索工作空间' })).toBeFocused();
  await expect(p.locator('.viewer.fullscreen')).toHaveCount(0);
  expect(await p.evaluate(() => !!document.fullscreenElement)).toBeFalsy();
  await p.keyboard.press('Escape');
  await expect(full).toBeFocused();
  await expect(p.locator('.app-main')).not.toHaveAttribute('inert', '');
});

test('专注视图和文件快捷键不覆盖导航、素材栏或弹窗状态', async ({ page: p }) => {
  await desk(p);
  await p.getByTitle('切换导航').click();
  await p.keyboard.press('g');
  await expect(p.getByRole('button', { name: '上一个文件' })).toBeDisabled();
  await p.keyboard.press('w');
  await expect(p.locator('.sidebar')).toBeHidden();
  await expect(p.locator('.strip')).toBeHidden();
  await p.keyboard.press(']');
  await expect(p.locator('.transport')).toBeVisible({ timeout: 90000 });
  await expect(p.locator('.focus-toggle')).toHaveAttribute('aria-pressed', 'true');
  await p.locator('.confirm-many').click();
  const dialog = p.getByRole('alertdialog');
  await expect(dialog).toContainText('存疑');
  const cancel = dialog.getByRole('button', { name: '取消' });
  await expect(cancel).toBeFocused();
  await p.keyboard.press('Shift+Tab');
  await expect(dialog.getByRole('button', { name: /确认 1 项/ })).toBeFocused();
  await p.keyboard.press('Tab');
  await expect(cancel).toBeFocused();
  await p.keyboard.press('[');
  await p.keyboard.press('w');
  await p.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(p.locator('.transport')).toBeVisible();
  await expect(p.locator('.focus-toggle')).toHaveAttribute('aria-pressed', 'true');
  await p.keyboard.press('[');
  await expect(p.locator('.result')).toHaveCount(2);
  await p.keyboard.press('Escape');
  await expect(p.locator('.app.compact')).toBeVisible();
  await expect(p.locator('.strip')).toBeVisible();
  await expect(p.locator('#material-strip')).toBeHidden();
  await p.keyboard.press('g');
  await expect(p.locator('.thumbnail.current')).toHaveText('城市快速路');
  await p.locator('.result').first().getByTitle('在历史记录中查询此车牌').click();
  await expect(p.getByLabel('查找车牌')).toHaveValue('沪A6K219');
  await expect(p.getByLabel('匹配方式')).toHaveValue('exact');
});

test('外观实时预览可取消，搜索有清空按钮并兼容中文输入法', async ({ page: p }) => {
  await desk(p);
  const html = p.locator('html');
  await p.getByTitle('识别设置').click();
  await p.getByRole('radio', { name: '深色' }).check();
  await p.getByRole('checkbox', { name: /紧凑表格/ }).check();
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await expect(html).toHaveClass(/dense-tables/);
  await p.keyboard.press('Escape');
  await expect(html).toHaveAttribute('data-theme', 'light');
  await expect(html).not.toHaveClass(/dense-tables/);
  await p.goto('/#/queue');
  const input = p.getByPlaceholder('搜索文件名或车牌号');
  await expect(input).toBeVisible();
  await p.keyboard.press('/');
  await expect(input).toBeFocused();
  await input.fill('中文');
  await input.dispatchEvent('keydown', { key: 'Escape', isComposing: true, bubbles: true });
  await expect(input).toHaveValue('中文');
  await p.getByTitle('清空搜索').click();
  await expect(input).toBeFocused();
  await expect(input).toHaveValue('');
  await input.fill('A12345');
  await p.keyboard.press('Escape');
  await expect(input).toHaveValue('');
  await expect(p.getByTitle('清空搜索')).toHaveCount(0);
});

test('Shift 连选跳过处理中任务，可跨页全选，更多操作支持键盘和焦点归还', async ({
  page: p,
  request,
}) => {
  const job = await example(request);
  const tasks: Task[] = Array.from({ length: 15 }, (_, i) => ({
    ...job,
    id: 'row-' + i,
    name: '车道_' + i + '.png',
    created: job.created - i * 1000,
    batch: '',
    state: i === 2 ? 'running' : 'done',
  }));
  await p.route('**/api/jobs/row-*/assets/thumb.jpg', (r) =>
    r.continue({
      url: r
        .request()
        .url()
        .replace(/row-\d+/, job.id),
    }),
  );
  await catalog(p, tasks);
  await p.goto('/#/queue');
  const rows = p.locator('.job-table tbody tr');
  await expect(rows).toHaveCount(12);
  await expect(p.locator('.job-notes')).toHaveCount(0);
  const trigger = rows.first().getByTitle('更多操作');
  await trigger.press('ArrowDown');
  await expect(p.getByRole('menuitem', { name: '通行信息' })).toBeFocused();
  await p.keyboard.press('ArrowUp');
  await expect(p.getByRole('menuitem', { name: '移入回收站' })).toBeFocused();
  await p.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
  await expect(p.getByRole('menu')).toHaveCount(0);
  await rows.first().getByRole('checkbox').click();
  await rows
    .nth(4)
    .getByRole('checkbox')
    .click({ modifiers: ['Shift'] });
  await expect(p.locator('.job-selection')).toContainText('已选择 4 项');
  await expect(rows.nth(2).getByRole('checkbox')).toBeDisabled();
  await rows
    .nth(1)
    .getByRole('checkbox')
    .click({ modifiers: ['Shift'] });
  await expect(p.locator('.job-selection')).toContainText('已选择 1 项');
  await p.getByLabel('选择本页已结束的任务').check();
  await p.getByRole('button', { name: '选择全部 14 项' }).click();
  await expect(p.locator('.job-selection')).toContainText('已选择 14 项');
  await p.getByLabel('跳转至指定页').selectOption('2');
  await expect(rows.locator('input:checked')).toHaveCount(3);
  await p.getByPlaceholder('搜索文件名或车牌号').fill('车道_1');
  await expect(p.locator('.job-selection')).toHaveCount(0);
});

test('统计对比随所选日期变化，点击来源定位该时段的车牌档案', async ({ page: p, request }) => {
  const job = await example(request);
  const noon = (day: number) => new Date(2026, 4, day, 12).getTime();
  await p.clock.setFixedTime(new Date(noon(10)));
  const tasks: Task[] = [
    { ...job, id: 'now', kind: 'camera', created: noon(10) },
    { ...job, id: 'yesterday', created: noon(9) },
    { ...job, id: 'older', created: noon(1), plates: [{ ...job.plates[0], decision: 'confirmed' }] },
  ];
  await catalog(p, tasks);
  await p.goto('/#/stats');
  await p.getByRole('checkbox', { name: '对比上期' }).check();
  const comparisons = p.locator('.comparison');
  await expect(comparisons.first()).toContainText('+1 项');
  await expect(comparisons.last()).toContainText('−100.0 个百分点');
  await p.locator('.bin').last().click();
  await expect(comparisons.first()).toContainText('较 5/9');
  await expect(comparisons.first()).toContainText('持平');
  await p.locator('.source-bar.camera').click();
  await expect(p.getByLabel('来源', { exact: true })).toHaveValue('camera');
  await expect(p.locator('.plate-table tbody tr')).toHaveCount(2);
  await p.getByText('返回统计', { exact: true }).click();
  await expect(p.getByRole('checkbox', { name: '对比前一天' })).toBeChecked();
  await expect(p.locator('.bin').last()).toHaveAttribute('aria-pressed', 'true');
});

test('工作台沿用任务筛选和自然排序，跨页返回时还原勾选并定位当前任务', async ({ page: p, request }) => {
  const job = await example(request);
  const tasks: Task[] = Array.from({ length: 16 }, (_, i) => ({
    ...job,
    id: 'trail-' + i,
    kind: i === 1 ? 'camera' : 'image',
    batch: '',
    name: i === 2 ? '南门.png' : '北门' + (16 - i) + '.png',
  }));
  await p.route('**/api/jobs/trail-*', (r) => {
    const t = tasks.find((task) =>
      r
        .request()
        .url()
        .endsWith('/' + task.id),
    );
    return r.fulfill({ json: t });
  });
  await p.route('**/api/jobs/trail-*/assets/*', (r) =>
    r.continue({
      url: r
        .request()
        .url()
        .replace(/trail-\d+/, job.id),
    }),
  );
  await catalog(p, tasks);
  await p.goto('/#/queue');
  await p.getByLabel('任务排序').selectOption('file');
  await p.getByLabel('按来源筛选').selectOption('image');
  await p.getByPlaceholder('搜索文件名或车牌号').fill('北门');
  const rows = p.locator('.job-table tbody tr');
  await expect(rows).toHaveCount(12);
  await rows.first().getByRole('checkbox').check();
  await rows.last().locator('.file-cell').click();
  await expect(p.locator('.file-heading h2')).toHaveText('北门12.png');
  await expect(p.locator('.rail-index')).toHaveText('12 / 14');
  await p.keyboard.press(']');
  await expect(p.locator('.file-heading h2')).toHaveText('北门13.png');
  await p.getByTitle('返回任务列表').click();
  await expect(p.getByPlaceholder('搜索文件名或车牌号')).toHaveValue('北门');
  await expect(p.getByLabel('任务排序')).toHaveValue('file');
  await expect(p.getByLabel('按来源筛选')).toHaveValue('image');
  await expect(p.getByLabel('跳转至指定页')).toHaveValue('2');
  await expect(rows.first().locator('.file-cell')).toBeFocused();
  await expect(p.locator('.job-selection')).toContainText('已选择 1 项');
});

test('裁图放大与指针缩放保留落点，切换结果和文件不解除遮挡', async ({ page: p }) => {
  await desk(p);
  const zoom = p.locator('.zoom');
  await p.locator('.zoom-crop').last().click();
  await expect(zoom).toHaveText('300%');
  await expect(p.locator('.result.is-selected .plate-number')).toHaveText('沪A·D58271');
  await expect(p.locator('.mark.chosen')).toBeInViewport();
  await p.keyboard.press('ArrowLeft');
  await expect(p.locator('.mark.chosen')).toHaveAccessibleName('沪A·6K219');
  await expect(p.locator('.mark.chosen')).toBeInViewport();
  await p.keyboard.press('d');
  await expect(zoom).toHaveText('100%');
  const viewport = p.locator('.viewport');
  await viewport.dblclick({ position: { x: 55, y: 60 } });
  await expect(zoom).toHaveText('250%');
  await viewport.dblclick({ position: { x: 55, y: 60 } });
  await expect(zoom).toHaveText('100%');
  const target = p.locator('.mark').first();
  const center = async () => {
    const box = (await target.boundingBox())!;
    return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  };
  const original = await center();
  await target.dispatchEvent('wheel', {
    ctrlKey: true,
    clientX: original.x,
    clientY: original.y,
    deltaY: -100,
  });
  await expect(zoom).toHaveText('125%');
  const current = await center();
  expect(Math.abs(current.x - original.x)).toBeLessThan(2);
  expect(Math.abs(current.y - original.y)).toBeLessThan(2);
  await p.getByText('遮挡', { exact: true }).click();
  await p.keyboard.press('ArrowRight');
  await expect(p.locator('.mask .mark')).toHaveCount(2);
  await p.keyboard.press(']');
  await expect(p.locator('.transport')).toBeVisible({ timeout: 90000 });
  await p.keyboard.press('d');
  await expect(zoom).toHaveText('300%');
  await expect(p.locator('.mode-switch .active')).toHaveText('遮挡');
  await expect(p.locator('.mask .mark')).toHaveCount(1);
});

test('帮助按场景分组，按键与文字都可搜索，Esc 先清空再关闭', async ({ page: p }) => {
  await desk(p);
  await p.keyboard.press('?');
  const popup = p.getByRole('dialog', { name: '快捷键与帮助' });
  const field = popup.getByPlaceholder('搜索操作或按键');
  await expect(field).toBeFocused();
  await expect(popup.getByRole('link', { name: 'AGPL-3.0' })).toHaveAttribute('href', '/api/license');
  await expect(popup.getByRole('link', { name: '版权与来源' })).toHaveAttribute('href', '/api/notices');
  await expect(popup.getByRole('link', { name: '下载源码' })).toHaveAttribute('href', '/api/source');
  await expect(popup.locator('.product-credit')).toHaveAttribute(
    'href',
    'https://github.com/Acacia-Ma/RoadLens-ALPR',
  );
  await expect(field).toHaveValue('');
  await expect(popup.getByRole('heading', { name: '工作台' })).toBeVisible();
  await expect(popup.locator('.help-list kbd').first()).toHaveCSS('word-spacing', '0px');
  await field.fill('Ctrl+K');
  await expect(popup.locator('.help-list .row')).toHaveCount(1);
  await expect(popup.locator('.help-list .row')).toContainText('搜索车牌');
  await field.fill('放大');
  await expect(popup.getByText('放大选中车牌或还原')).toBeVisible();
  await field.fill('无此操作');
  await expect(popup.getByRole('status')).toContainText('没有匹配');
  await p.keyboard.press('Escape');
  await expect(field).toHaveValue('');
  await p.setViewportSize({ width: 320, height: 660 });
  const credits = popup.locator('.help-source a');
  const rows = await credits.evaluateAll((links) =>
    links.map((link) => Math.round(link.getBoundingClientRect().top)),
  );
  expect(rows[0]).toBe(rows[1]);
  expect(rows[2]).toBe(rows[3]);
  expect(rows[2]).toBeGreaterThan(rows[0]);
  await expect
    .poll(() => popup.evaluate((el) => el.scrollWidth - el.clientWidth))
    .toBeLessThanOrEqual(1);
  await p.keyboard.press('Escape');
  await expect(popup).toHaveCount(0);
});

test('强制配色保留统计信息、媒体标注与实色遮挡，并允许键盘选择日期', async ({ page: p, request }) => {
  await p.emulateMedia({ forcedColors: 'active', reducedMotion: 'reduce' });
  const job = await example(request);
  await catalog(p, [{ ...job, created: Date.now() }]);
  await desk(p);
  await expect(p.locator('.mark .brackets').first()).toBeVisible();
  await p.getByText('遮挡', { exact: true }).click();
  const mask = p.locator('.mask .mark').first();
  await expect(mask).toHaveAccessibleName('已遮挡');
  await expect(mask).toHaveCSS('background-color', 'rgb(20, 24, 36)');
  await expect(mask).toHaveCSS('opacity', '1');
  await p.goto('/#/stats');
  const day = p.locator('.bin').last();
  const bars = day.locator('.column i');
  await expect(bars).toHaveCount(2);
  await expect(bars.first()).toHaveCSS('background-image', /repeating-linear-gradient/);
  await expect(bars.last()).not.toHaveCSS('background-color', 'rgba(0, 0, 0, 0)');
  await expect(p.locator('.ring')).toHaveCSS('background-image', /conic-gradient/);
  await expect(p.locator('.ring strong')).toHaveText('2');
  await day.press('Enter');
  await expect(day).toHaveAttribute('aria-pressed', 'true');
  await expect(day).toHaveCSS('outline-style', /solid|dashed/);
});

test('浅色工作台可预览配色和侧栏，取消不保存，应用与重置可跨刷新', async ({ page: p }) => {
  await desk(p);
  const html = p.locator('html');
  const trigger = p.getByTitle('外观设置');
  const sky = p.getByRole('radio', { name: '湖蓝' });
  const navigation = p.getByRole('checkbox', { name: /深色侧栏/ });
  const primary = () =>
    p.locator('.appbar .import').evaluate((el) => getComputedStyle(el).backgroundColor);
  const rail = () => p.locator('.sidebar').evaluate((el) => getComputedStyle(el).backgroundColor);
  const before = await primary();
  const ink = await rail();
  await expect(html).toHaveAttribute('data-theme', 'light');
  await expect(html).toHaveAttribute('data-accent', 'teal');
  await expect(html).toHaveAttribute('data-navigation', 'ink');
  await trigger.click();
  await sky.check();
  await navigation.uncheck();
  await expect(html).toHaveAttribute('data-accent', 'blue');
  await expect(html).toHaveAttribute('data-navigation', 'paper');
  await expect.poll(primary).not.toBe(before);
  await expect.poll(rail).not.toBe(ink);
  await p.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
  await expect.poll(primary).toBe(before);
  await expect.poll(rail).toBe(ink);
  await trigger.click();
  await sky.check();
  await navigation.uncheck();
  await p.getByText('应用外观', { exact: true }).click();
  await p.reload();
  await expect(html).toHaveAttribute('data-navigation', 'paper');
  await expect(html).toHaveAttribute('data-accent', 'blue');
  await p.getByTitle('切换明暗主题').click();
  await expect(html).toHaveAttribute('data-theme', 'dark');
  await p.getByTitle('切换明暗主题').click();
  await expect(html).toHaveAttribute('data-theme', 'light');
  await expect(html).toHaveAttribute('data-accent', 'blue');
  await p.setViewportSize({ width: 320, height: 640 });
  await trigger.click();
  const popup = p.getByRole('dialog', { name: '外观设置' });
  expect(await popup.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1);
  await p.getByText('恢复默认值', { exact: true }).click();
  await expect(navigation).toBeChecked();
  await expect(p.getByRole('radio', { name: '青绿' })).toBeChecked();
  await p.getByText('应用外观', { exact: true }).click();
  await p.reload();
  await expect(html).toHaveAttribute('data-navigation', 'ink');
  await expect(html).toHaveAttribute('data-accent', 'teal');
});

test('深色在应用脚本执行前生效，损坏的外观偏好可回退', async ({ page: p }) => {
  await p.addInitScript(() => {
    localStorage.setItem('lens.theme', 'dark');
    localStorage.setItem('lens.lightAccent', 'unknown');
  });
  await p.route('**/assets/index-*.js', (r) => r.abort());
  await p.goto('/');
  await expect(p.locator('#app')).toBeEmpty();
  await expect(p.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(p.locator('meta[name="theme-color"]')).toHaveAttribute('content', '#151618');
  await p.unroute('**/assets/index-*.js');
  await p.reload();
  await desk(p);
  await expect(p.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(p.locator('html')).toHaveAttribute('data-accent', 'teal');
});

test('浅色笔记本工作台完整显示结果和素材，窄屏分数条与原始百分比一致', async ({ page: p }) => {
  await desk(p);
  for (const [width, height] of [
    [1366, 768],
    [1280, 720],
    [1536, 730],
    [1440, 900],
    [320, 640],
  ]) {
    await p.setViewportSize({ width, height });
    const strip = p.locator('.strip');
    await expect(strip).toBeVisible();
    await expect
      .poll(() => p.evaluate(() => document.documentElement.scrollWidth - innerWidth))
      .toBeLessThanOrEqual(1);
    if (width > 920) {
      await expect
        .poll(() => strip.evaluate((el) => el.getBoundingClientRect().bottom - innerHeight))
        .toBeLessThanOrEqual(1);
      await expect
        .poll(() => p.locator('.results-scroll').evaluate((el) => el.scrollHeight - el.clientHeight))
        .toBeLessThanOrEqual(1);
    }
    const bars = await p.locator('.workbench .conf-row,.workbench .char-toggle').evaluateAll((els) =>
      els.map((el) => ({
        value: el.querySelector('strong')?.textContent,
        pct: getComputedStyle(el).getPropertyValue('--score').trim(),
        width: el.getBoundingClientRect().width,
        extra: el.scrollWidth - el.clientWidth,
      })),
    );
    expect(bars.length).toBe(4);
    for (const bar of bars) {
      expect(bar.pct).toEqual(bar.value);
      expect(Math.abs(bar.width - bars[0].width)).toBeLessThan(1);
      expect(bar.extra).toBeLessThanOrEqual(1);
    }
  }
});

test('每日明细按最新日期浏览，图表和 CSV 与可复核记录口径一致', async ({ page: p, request }) => {
  const job = await example(request);
  const noon = (day: number) => new Date(2026, 2, day, 12).getTime();
  await p.clock.setFixedTime(new Date(noon(16)));
  await catalog(p, [
    { ...job, id: 'now', created: noon(16) },
    { ...job, id: 'again', created: noon(16), plates: [{ ...job.plates[0], decision: 'confirmed' }] },
    { ...job, id: 'yesterday', created: noon(15), plates: [{ ...job.plates[1], decision: 'ignored' }] },
    { ...job, id: 'fail', created: noon(14), state: 'failed' },
  ]);
  await p.goto('/#/stats');
  await expect(p.locator('.metric-series.records i')).toHaveCount(7);
  const legend = p.locator('.legend-list button').last();
  await legend.hover();
  await expect(p.locator('.ring strong')).toHaveText('1');
  await p.locator('h1').hover();
  await expect(p.locator('.ring strong')).toHaveText('3');
  await p.getByTitle('每日明细').click();
  const rows = p.locator('.daily-table tbody tr');
  await expect(rows).toHaveCount(7);
  await expect(rows.first().locator('th,td')).toHaveText(['3/16', '2', '3', '2', '2', '33.3%']);
  await expect(rows.nth(1).locator('td')).toHaveText(['1', '0', '0', '0', '100.0%']);
  await expect(rows.nth(2).locator('td').last()).toHaveText('—');
  await rows.first().locator('td').last().click();
  await expect(rows.first().locator('button')).toHaveAttribute('aria-pressed', 'true');
  await p.keyboard.press('ArrowDown');
  await expect(rows.nth(1).locator('button')).toBeFocused();
  await p.keyboard.press('Enter');
  await expect(p.locator('.kpis strong')).toHaveText(['1', '0', '0', '100.0%']);
  const download = p.waitForEvent('download');
  await p.getByRole('button', { name: '导出 7 天' }).click();
  const text = await readFile(await (await download).path(), 'utf-8');
  expect(text.split('\r\n')).toHaveLength(8);
  expect(text).toContain('"2026-03-16","2","3","2","2","33.3%"');
  expect(text).toContain('"2026-03-15","1","0","0","0","100.0%"');
  expect(text).toContain('"2026-03-14","0","0","0","0",""');
  expect(text).not.toContain(job.plates[0].number);
  await p.getByTitle('趋势图').click();
  await expect(p.locator('.bin').nth(5)).toHaveAttribute('aria-pressed', 'true');
  await p.getByTitle('每日明细').click();
  await p.setViewportSize({ width: 320, height: 720 });
  await p.getByText('近 30 天', { exact: true }).click();
  await expect(rows).toHaveCount(30);
  await expect(rows.first().locator('button')).toHaveText('3/16');
  await p.emulateMedia({ forcedColors: 'active', reducedMotion: 'reduce' });
  expect(
    await p.locator('.daily-table').evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  await rows.first().locator('button').press('End');
  await expect(rows.last().locator('button')).toBeFocused();
  await expect(rows.last()).toBeInViewport();
  await p.keyboard.press('Home');
  await expect(rows.first().locator('button')).toBeFocused();
});

test('快速预览按筛选顺序跨页，空格取消还原焦点，回车打开后保留勾选', async ({ page: p, request }) => {
  const real = await example(request);
  const jobs: Task[] = Array.from({ length: 16 }, (_, i) => ({
    ...real,
    id: 'peek-' + i,
    kind: i === 7 ? 'camera' : 'image',
    batch: '',
    name: '北门' + (i + 1) + '.png',
    state: i === 5 ? 'failed' : 'done',
  }));
  await p.route('**/api/jobs/peek-*', (r) => {
    const task = jobs.find((item) =>
      r
        .request()
        .url()
        .endsWith('/' + item.id),
    );
    return r.fulfill({ json: task });
  });
  await p.route('**/api/jobs/peek-*/assets/*', (r) =>
    r.continue({
      url: r
        .request()
        .url()
        .replace(/peek-\d+/, real.id),
    }),
  );
  await catalog(p, jobs);
  await p.goto('/#/queue');
  await p.getByLabel('按来源筛选').selectOption('image');
  await p.getByLabel('任务排序').selectOption('file');
  const rows = p.locator('.job-table tbody tr');
  await expect(rows).toHaveCount(12);
  await rows.first().getByRole('checkbox').check();
  const file = rows.last().locator('.file-cell');
  await file.focus();
  await file.press('Space');
  const dialog = p.getByRole('dialog', { name: '快速预览' });
  await expect(dialog.locator('.peek-steps')).toContainText('11 / 14');
  await expect(dialog.locator('.peek-title h2')).toHaveText('北门13.png');
  await expect(dialog.locator('.peek-media .mark')).toHaveCount(2);
  await dialog.getByTitle('隐藏标注').click();
  await expect(dialog.locator('.mark')).toHaveCount(0);
  await dialog.getByTitle('显示标注').click();
  await dialog.locator('.peek-results button').last().click();
  await expect(dialog.locator('.mark.chosen')).toHaveAccessibleName('沪A·D58271');
  await p.keyboard.press('ArrowRight');
  await expect(dialog.locator('.peek-title h2')).toHaveText('北门14.png');
  await p.keyboard.press('Space');
  await expect(dialog).toHaveCount(0);
  await expect(file).toBeFocused();
  await expect(p.getByLabel('跳转至指定页')).toHaveValue('1');
  await rows.last().getByTitle('快速预览', { exact: true }).click();
  await p.keyboard.press('ArrowRight');
  await expect(dialog.locator('.peek-media img')).toBeVisible();
  await p.keyboard.press('Enter');
  await expect(p.locator('.file-heading h2')).toHaveText('北门14.png');
  await p.getByTitle('返回任务列表').click();
  await expect(p.getByLabel('跳转至指定页')).toHaveValue('2');
  await expect(rows.first().locator('.file-cell')).toBeFocused();
  await expect(p.getByLabel('按来源筛选')).toHaveValue('image');
  await expect(p.locator('.job-selection')).toContainText('已选择 1 项');
});

test('快速预览取消过时请求，空结果与出错重试不残留旧图', async ({ page: p, request }) => {
  const job = await example(request);
  const jobs = ['源图', '空结果', '重新加载'].map((name, i) => ({
    ...job,
    name,
    id: 'race-' + i,
    plates: i === 1 ? [] : job.plates,
  }));
  let release!: () => void;
  const hold = new Promise<void>((resolve) => {
    release = resolve;
  });
  let once = true;
  await p.route('**/api/jobs/race-*/assets/*', (r) =>
    r.continue({
      url: r
        .request()
        .url()
        .replace(/race-\d+/, job.id),
    }),
  );
  await p.route('**/api/jobs/race-*', async (r) => {
    const task = jobs.find((item) =>
      r
        .request()
        .url()
        .endsWith('/' + item.id),
    );
    if (task === jobs[0]) await hold;
    if (task === jobs[2] && once) {
      once = false;
      return r.fulfill({ status: 409, json: { error: '当前结果暂不可用' } });
    }
    await r.fulfill({ json: task });
  });
  await catalog(p, jobs);
  await p.goto('/#/queue');
  await p.getByTitle('网格视图').click();
  const started = p.waitForRequest('**/api/jobs/race-0');
  await p.getByTitle('快速预览', { exact: true }).first().click();
  await started;
  await p.keyboard.press('ArrowRight');
  await expect(p.locator('.peek-results')).toContainText('无有效车牌');
  release();
  await expect(p.locator('.peek-media img')).toHaveAttribute('src', /race-1/);
  await p.keyboard.press('ArrowRight');
  await expect(p.locator('.peek-error')).toContainText('当前结果暂不可用');
  await expect(p.locator('.peek-media')).toHaveCount(0);
  await p.locator('.peek-error button').click();
  await expect(p.locator('.peek-media img')).toHaveAttribute('src', /race-2/);
  await expect(p.locator('.peek-results button')).toHaveCount(2);
  await p.setViewportSize({ width: 320, height: 640 });
  const stage = p.locator('.peek-stage');
  const swipe = { pointerId: 5, pointerType: 'touch', isPrimary: true, clientY: 131 };
  await stage.dispatchEvent('pointerdown', { ...swipe, clientX: 50 });
  await stage.dispatchEvent('pointerup', { ...swipe, clientX: 180 });
  await expect(p.locator('.peek-title h2')).toHaveText('空结果');
  await expect(p.locator('.peek-media .mark')).toHaveCount(0);
  expect(
    await p.locator('.peek-dialog').evaluate((el) => el.scrollWidth - el.clientWidth),
  ).toBeLessThanOrEqual(1);
  await p.keyboard.press('Escape');
  await expect(p.getByTitle('快速预览', { exact: true }).first()).toBeFocused();
});

test('宽屏自动展开逐字符分数，收起后缩放窗口保留选择，视频短屏没有遮挡播放栏', async ({ page: p }) => {
  await p.setViewportSize({ width: 2560, height: 1440 });
  await desk(p);
  const controls = p.locator('.char-toggle');
  await expect(p.locator('.result .char-list')).toHaveCount(2);
  await expect(controls.first()).toHaveAttribute('aria-expanded', 'true');
  await controls.first().click();
  await expect(p.locator('.result .char-list')).toHaveCount(1);
  await p.setViewportSize({ width: 1366, height: 768 });
  await expect(p.locator('.result .char-list')).toHaveCount(0);
  await p.setViewportSize({ width: 2560, height: 1440 });
  await expect(p.locator('.result .char-list')).toHaveCount(1);
  await expect(controls.first()).toHaveAttribute('aria-expanded', 'false');
  await p.setViewportSize({ width: 1280, height: 720 });
  await p.goto('/#/desk/example/clip');
  await expect(p.locator('.video-moment').first()).toBeVisible({ timeout: 90000 });
  await expect(p.locator('.transport')).toBeInViewport();
  await expect
    .poll(() => p.locator('.strip').evaluate((el) => el.getBoundingClientRect().bottom - innerHeight))
    .toBeLessThanOrEqual(1);
  const toolbar = (await p.locator('.view-tools').boundingBox())!;
  const player = (await p.locator('.transport').boundingBox())!;
  expect(player.y + player.height - toolbar.y).toBeLessThanOrEqual(1);
});
