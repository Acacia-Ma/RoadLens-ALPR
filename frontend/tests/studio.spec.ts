import { test, expect, type APIRequestContext, type Page } from '@playwright/test';
import { readFile } from 'node:fs/promises';
const headers = { 'X-RoadLens': '1' };
const img = '../material/imgs/avenue.png',
  van = '../material/imgs/double_yellow.jpg',
  video = '../material/test.mp4';
const nav = (p: Page, name: string) => p.locator('nav').getByText(name, { exact: true }).click();
const go = async (p: Page) => {
  await p.goto('/');
  await expect(p.locator('.result .plate-number')).toHaveCount(2, { timeout: 90000 });
};
async function jobs(request: APIRequestContext) {
  const response = await request.get('/api/jobs');
  expect(response.headers()['x-roadlens-temporary-fixture']).toBe('1');
  return (await response.json()).jobs;
}
async function post(request: APIRequestContext, path: string, data: object) {
  const response = await request.post('/api/' + path, { headers, data });
  expect(response.ok(), path).toBeTruthy();
  return response.json();
}
async function idle(request: APIRequestContext) {
  await expect
    .poll(async () => (await request.get('/api/pulse')).json().then((x) => x.active.length), {
      timeout: 90000,
    })
    .toBe(0);
}
async function select(p: Page, files: string[]) {
  await p.getByText('新建识别', { exact: true }).click();
  await p.locator('input[type=file]').setInputFiles(files);
}
async function start(p: Page) {
  await p
    .getByRole('dialog')
    .getByRole('button', { name: /开始识别/ })
    .click();
  await p.waitForURL(/desk\/task\//);
}
const errors: string[] = [];
test.beforeEach(async ({ page, request }) => {
  errors.length = 0;
  await jobs(request);
  await post(request, 'queue', { paused: false });
  await idle(request);
  const items = await jobs(request);
  if (items.length) await post(request, 'delete', { ids: items.map((j: { id: string }) => j.id) });
  page.on('pageerror', (e) => errors.push(e.message));
});
test.afterEach(async ({ request }) => {
  await jobs(request);
  await post(request, 'queue', { paused: false });
  expect(errors).toEqual([]);
});

test('识别试算不存档，拖框、原图对比、复用与删除方案、通道独立配置', async ({ page: p, request }) => {
  await go(p);
  await p.keyboard.press('t');
  await expect(p.getByRole('dialog')).toHaveAccessibleName('识别试算');
  await p.getByLabel('暗光增强', { exact: true }).check();
  await p.getByText('画重点区域', { exact: true }).click();
  const area = await p.locator('.studio-canvas').boundingBox();
  expect(area).toBeTruthy();
  await p.mouse.move(area!.x + area!.width * 0.85, area!.y + area!.height * 0.8);
  await p.mouse.down();
  await p.mouse.move(area!.x + area!.width * 0.15, area!.y + area!.height * 0.25, { steps: 5 });
  await p.mouse.up();
  await expect(p.locator('.studio-focus')).toHaveCount(1);
  await p.getByText('试算对比', { exact: true }).click();
  await expect(p.locator('.trial-column').first().locator('.trial-rows button')).toHaveCount(2);
  await p.locator('.trial-column').first().locator('.trial-rows button').first().click();
  await expect(p.locator('.studio-caption')).toContainText('标准方案');
  await p.getByLabel('检测阈值', { exact: true }).fill('37');
  await expect(p.locator('.trial-pair')).toHaveCount(0);
  await p.getByTitle('保存或管理方案').click();
  await p.getByLabel('方案名称').fill('测试入口');
  await p.getByText('保存方案', { exact: true }).click();
  await p.getByText('应用设置', { exact: true }).click();
  await expect(p.getByLabel('车牌检测阈值')).toHaveValue('37');
  await p.keyboard.press('Escape');
  expect(await jobs(request)).toHaveLength(0);
  await nav(p, '自动收件');
  await p.getByLabel('收件方案 1').selectOption('测试入口');
  await expect(p.getByLabel('收件方案 1')).toHaveValue('测试入口');
  await p.getByLabel('收件方案 1').selectOption('');
  await nav(p, '实时相机');
  await p.getByLabel('相机识别方案').selectOption('测试入口');
  await expect(p.getByLabel('检测阈值', { exact: true })).toHaveValue('37');
  await select(p, [img]);
  await p.getByLabel('识别方案', { exact: true }).selectOption('测试入口');
  await start(p);
  await idle(request);
  const [j] = await jobs(request);
  expect(j.plan.light).toBe(true);
  expect(j.passes).toBe(2);
  expect(j.threshold).toBe(0.37);
  const expectBox = [1500, 2500, 8500, 8000];
  for (const [i, n] of j.plan.focus.entries()) expect(Math.abs(n - expectBox[i])).toBeLessThan(65);
  await expect(p.locator('.result .plate-number')).toHaveCount(2);
  await p.keyboard.press('t');
  await p.getByTitle('保存或管理方案').click();
  await p.getByTitle('删除方案 测试入口').click();
  await p.getByText('确认删除', { exact: true }).click();
  await expect(p.locator('.profile-manager')).not.toContainText('测试入口');
  await p.keyboard.press('Escape');
  await expect(p.getByRole('dialog')).toHaveAccessibleName('重新识别');
  expect((await jobs(request))[0].plan.light).toBe(true);
});

test('选段识别校正时钟、仅提交该时段、跨历史去重与保留不同选段', async ({ page: p, request }) => {
  await go(p);
  await select(p, [video, video]);
  await p.locator('.intake-try').first().click();
  await p.getByText('画面速览', { exact: true }).click();
  const strip = p.getByRole('region', { name: '视频画面速览' });
  await expect(strip.locator('img')).toHaveCount(6);
  await strip.getByRole('button', { name: '定位到原片第 54 帧', exact: true }).click();
  await expect(p.getByLabel('预览帧号')).toHaveValue('54');
  await expect(p.locator('.studio-seek')).toHaveCount(0);
  await p.keyboard.press('Shift+ArrowRight');
  await expect(p.getByLabel('预览帧号')).toHaveValue('89');
  await p.keyboard.press('Shift+ArrowLeft');
  await expect(p.getByLabel('预览帧号')).toHaveValue('1');
  await p.getByLabel('预览帧号').fill('54');
  await p.keyboard.press('Tab');
  await p.getByText('设为起点', { exact: false }).first().click();
  await expect(p.getByLabel('选段起始帧')).toHaveValue('54');
  await p.getByLabel('预览帧号').fill('62');
  await p.keyboard.press('Tab');
  await p.getByText('设为终点', { exact: false }).first().click();
  await expect(p.getByLabel('选段结束帧')).toHaveValue('62');
  await strip.getByText('查看所选范围', { exact: true }).click();
  await expect(strip.locator('.strip-frames button').first()).toHaveAttribute(
    'aria-label',
    '定位到原片第 54 帧',
  );
  await expect(strip.locator('.strip-frames button').last()).toHaveAttribute(
    'aria-label',
    '定位到原片第 62 帧',
  );
  await strip.getByText('查看全片', { exact: true }).click();
  await expect(strip.locator('.strip-frames button').first()).toHaveAttribute(
    'aria-label',
    '定位到原片第 1 帧',
  );
  await p.getByText('收起速览', { exact: true }).click();
  await p.getByLabel('选段结束帧').fill('53');
  await expect(p.getByText('应用设置', { exact: true })).toBeDisabled();
  await p.getByLabel('选段结束帧').fill('62');
  await p.getByText('试算对比', { exact: true }).click();
  await expect(p.locator('.trial-pair')).toContainText('粤A');
  await p.getByText('应用设置', { exact: true }).click();
  await p.getByText('检查重复', { exact: true }).click();
  await expect(p.getByText('本批次没有内容和识别范围都相同的文件')).toBeVisible();
  await p.locator('.intake-item').last().getByTitle('移除', { exact: true }).click();
  await p.locator('summary').first().click();
  await p.getByLabel('点位名称').fill('测试门');
  await p.getByLabel('拍摄时间', { exact: true }).fill('2026-08-07T08:00');
  const local = await p.evaluate(() => new Date('2026-08-07T08:00:00').getTime());
  await start(p);
  await idle(request);
  const [j] = await jobs(request);
  expect(j.frames).toBe(9);
  expect(j.segment).toMatchObject({ start: 53, end: 62, total: 89, offsetMs: 2208 });
  expect(j.context.captured).toBe(local + 2208);
  await expect(p.locator('.frame-index')).toBeVisible();
  await p.keyboard.press('t');
  const preview = p.getByLabel('预览帧号');
  await expect(preview).toBeVisible();
  expect(Number(await preview.inputValue())).toBeGreaterThanOrEqual(54);
  await expect(p.getByLabel('选段起始帧')).toHaveValue('54');
  await p.keyboard.press('Escape');
  await p.keyboard.press('Escape');
  await select(p, [video]);
  await p.getByText('历史查重', { exact: true }).click();
  await expect(p.locator('summary').first()).toContainText('识别范围不同');
  await expect(p.getByText(/移除 0 份已识别/)).toBeDisabled();
  await p.locator('.intake-try').click();
  await p.getByText('按时间选段', { exact: true }).click();
  await expect(p.getByText('应用设置', { exact: true })).toBeDisabled();
  await p.getByLabel('选段开始时间').fill('00：00：02.208');
  await p.getByLabel('选段结束时间').fill('4.0');
  await p.getByRole('button', { name: '采用时段', exact: true }).click();
  await expect(p.locator('.studio-time [role=alert]')).toContainText('片尾');
  await p.getByText('预览起点').click();
  await expect(p.getByLabel('预览帧号')).toHaveValue('54');
  await p.getByLabel('选段结束时间').fill('2.583');
  await p.getByLabel('选段结束时间').press('Enter');
  await expect(p.getByLabel('选段起始帧')).toHaveValue('54');
  await expect(p.getByLabel('选段结束帧')).toHaveValue('62');
  await p.getByText('应用设置', { exact: true }).click();
  await p.getByText('移除 1 份已识别', { exact: true }).click();
  await expect(p.locator('.intake-item')).toHaveCount(0);
  expect(await jobs(request)).toHaveLength(1);
});

test('试算窗口刷新后立即释放预览，不占后续试算名额', async ({ page: p, request }) => {
  await go(p);
  const opened = p.waitForResponse(
    (r) => r.url().endsWith('/api/previews') && r.request().method() === 'POST',
  );
  await p.keyboard.press('t');
  const { id } = await (await opened).json();
  await expect(p.getByAltText('试算原始画面')).toBeVisible();
  await p.reload();
  await expect
    .poll(
      async () =>
        (await request.post('/api/previews/' + id + '/frame', { data: { index: 0 }, headers })).status(),
      { timeout: 8000 },
    )
    .toBe(409);
  expect(await jobs(request)).toHaveLength(0);
});

test('队列暂停、置顶、跨页面继续及同批筛选', async ({ page: p, request }) => {
  await go(p);
  await nav(p, '任务中心');
  await p.getByText('暂停队列', { exact: true }).click();
  await expect(p.getByText('队列已暂停', { exact: true })).toBeVisible();
  await select(p, [img, van, '../material/imgs/moto.png']);
  await start(p);
  await expect.poll(async () => (await jobs(request)).length).toBe(3);
  await nav(p, '任务中心');
  await p.getByText('处理中', { exact: true }).click();
  const names = p.locator('.job-table .file-cell strong');
  await expect(names).toHaveText(['avenue.png', 'double_yellow.jpg', 'moto.png']);
  await p.locator('tbody tr').last().getByTitle('优先处理').click();
  await expect(names).toHaveText(['moto.png', 'avenue.png', 'double_yellow.jpg']);
  await p.reload();
  await expect(p.getByText('队列已暂停', { exact: true })).toBeVisible();
  await p.getByText('继续队列', { exact: true }).click();
  await idle(request);
  await p.getByText('查看同批 3 份', { exact: true }).first().click();
  await expect(p.getByTitle('取消批次筛选')).toBeVisible();
  await expect(p.locator('.job-table .tag.done')).toHaveCount(3);
});

test('示例批量试算可暂停继续，汇总无号码，明细筛选后下载', async ({ page: p, request }) => {
  await go(p);
  await nav(p, '批量试算');
  await p.getByText('开始示例试算').click();
  await p.getByText('停止试算', { exact: true }).click();
  await expect(p.getByText('继续试算', { exact: true })).toBeVisible({ timeout: 30000 });
  await p.getByText('继续试算', { exact: true }).click();
  await expect(p.locator('.bench-record')).toHaveCount(6, { timeout: 90000 });
  await expect(p.locator('.bench-note summary')).toContainText('暂无复核参照');
  expect(await jobs(request)).toHaveLength(0);
  const save = async (label: string) => {
    const dl = p.waitForEvent('download');
    await p.getByText(label, { exact: true }).click();
    return (await readFile(await (await dl).path())).toString('utf8');
  };
  const summary = await save('汇总 CSV');
  expect(summary).not.toContain('沪A');
  expect(summary).not.toContain('城市快速路');
  expect(summary.split('\r\n')).toHaveLength(3);
  await p.getByLabel('查找试算结果').fill('沪A6K');
  await expect(p.locator('.bench-record')).toHaveCount(1);
  const detail = await save('明细 CSV');
  expect(detail).toContain('沪A6K219');
  expect(detail).toContain('城市快速路');
  expect(detail.split('\r\n')).toHaveLength(2);
  await p.getByText('用此方案导入').click();
  await p.locator('input[type=file]').setInputFiles([van]);
  await expect(p.getByLabel('小车牌增强')).toBeChecked();
  await expect(p.getByLabel('检测阈值', { exact: true })).toHaveValue('25');
});

test('任务中心多选试算、配置选区、去重、参照差异、明确创建与跨窗口失效', async ({
  page: p,
  request,
}) => {
  await go(p);
  await select(p, [img, img, van]);
  await start(p);
  await idle(request);
  const sources = await jobs(request);
  await nav(p, '任务中心');
  await expect(p.locator('.job-table .done')).toHaveCount(3);
  await p.getByLabel('选择本页已结束的任务').check();
  await p.getByRole('button', { name: /试算图片/ }).click();
  await p.getByText('在首张素材上试算').click();
  await p.getByText('选取画面中央').click();
  await p.getByText('应用设置', { exact: true }).click();
  await expect(p.locator('.bench-focus')).toContainText('已套用重点区域');
  await p.getByText('清除区域', { exact: true }).click();
  await p.getByLabel('批量试算方案', { exact: true }).selectOption('标准');
  await p.getByLabel('检测阈值', { exact: true }).fill('95');
  // Hold the catalog heartbeat at its previous revision while a different tab finishes review.
  const previous = await (await request.get('/api/pulse')).json();
  await p.route('**/api/pulse', (route) => route.fulfill({ json: previous }));
  await p.waitForResponse('**/api/pulse');
  for (const t of sources) {
    await post(request, 'jobs/' + t.id + '/review', {
      changes: t.plates.map((q: { idx: number; version: number; number: string }) => ({
        idx: q.idx,
        decision: 'confirmed',
        number: q.number,
        version: q.version,
      })),
    });
  }
  await expect(p.locator('.bench-choose-all')).toContainText('0 份有复核参照');
  await p.getByRole('button', { name: /开始批量试算/ }).click();
  await expect(p.locator('.bench-record')).toHaveCount(3, { timeout: 30000 });
  await p.unroute('**/api/pulse');
  await expect(p.locator('.bench-note summary')).toContainText('去重后 2 份');
  await expect(p.locator('.bench-note summary')).toContainText('1 份重复');
  await expect(p.locator('.bench-metrics').first()).toContainText('3 / 3');
  await expect(p.locator('.bench-outcome.warn').first()).toHaveText('需核对');
  await p.getByLabel('全选可重新识别的图片').check();
  await p.getByText('按方案 B 识别 (2)').click();
  expect(await jobs(request)).toHaveLength(3);
  await p.getByText('确认创建新任务').click();
  await expect(p.getByText('已提交 2 份')).toBeVisible();
  await idle(request);
  const renewed = (await jobs(request)).filter((t: { threshold: number }) => t.threshold === 0.95);
  expect(renewed).toHaveLength(2);
  expect(renewed[0].batch).toBe(renewed[1].batch);
  await post(request, 'jobs/' + sources[0].id + '/review', {
    changes: [{ idx: 0, version: 1, decision: 'ignored' }],
  });
  await expect(p.locator('.bench-alert')).toContainText('来源任务或复核结果已变化');
  await expect(p.getByLabel('全选可重新识别的图片')).toHaveCount(0);
});
