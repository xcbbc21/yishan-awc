import { expect, test } from '@playwright/test';
import { AUTH_API, dateKeyShanghai, login, postEvent, resetApi, shanghaiIso } from './helpers';

test.beforeEach(async ({ page }) => {
  await resetApi(AUTH_API);
  const date = dateKeyShanghai();
  const first = { task_id: crypto.randomUUID(), title: '设计日历', project: '日历' };
  await postEvent(AUTH_API, { ...first, event_type: 'started', status: 'running', occurred_at: shanghaiIso(date, '09:05'), summary: '初稿' }, 'codex-e2e');
  await postEvent(AUTH_API, { ...first, event_type: 'finished', status: 'completed', occurred_at: shanghaiIso(date, '11:25'), summary: '交付日历', outcome: '设计图' }, 'codex-e2e');
  await postEvent(AUTH_API, { title: '检查用例', project: '测试', event_type: 'started', status: 'running', occurred_at: shanghaiIso(date, '10:15'), summary: '进行中' }, 'gemini-e2e');
  await login(page, 'http://127.0.0.1:4173');
});

test('从任务状态切换到时段，原有批量选择不会跟到新范围', async ({ page }) => {
  const cards = page.locator('.task-card');
  await expect(cards.first()).toContainText('检查用例');
  await page.getByRole('button', { name: '状态优先' }).click();
  await expect(cards.first()).toContainText('设计日历');
  await page.locator('[data-status="completed"]').click();
  await expect(cards).toHaveCount(1);
  await expect(page.locator('.hour.populated')).toHaveCount(2);
  await page.locator('#batch-btn').click();
  await page.locator('.batch-bar input').check();
  await expect(page.locator('.batch-count')).toHaveText('已选 2 条');
  await page.locator('.hour').nth(9).click();
  await expect(page.locator('.batch-bar')).toHaveCount(0);
  await expect(cards).toContainText('初稿');
  await expect(cards).not.toContainText('交付日历');
  await page.locator('#batch-btn').click();
  await expect(page.locator('.batch-count')).toHaveText('已选 0 条');
  await page.locator('.event-check').check();
  await page.getByRole('button', { name: '查看全天' }).click();
  await expect(page.locator('.batch-bar')).toHaveCount(0);
  await page.locator('#clear-filters').click();
  await expect(cards).toHaveCount(2);
});

test('键盘搜索、返回结果、快速清空和 Agent 筛选', async ({ page }) => {
  const input = page.locator('#search-input');
  await page.keyboard.press('/');
  await expect(input).toBeFocused();
  await input.fill('设计图');
  await page.locator('.clickable .task-link').click();
  await expect(input).toHaveValue('设计图');
  await page.getByRole('button', { name: '返回搜索结果' }).click();
  await expect(page.locator('#detail-title')).toHaveText('搜索结果');
  await input.fill('用例');
  await input.press('Escape');
  await expect(page.locator('.task-card')).toHaveCount(2);
  await page.locator('#agent-chips .chip', { hasText: 'Gemini' }).click();
  await expect(page.locator('.task-card')).toHaveCount(1);
  await expect(page.locator('.task-card')).toContainText('检查用例');
  await page.locator('#active-filters button').click();
  await expect(page.locator('.task-card')).toHaveCount(2);
});

test('手机可在抽屉筛选并打开时间线，三个视图不横向溢出', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.locator('.filter-trigger').click();
  await page.locator('[data-status="running"]').click();
  await page.getByRole('button', { name: '查看结果' }).click();
  await expect(page.locator('.task-card')).toHaveCount(1);
  await page.locator('.task-card .task-link').click();
  await expect(page.locator('#detail-title')).toHaveText('任务详情');
  await page.locator('#back-btn').click();
  for (const v of ['month', 'week', 'day']) {
    await page.locator('#view-' + v).click();
    await expect(page.locator('.view-' + v)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});

test('从时间线返回时保留长列表位置和键盘焦点', async ({ page }) => {
  const date = dateKeyShanghai();
  for (let i = 0; i < 8; i++) {
    await postEvent(AUTH_API, { title: '记录 ' + i, event_type: 'started', status: 'running',
      occurred_at: shanghaiIso(date, '15:0' + i), summary: '继续跟踪' }, 'codex-e2e');
  }
  await page.locator('#refresh-btn').click();
  await expect(page.locator('.task-card')).toHaveCount(10);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 800 });
    const link = page.locator('.task-card .task-link').nth(7);
    await link.evaluate(el => el.scrollIntoView({ block: 'center' }));
    const before = (await link.boundingBox())!.y;
    await link.click();
    await page.locator('#back-btn').click();
    await expect(link).toBeFocused();
    expect(Math.abs((await link.boundingBox())!.y - before)).toBeLessThan(2);
  }
});
