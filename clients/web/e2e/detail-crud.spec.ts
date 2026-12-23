import { expect, test } from '@playwright/test';
import { AUTH_API, addDays, clickDialog, dateKeyShanghai, getJson, listTasks, listEvents, login, postEvent, resetApi, selectDay, shanghaiIso } from './helpers';

test.beforeEach(async () => { await resetApi(AUTH_API); });

test('折叠、单条删除、删最后一条、删任务与任务详情时间轴', async ({ page }) => {
  const today = dateKeyShanghai();
  const otherDay = addDays(today, 1);
  // 确保选中的“其他日期”与今天不同且在同月内；若跨月则用前一天
  const anchor = otherDay.slice(0, 7) === today.slice(0, 7) ? otherDay : addDays(today, -1);
  const taskA = crypto.randomUUID();
  const taskB = crypto.randomUUID();

  await postEvent(AUTH_API, { task_id: taskA, event_type: 'started', status: 'running', occurred_at: shanghaiIso(today, '09:00'), title: '折叠验收任务A', summary: '开始A', project: '项目甲' }, 'codex-e2e');
  await postEvent(AUTH_API, { task_id: taskA, event_type: 'finished', status: 'completed', occurred_at: shanghaiIso(today, '09:30'), title: '折叠验收任务A', summary: '完成A的最终摘要', outcome: 'A成果', project: '项目甲' }, 'codex-e2e');
  await postEvent(AUTH_API, { task_id: taskB, event_type: 'started', status: 'running', occurred_at: shanghaiIso(today, '11:00'), title: '折叠验收任务B', summary: '开始B的摘要' }, 'gemini-e2e');

  await login(page, 'http://127.0.0.1:4173');
  await page.locator('#today-btn').click();
  await selectDay(page, today);

  // 默认折叠：两张任务卡都折叠，不显示事件正文与删除按钮
  await expect(page.locator('#detail-content .task-card.collapsed')).toHaveCount(2);
  await expect(page.locator('#detail-content .task-card.expanded')).toHaveCount(0);
  await expect(page.locator('#detail-content .event-item')).toHaveCount(0);
  await expect(page.locator('#detail-content .del-btn')).toHaveCount(0);
  await expect(page.locator('#detail-content .task-toggle')).toHaveCount(2);
  await expect(page.locator('#detail-content .task-toggle').first()).toHaveAttribute('aria-expanded', 'false');
  const collapsedText = (await page.locator('#detail-content').textContent()) || '';
  expect(collapsedText).toContain('完成A的最终摘要');
  expect(collapsedText).toContain('开始B的摘要');
  expect(collapsedText).toContain('共 2 条日志');
  expect(collapsedText).toContain('共 1 条日志');

  // 展开任务 A
  const cardA = page.locator('#detail-content .task-card', { hasText: '折叠验收任务A' });
  await cardA.locator('.task-toggle').click();
  await expect(page.locator('#detail-content .task-card.collapsed')).toHaveCount(1);
  await expect(page.locator('#detail-content .task-card.expanded').locator('.del-btn')).toHaveCount(2);
  await expect(page.locator('#detail-content .task-card.expanded')).toContainText('完成A的最终摘要');
  await expect(page.locator('#detail-content .task-card.expanded .task-toggle')).toHaveAttribute('aria-expanded', 'true');

  // 收起
  await cardA.locator('.task-toggle').click();
  await expect(page.locator('#detail-content .task-card.collapsed')).toHaveCount(2);

  // 切日重置展开状态
  await cardA.locator('.task-toggle').click();
  await expect(page.locator('#detail-content .task-card.expanded')).toHaveCount(1);
  await selectDay(page, anchor);
  await selectDay(page, today);
  await expect(page.locator('#detail-content .task-card.collapsed')).toHaveCount(2);

  // 批量模式强制展开全部、显示复选框与批量条
  await page.locator('#batch-btn').click();
  await expect(page.locator('#detail-content .task-card.expanded')).toHaveCount(2);
  await expect(page.locator('#detail-content .task-toggle')).toHaveCount(0);
  await expect(page.locator('#detail-content .event-check')).toHaveCount(3);
  await expect(page.locator('#detail-content .batch-bar')).toContainText('已选 0 条');
  await page.locator('#detail-content .batch-bar .btn.ghost').click();
  await expect(page.locator('#detail-content .batch-bar')).toHaveCount(0);
  await expect(page.locator('#detail-content .task-card.collapsed')).toHaveCount(2);

  // 单条删除：先取消、再确认
  await cardA.locator('.task-toggle').click();
  await clickDialog(page, cardA.locator('.del-btn').first(), 'dismiss');
  await expect(page.locator('#detail-content .task-card.expanded .event-item')).toHaveCount(2);

  const singleMsg = await clickDialog(page, cardA.locator('.del-btn').first(), 'accept');
  expect(singleMsg).toContain('删除');

  await expect(page.locator('#status-text')).toContainText('2 事件 / 2 任务');
  const tasksAfterOne = await listTasks(AUTH_API);
  expect(tasksAfterOne.length).toBe(2);
  const eventsAfterOne = await listEvents(AUTH_API);
  expect(eventsAfterOne.filter((e: any) => e.task_id === taskA).length).toBe(1);

  // 删除任务 A 最后一条日志 → 连同任务一起移除
  if (await cardA.evaluate(el => el.classList.contains('collapsed'))) {
    await cardA.locator('.task-toggle').click();
  }
  await expect(cardA.locator('.del-btn')).toHaveCount(1);
  const lastMsg = await clickDialog(page, cardA.locator('.del-btn').first(), 'accept');
  expect(lastMsg).toContain('最后一条');
  await expect(page.locator('#detail-content .task-card')).toHaveCount(1);
  await expect(page.locator('#detail-content')).not.toContainText('折叠验收任务A');

  // 进入任务 B 详情：时间轴 1 条，删除按钮 1 个；删除任务
  await page.locator('#detail-content .task-link', { hasText: '折叠验收任务B' }).click();
  await expect(page.locator('#detail-title')).toContainText('任务详情');
  await expect(page.locator('#detail-content .tl-item')).toHaveCount(1);
  await expect(page.locator('#detail-content .tl-item .del-btn')).toHaveCount(1);

  const taskMsg = await clickDialog(page, page.locator('#detail-content .card .btn.danger', { hasText: '删除任务' }), 'accept');
  expect(taskMsg).toContain('折叠验收任务B');
  await expect(page.locator('#detail-content')).toContainText('当天暂无工作记录');

  expect((await listTasks(AUTH_API)).length).toBe(0);
  expect((await getJson(AUTH_API, '/api/v1/events')).length).toBe(0);
});