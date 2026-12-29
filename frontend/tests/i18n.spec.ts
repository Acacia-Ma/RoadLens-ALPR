import { test, expect, type Page } from '@playwright/test';
import { readFile } from 'node:fs/promises';
import type { Task } from '../src/lib/types';
import { actionNames, pageNames } from '../src/lib/commandNames';

const switchLocale = async (p: Page) => {
  const before = await p.locator('html').getAttribute('lang');
  await p.locator('.language-switch').click();
  await expect(p.locator('html')).toHaveAttribute('lang', before === 'en' ? 'zh-CN' : 'en');
};

test.beforeEach(async ({ request, page }) => {
  const status = await request.get('/api/system');
  expect(status.headers()['x-roadlens-temporary-fixture']).toBe('1');
  page.on('pageerror', (error) => {
    throw error;
  });
});

test('首次中文不加载英文词表，切换保留选中车牌、缩放和主题，刷新记住语言', async ({ page: p }) => {
  let loaded = 0;
  p.on('request', (r) => {
    if (/\/assets\/en-[^/]+\.js$/.test(r.url())) loaded++;
  });
  await p.goto('/#/desk/example/avenue');
  await expect(p.locator('.result')).toHaveCount(2, { timeout: 90000 });
  await expect(p.locator('html')).toHaveAttribute('lang', 'zh-CN');
  expect(loaded).toBe(0);
  await p.locator('.mark').last().click();
  await p.getByTitle('放大 (+)').click();
  await p.getByTitle('切换明暗主题').click();
  const before = p.url();
  await switchLocale(p);
  expect(loaded).toBe(1);
  await expect(p).toHaveTitle('Workbench · RoadLens-ALPR');
  await expect(p.getByRole('button', { name: 'RoadLens-ALPR home' })).toHaveText('RoadLens-ALPR');
  await expect(p.locator('.zoom')).toHaveText('125%');
  await expect(p.locator('.is-selected')).toContainText('沪A·D58271');
  await expect(p.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(p.locator('.color-dot').first()).toContainText('Blue');
  await expect(p.locator('.plate-layout').first()).toHaveText('Single-row');
  expect(p.url()).toBe(before);
  await switchLocale(p);
  await expect(p.locator('.color-dot').first()).toContainText('蓝色');
  await expect(p).toHaveTitle('识别工作台 · RoadLens-ALPR');
  await expect(p.locator('.brand')).toHaveAccessibleName('RoadLens-ALPR 主页');
  await switchLocale(p);
  expect(loaded).toBe(1);
  await p.reload();
  await expect(p.locator('h1')).toHaveText('Workbench');
  await expect(p.locator('.language-switch')).toHaveAccessibleName('切换到中文');
});

test('快捷启动仅覆盖语言一次，保留其他查询参数和页面，且忽略无效语言', async ({ page: p }) => {
  await p.goto('/?lang=en&source=docs#/queue');
  await expect(p.locator('html')).toHaveAttribute('lang', 'en');
  await expect(p.locator('h1')).toHaveText('Jobs');
  await expect(p.locator('.first-instructions h2')).toHaveText('No jobs yet');
  expect(new URL(p.url()).search).toBe('?source=docs');
  expect(new URL(p.url()).hash).toBe('#/queue');
  await switchLocale(p);
  await expect(p.locator('.first-instructions h2')).toHaveText('还没有识别任务');
  await expect(p.locator('.first-instructions p')).toContainText('导入图片或视频后');
  await p.reload();
  await expect(p.locator('h1')).toHaveText('任务中心');
  await p.goto('/?lang=fr#/queue');
  await expect(p.locator('html')).toHaveAttribute('lang', 'zh-CN');
  expect(new URL(p.url()).search).toBe('?lang=fr');
});

test('中英文界面均可用另一种语言查找全部页面和快捷操作，中文搜索不加载完整词表', async ({ page: p }) => {
  const catalog: Record<string, string> = JSON.parse(await readFile('../locales/en.json', 'utf8'));
  let fetchedCatalog = false;
  p.on('request', (r) => {
    if (/\/assets\/en-[^/]+\.js$/.test(r.url())) fetchedCatalog = true;
  });
  await p.goto('/#/queue');
  const dialog = p.getByRole('dialog');
  const query = dialog.getByRole('combobox');
  for (const english of [false, true]) {
    if (english) await switchLocale(p);
    await expect(p.locator('.appbar h1')).toHaveText(english ? 'Plate archive' : '任务中心');
    await p.keyboard.press('Control+k');
    const check = async (id: string, source: string) => {
      await query.fill(english ? source : catalog[source].toUpperCase());
      const first = dialog.getByRole('option').first();
      await expect(first).toHaveId('choice-' + id);
      await expect(first).toHaveAttribute('aria-selected', 'true');
      await expect(first).toContainText(english ? catalog[source] : source);
    };
    for (const [id, source] of Object.entries(pageNames)) await check('page-' + id, source);
    for (const id of ['settings', 'create', 'appearance', 'help'] as const)
      await check(id, actionNames[id]);
    await check('theme', actionNames.dark);
    await check(english ? 'page-stats' : 'page-library', english ? pageNames.stats : pageNames.library);
    await query.press('Enter');
    await expect(p.locator('.appbar h1')).toHaveText(english ? 'Statistics' : '车牌档案');
    expect(fetchedCatalog).toBe(english);
  }
});

test.describe('English browser', () => {
  test.use({ locale: 'en-US' });

  test('English defaults, private storage fallback and keyboard search', async ({ page: p }) => {
    await p.addInitScript(() =>
      Object.defineProperty(window, 'localStorage', {
        get() {
          throw new DOMException('Blocked', 'SecurityError');
        },
      }),
    );
    await p.goto('/#/queue');
    await expect(p.locator('h1')).toHaveText('Jobs');
    await p.keyboard.press('Control+k');
    const query = p.getByRole('combobox', { name: 'Search workspace' });
    await query.fill('车流分析');
    await expect(p.getByRole('option', { name: 'Traffic analysis' })).toBeVisible();
    await query.fill('PLATE ARCHIVE');
    await p.keyboard.press('Enter');
    await expect(p.locator('h1')).toHaveText('Plate archive');
    await p.keyboard.press('?');
    const dialog = p.getByRole('dialog');
    await expect(dialog.getByRole('link', { name: 'Download source' })).toHaveAttribute(
      'href',
      '/api/source',
    );
    await expect(dialog.getByRole('link', { name: 'Credits and sources' })).toHaveAttribute(
      'href',
      '/api/notices',
    );
    expect(
      await p.evaluate(async () => {
        const faces = await Promise.all([
          document.fonts.load('15px "Inter Variable"', 'ALPR'),
          document.fonts.load('500 13px "IBM Plex Mono"', '6537'),
          document.fonts.load('500 24px "RoadLens CJK"', '沪京车牌'),
        ]);
        return faces.every(
          (group) => group.length > 0 && group.every((font) => font.status === 'loaded'),
        );
      }),
    ).toBe(true);
    await dialog.getByPlaceholder('Search actions or keys').fill('FULL SCREEN');
    await expect(dialog.getByText('Full screen', { exact: true })).toBeVisible();
    await p.keyboard.press('Escape');
    await expect(dialog.getByRole('searchbox')).toHaveValue('');
    await p.keyboard.press('Escape');
    await expect(dialog).toBeHidden();
    await switchLocale(p);
    await expect(p.locator('h1')).toHaveText('车牌档案');
    await p.reload();
    await expect(p.locator('h1')).toHaveText('Plate archive');
  });

  test('Archive filters retain wire values and CSV leaves notes and filenames intact', async ({
    page: p,
    request,
  }) => {
    const response = await request.post('/api/examples/avenue', {
      headers: { 'X-RoadLens': '1' },
      data: {},
    });
    const id = (await response.json()).id;
    let raw: Task;
    await expect
      .poll(
        async () => {
          raw = await (await request.get('/api/jobs/' + id)).json();
          return raw.state;
        },
        { timeout: 90000 },
      )
      .toBe('done');
    const job = {
      ...raw!,
      sample: null,
      name: '工作空间.jpg',
      plates: raw!.plates.map((p) => ({ ...p, note: '入口 {0} <x>' })),
    };
    await p.route('**/api/jobs', async (route) => {
      const res = await route.fetch();
      await route.fulfill({ response: res, json: { ...(await res.json()), jobs: [job] } });
    });
    await p.goto('/#/library');
    await expect(p.locator('.plate-table tbody tr')).toHaveCount(2);
    for (const width of [320, 375, 390, 430, 768]) {
      await p.setViewportSize({ width, height: 850 });
      const overlap = await p.locator('.plate-table tbody tr').evaluateAll((rows) =>
        rows.some((row) => {
          const cells = Array.from(row.querySelectorAll('td'), (cell) => cell.getBoundingClientRect());
          return (
            cells[1].right > cells[2].left ||
            cells[2].right > cells[3].left ||
            cells[5].right > cells[6].left
          );
        }),
      );
      expect(overlap, 'Archive columns at ' + width).toBe(false);
    }
    await p.setViewportSize({ width: 1440, height: 900 });
    const field = p.getByLabel('Plate color');
    await field.selectOption({ label: 'Blue' });
    await expect(field).toHaveValue('蓝色');
    await expect(p.locator('tbody tr')).toHaveCount(1);
    await switchLocale(p);
    await expect(p.getByLabel('车牌颜色')).toHaveValue('蓝色');
    await expect(p.locator('tbody tr')).toHaveCount(1);
    await switchLocale(p);
    await expect(field).toHaveValue('蓝色');
    const download = p.waitForEvent('download');
    await p.getByRole('button', { name: 'Export CSV' }).click();
    const csv = await readFile(await (await download).path(), 'utf8');
    for (const text of [
      '"Plate number"',
      '"Blue"',
      '"Single-row"',
      '"Pending"',
      '"工作空间.jpg"',
      '"入口 {0} <x>"',
      '沪A6K219',
    ])
      expect(csv).toContain(text);
    expect(csv).not.toContain('沪AD58271');
  });

  test('English registry template and bilingual preview use canonical groups', async ({ page: p }) => {
    await p.goto('/#/registry');
    await p.locator('.registry').getByRole('button', { name: 'Import', exact: true }).click();
    const dialog = p.getByRole('dialog');
    const download = p.waitForEvent('download');
    await dialog.getByRole('button', { name: 'Download template' }).click();
    const csv = await readFile(await (await download).path(), 'utf8');
    expect(csv).toContain('"Plate number","Group","Notes","Expiry"');
    const file = dialog.locator('input[type=file]');
    const choose = (rows: string) =>
      file.setInputFiles({
        name: 'vehicles.csv',
        mimeType: 'text/csv',
        buffer: Buffer.from(csv + '\n' + rows),
      });
    await choose('沪A00006,Bad,,');
    await expect(p.locator('.toasts')).toContainText('Row 2 · Choose Resident');
    await choose('沪A00006,Watchlist,入口,\n浙A00005,常驻,Watchlist,');
    await expect(dialog.locator('.tag').filter({ hasText: 'Watchlist' })).toBeVisible();
    await expect(dialog.locator('.tag').filter({ hasText: 'Resident' })).toBeVisible();
    await expect(dialog).toContainText('入口');
  });

  test('Switching language keeps a zone filter and selected events in the sample report', async ({
    page: p,
  }) => {
    await p.goto('/#/flow');
    await p.getByRole('button', { name: 'Analyze sample' }).click();
    const events = p.locator('.flow-item');
    await expect(events).toHaveCount(2, { timeout: 90000 });
    await expect(p.locator('.flow-sources')).toContainText('Road traffic.mp4');
    await expect(p.getByLabel(/Select event Left/)).toHaveCount(1);
    await p.getByLabel('Direction and zone').selectOption({ label: 'Zone · Center zone' });
    await expect(events).toHaveCount(1);
    await p.getByLabel(/Select event Center zone/).check();
    await switchLocale(p);
    await expect(events).toHaveCount(1);
    await expect(events.first()).toContainText('中央区域');
    await expect(p.getByLabel(/选择事件 中央区域/)).toBeChecked();
    await switchLocale(p);
    await expect(p.getByLabel(/Select event Center zone/)).toBeChecked();
    const pending = p.waitForEvent('download');
    await p.getByRole('button', { name: 'Export report' }).click();
    const report = await pending;
    expect(report.suggestedFilename()).toMatch(/^RoadLens-ALPR-Traffic-.*\.html$/);
    const html = await readFile(await report.path(), 'utf8');
    expect(html).toContain('<title>RoadLens-ALPR · ');
    expect(html).toContain('<html lang="en">');
    expect(html).toContain('P001');
    expect(html).toContain('Center zone');
    expect(html).toContain('A4 landscape');
    expect(html).not.toMatch(/[\u3400-\u9fff]|37SX1|Road traffic\.mp4|<script/i);
  });

  test('Long English controls remain reachable across screen widths', async ({ page: p }) => {
    await p.goto('/#/desk/example/clip');
    await expect(p.locator('.video-moment').first()).toBeVisible({ timeout: 90000 });
    for (const width of [320, 360, 390, 521, 768, 921, 1024, 1131, 1280, 1440]) {
      await p.setViewportSize({ width, height: 800 });
      await p.evaluate(
        () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
      );
      const clipped = await p.evaluate(() => {
        const targets = ['.appbar', '.file-actions', '.result-foot', '.view-tools'];
        return Array.from(document.querySelectorAll(targets.join(',')))
          .filter((el) => el.clientWidth && el.scrollWidth > el.clientWidth + 3)
          .map((el) => el.className);
      });
      expect(clipped, 'width ' + width).toEqual([]);
      expect(await p.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    }
    await p.getByTitle('Capture frame', { exact: true }).click();
    await expect(p.locator('.extracted img')).toBeVisible();
    for (const width of [320, 360, 375, 428, 600]) {
      await p.setViewportSize({ width, height: 700 });
      const overflow = await p
        .locator('.frame-options,.frame-choice,.frame-dialog .dialog-content')
        .evaluateAll((rows) => rows.some((el) => el.scrollWidth > el.clientWidth + 2));
      expect(overflow, 'Frame capture at ' + width).toBe(false);
    }
  });
});
