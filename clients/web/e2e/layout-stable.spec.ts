import { expect, test, type Page } from '@playwright/test';
import { AUTH_API, dateKeyShanghai, login, postEvent, resetApi, shanghaiIso } from './helpers';

test.beforeEach(async () => { await resetApi(AUTH_API); });

async function snapshotGrid(page: Page) {
  return await page.evaluate(() => {
    const grid = document.getElementById('calendar-grid')!;
    const g = grid.getBoundingClientRect();
    const detail = document.querySelector<HTMLElement>('.detail-panel')!;
    const overflows = document.documentElement.scrollHeight > document.documentElement.clientHeight + 1;
    const cells = [...grid.querySelectorAll<HTMLElement>('.day')].map(el => {
      const r = el.getBoundingClientRect();
      return { key: el.dataset.date, x: Math.round(r.x - g.x), y: Math.round(r.y - g.y), w: Math.round(r.width), h: Math.round(r.height) };
    });
    return {
      clientW: document.documentElement.clientWidth,
      clientH: document.documentElement.clientHeight,
      scrollH: document.documentElement.scrollHeight,
      overflows,
      detailScrolls: detail.scrollHeight > detail.clientHeight,
      cells,
    };
  });
}

test('选中空日期与长详情时，页面与日历网格几何保持稳定', async ({ page }) => {
  const today = dateKeyShanghai();
  const taskA = crypto.randomUUID();
  // 给今天塞入多条任务，并让任务 A 带许多条长日志，确保右侧详情内部滚动
  const pad = (n: number) => String(n).padStart(2, '0');
  await postEvent(AUTH_API, {
    task_id: taskA,
    event_type: 'started',
    status: 'running',
    occurred_at: shanghaiIso(today, '08:00'),
    title: '布局测试任务 1',
    summary: '很长的摘要 '.repeat(120),
  }, 'codex-e2e');
  for (let i = 0; i < 8; i++) {
    await postEvent(AUTH_API, {
      task_id: taskA,
      event_type: 'progress',
      status: 'running',
      occurred_at: shanghaiIso(today, `08:${pad(10 + i)}`),
      title: '布局测试任务 1',
      summary: '很长的进展摘要 '.repeat(60),
    }, 'codex-e2e');
  }
  for (let i = 0; i < 5; i++) {
    await postEvent(AUTH_API, {
      task_id: crypto.randomUUID(),
      event_type: 'started',
      status: 'running',
      occurred_at: shanghaiIso(today, `09:${pad(10 + i)}`),
      title: `布局测试任务 ${i + 2}`,
      summary: '很长的摘要 '.repeat(40),
      blocker: '很长的阻塞说明 '.repeat(20),
      next_action: '后续动作 '.repeat(20),
    }, 'codex-e2e');
  }

  await page.setViewportSize({ width: 1440, height: 900 });
  await login(page, 'http://127.0.0.1:4173');
  await page.locator('#today-btn').click();
  await expect(page.locator('#calendar-grid .day')).not.toHaveCount(0);

  // 顶层高度变量已设置；滚动条槽稳定，避免选中日期时列宽跳动
  const topbarVar = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--topbar-h').trim());
  expect(topbarVar).toMatch(/^\d+px$/);
  const gutter = await page.evaluate(() => getComputedStyle(document.documentElement).scrollbarGutter);
  expect(gutter).toContain('stable');

  // 选中有内容且详情很长的今天，并展开任务 A 的多条日志让右侧详情内部滚动
  await page.locator(`#calendar-grid .day[data-date="${today}"]`).click();
  await expect(page.locator(`#calendar-grid .day[data-date="${today}"]`)).toHaveClass(/selected/);
  await page.locator('#detail-content .task-card', { hasText: '布局测试任务 1' }).locator('.task-toggle').click();
  await expect(page.locator('#detail-content .task-card.expanded .event-item')).toHaveCount(9);

  const base = await snapshotGrid(page);
  expect(base.detailScrolls).toBe(true);
  expect(base.overflows).toBe(false);

  // 找到一个空白且在当月的日期
  const emptyKeys = await page.evaluate(() => {
    return [...document.querySelectorAll<HTMLElement>('#calendar-grid .day')]
      .filter(el => !el.classList.contains('out') && !el.querySelector('.day-metrics:not(.muted)'))
      .map(el => el.dataset.date!)
      .filter(Boolean);
  });
  expect(emptyKeys.length).toBeGreaterThan(0);

  for (const key of emptyKeys.slice(0, 2)) {
    await page.locator(`#calendar-grid .day[data-date="${key}"]`).click();
    await expect(page.locator(`#calendar-grid .day[data-date="${key}"]`)).toHaveClass(/selected/);
    const st = await snapshotGrid(page);
    expect(st.clientW).toBe(base.clientW);
    expect(st.scrollH).toBe(base.scrollH);
    expect(st.overflows).toBe(false);
    expect(st.cells).toEqual(base.cells);
  }

  // 月格共享同一宽度与高度
  const widths = new Set(base.cells.map(c => c.w));
  const heights = new Set(base.cells.map(c => c.h));
  expect(widths.size).toBe(1);
  expect(heights.size).toBe(1);

  // 周视图切换日期也稳定
  await page.locator('#view-week').click();
  await expect(page.locator('#calendar-grid')).toHaveClass(/view-week/);
  await page.locator('#today-btn').click();
  await expect(page.locator(`#calendar-grid .day[data-date="${today}"]`)).toHaveCount(1);
  const weekBase = await snapshotGrid(page);
  const weekEmpty = await page.evaluate(() => {
    return [...document.querySelectorAll<HTMLElement>('#calendar-grid .day')]
      .filter(el => el.dataset.date !== document.querySelector('#calendar-grid .day.today')?.getAttribute('data-date'))
      .filter(el => !el.querySelector('.week-events'))
      .map(el => el.dataset.date!)[0];
  });
  expect(weekEmpty).toBeTruthy();
  await page.locator(`#calendar-grid .day[data-date="${weekEmpty}"]`).click();
  const weekSel = await snapshotGrid(page);
  expect(weekSel.clientW).toBe(weekBase.clientW);
  expect(weekSel.scrollH).toBe(weekBase.scrollH);
  expect(weekSel.cells).toEqual(weekBase.cells);

  // 矮视口下：允许页面滚动，但切换日期不改变列宽与网格几何
  await page.setViewportSize({ width: 1280, height: 560 });
  await page.locator('#view-month').click();
  await expect(page.locator('#calendar-grid')).toHaveClass(/view-month/);
  const keyWithData = today;
  await page.locator(`#calendar-grid .day[data-date="${keyWithData}"]`).click();
  const shortA = await snapshotGrid(page);
  await page.locator(`#calendar-grid .day[data-date="${emptyKeys[0]}"]`).click();
  const shortB = await snapshotGrid(page);
  expect(shortA.overflows).toBe(true);
  expect(shortB.clientW).toBe(shortA.clientW);
  expect(shortB.cells).toEqual(shortA.cells);
});