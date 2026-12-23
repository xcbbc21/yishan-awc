import { expect, test } from '@playwright/test';
import { AUTH_API, addDays, clickDialog, dateKeyShanghai, getJson, listTasks, login, postEvent, resetApi, selectDay, shanghaiIso } from './helpers';

test.beforeEach(async () => { await resetApi(AUTH_API); });

test('视图切换、筛选搜索与批量删除', async ({ page }) => {
  const today = dateKeyShanghai();
  const tomorrow = addDays(today, 1);
  const taskA = crypto.randomUUID();
  const taskB = crypto.randomUUID();
  const taskC = crypto.randomUUID();

  // 任务 A：今天 09:00 开始、09:30 完成（2 条事件）
  await postEvent(AUTH_API, { task_id: taskA, event_type: 'started', status: 'running', occurred_at: shanghaiIso(today, '09:00'), title: '批量任务A', summary: '开始A', project: '项目甲' }, 'codex-e2e');
  await postEvent(AUTH_API, { task_id: taskA, event_type: 'finished', status: 'completed', occurred_at: shanghaiIso(today, '09:30'), title: '批量任务A', summary: '完成A', outcome: '交付A', project: '项目甲' }, 'codex-e2e');
  // 任务 B：今天 11:00 开始（1 条事件）
  await postEvent(AUTH_API, { task_id: taskB, event_type: 'started', status: 'running', occurred_at: shanghaiIso(today, '11:00'), title: '批量任务B', summary: '开始B', project: '项目乙', blocker: '等待审批' }, 'gemini-e2e');
  // 任务 C：明天 08:00 开始（1 条事件）
  await postEvent(AUTH_API, { task_id: taskC, event_type: 'started', status: 'running', occurred_at: shanghaiIso(tomorrow, '08:00'), title: '周视图任务C', summary: '开始C', project: '项目丙' }, 'codex-e2e');

  await login(page, 'http://127.0.0.1:4173');

  // —— 月视图 ——
  await expect(page.locator('#view-month')).toHaveClass(/active/);
  await expect(page.locator('#calendar-grid')).toHaveClass(/view-month/);
  const monthLabel = await page.locator('#month-label').textContent();
  expect(monthLabel).toMatch(/^\d{4}年\d{1,2}月$/);
  await expect(page.locator('#month-stats')).toContainText('本月任务 3');
  await expect(page.locator('#month-stats')).toContainText('本月事件 4');

  const todayCell = page.locator(`#calendar-grid .day[data-date="${today}"]`);
  await expect(todayCell.locator('.m-task')).toHaveText('2 任务');
  await expect(todayCell.locator('.m-event')).toHaveText('3 事件');
  await expect(todayCell.locator('.day-chips')).toContainText('1 已完成');
  await expect(todayCell.locator('.day-chips')).toContainText('1 进行中');

  // 日期导航：下月再回今天
  await page.locator('#next-month').click();
  await expect(page.locator('#month-label')).not.toHaveText(monthLabel || '');
  await page.locator('#today-btn').click();
  await expect(page.locator('#month-label')).toHaveText(monthLabel || '');

  // —— 周视图 ——
  await page.locator('#view-week').click();
  await expect(page.locator('#calendar-grid')).toHaveClass(/view-week/);
  await expect(page.locator('#calendar-grid .day')).toHaveCount(7);
  const weekLabel = (await page.locator('#month-label').textContent()) || '';
  expect(weekLabel).toContain('–');
  await expect(page.locator('#month-stats')).toContainText('本周任务 3');
  await expect(page.locator('#month-stats')).toContainText('本周事件 4');
  await expect(page.locator('#calendar-grid')).toContainText('批量任务A');
  // 若明天仍在同一自然周内，应能看到任务 C；周日时明天属于下周，跳过该断言
  const weekText = (await page.locator('#calendar-grid').textContent()) || '';
  if (weekText.includes('批量任务B')) {
    expect(weekText).toContain('周视图任务C');
  }

  // —— 日视图 ——
  await page.locator('#view-day').click();
  await expect(page.locator('#calendar-grid')).toHaveClass(/view-day/);
  const dayLabel = (await page.locator('#month-label').textContent()) || '';
  expect(dayLabel.split(' ')[0]).toBe(today);
  await expect(page.locator('#month-stats')).toContainText('当日任务 2');
  await expect(page.locator('#month-stats')).toContainText('当日事件 3');
  await expect(page.locator('#calendar-grid .agenda-card')).toHaveCount(2);

  await page.locator('#view-month').click();
  await expect(page.locator('#month-label')).toHaveText(monthLabel || '');

  // —— 筛选与搜索 ——
  await page.locator('#agent-chips .chip', { hasText: 'Codex' }).click();
  await expect(page.locator(`#calendar-grid .day[data-date="${today}"] .m-task`)).toHaveText('1 任务');
  await page.locator('#clear-filters').click();
  await expect(page.locator(`#calendar-grid .day[data-date="${today}"] .m-task`)).toHaveText('2 任务');

  await page.locator('#search-input').fill('交付A');
  await expect(page.locator('#search-banner')).toBeVisible();
  await expect(page.locator('#detail-title')).toContainText('搜索结果');
  await expect(page.locator('#detail-content')).toContainText('批量任务A');
  await page.locator('#search-clear').click();
  await expect(page.locator('#search-banner')).toHaveCount(0);

  // —— 批量删除（在月视图按日批量）——
  await selectDay(page, today);
  await expect(page.locator('#detail-content .task-card.collapsed')).toHaveCount(2);
  await page.locator('#batch-btn').click();
  await expect(page.locator('#detail-content .event-check')).toHaveCount(3);
  await expect(page.locator('#detail-content .batch-bar')).toContainText('已选 0 条');

  // 全选当前日 → 删除选中 → 确认
  await page.locator('#detail-content .batch-bar input[type="checkbox"]').check();
  await expect(page.locator('#detail-content .batch-bar')).toContainText('已选 3 条');
  const batchMsg = await clickDialog(page, page.locator('#detail-content .batch-bar .btn.danger'), 'accept');
  expect(batchMsg).toContain('批量删除');

  await expect(page.locator('#detail-content .batch-bar')).toHaveCount(0);
  await expect(page.locator('#status-text')).toContainText('1 事件 / 1 任务');
  await expect(page.locator(`#calendar-grid .day[data-date="${today}"] .m-task`)).toHaveCount(0);
  await expect(page.locator(`#calendar-grid .day[data-date="${today}"] .day-metrics.muted`)).toHaveText('—');

  const tasksAfter = await listTasks(AUTH_API);
  expect(tasksAfter.map(t => t.task_id)).toEqual([taskC]);
  const eventsAfter = await getJson(AUTH_API, '/api/v1/events');
  expect(eventsAfter.every((e: any) => e.task_id === taskC)).toBe(true);

  // —— 任务详情里的时间轴批量选择（只选一条不应误删任务 A？此处只剩任务 C）——
  await selectDay(page, tomorrow);
  await page.locator('#detail-content .task-link', { hasText: '周视图任务C' }).click();
  await expect(page.locator('#detail-title')).toContainText('任务详情');
  await page.locator('#batch-btn').click();
  await expect(page.locator('#detail-content .tl-item .event-check')).toHaveCount(1);
  await page.locator('#back-btn').click();
  await expect(page.locator('#detail-title')).not.toContainText('任务详情');
  await expect(page.locator('#detail-content')).toContainText('周视图任务C');
});