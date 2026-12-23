import { expect, test } from '@playwright/test';
import { LOGIN_PASSWORD, NOAUTH_API, postEvent, dateKeyShanghai, shanghaiIso, login, openNoAuth, resetApi } from './helpers';

test.describe('连接与登录闸门', () => {
  test.beforeEach(async () => {
    await resetApi('http://127.0.0.1:8790');
    await resetApi(NOAUTH_API);
  });

  test('auth 模式：未登录时显示闸门、拒绝错误密码、输入正确密码后显示数据', async ({ page }) => {
    const today = dateKeyShanghai();
    await postEvent(
      'http://127.0.0.1:8790',
      { event_type: 'started', status: 'running', occurred_at: shanghaiIso(today, '09:00'), title: '闸门测试任务', summary: '开始', project: '项目甲' },
      'codex-e2e',
    );

    await page.goto('http://127.0.0.1:4173');
    await expect(page.locator('#key-gate')).toBeVisible();
    await expect(page.locator('#status-text')).toHaveText('未连接');
    await expect(page.locator('#calendar-grid .day')).not.toHaveCount(0);

    await page.locator('#gate-input').fill('wrong-password');
    await page.locator('#gate-submit').click();
    await expect(page.locator('#gate-error')).toContainText('401');

    await page.locator('#gate-input').fill(LOGIN_PASSWORD);
    await page.locator('#gate-submit').click();
    await expect(page.locator('#key-gate')).toHaveCount(0);
    await expect(page.locator('#status-text')).toContainText('已连接');
    await expect(page.locator('#key-btn')).toBeVisible();
    await expect(page.locator('#month-stats')).toContainText('本月任务 1');
    await page.locator(`#calendar-grid .day[data-date="${today}"]`).click();
    await expect(page.locator('#detail-content')).toContainText('闸门测试任务');
  });

  test('auth 模式：会话 Token 保存在本地存储，刷新页面后无需重复登录', async ({ page }) => {
    await login(page, 'http://127.0.0.1:4173');
    const stored = await page.evaluate(() => localStorage.getItem('yishan_awc_session_token'));
    expect(stored).toBeTruthy();
    expect(stored).not.toBe(LOGIN_PASSWORD);
    await page.reload();
    await expect(page.locator('#key-gate')).toHaveCount(0);
    await expect(page.locator('#status-text')).toContainText('已连接');
  });

  test('auth 模式：退出登录会撤销会话并回到登录页', async ({ page }) => {
    await login(page, 'http://127.0.0.1:4173');
    const token = await page.evaluate(() => localStorage.getItem('yishan_awc_session_token'));
    await page.locator('#logout-btn').click();
    await expect(page.locator('#key-gate')).toBeVisible();
    await expect(page.locator('#status-text')).toHaveText('未连接');
    expect(await page.evaluate(() => localStorage.getItem('yishan_awc_session_token'))).toBeNull();
    // Token 已被服务端撤销
    const r = await page.request.get('http://127.0.0.1:8790/api/v1/tasks', {
      headers: { Authorization: 'Bearer ' + token },
    });
    expect(r.status()).toBe(401);
  });

  test('免验证模式：不弹闸门，状态显示本地免验证', async ({ page }) => {
    const today = dateKeyShanghai();
    await postEvent(NOAUTH_API, {
      event_type: 'started',
      status: 'running',
      occurred_at: shanghaiIso(today, '09:00'),
      title: '免验证任务',
      summary: '不需要密钥',
    });

    await openNoAuth(page, 'http://127.0.0.1:4174');
    await expect(page.locator('#key-gate')).toHaveCount(0);
    await expect(page.locator('#key-btn')).toBeHidden();
    await expect(page.locator('#month-stats')).toContainText('本月任务 1');
    await page.locator(`#calendar-grid .day[data-date="${today}"]`).click();
    await expect(page.locator('#detail-content')).toContainText('免验证任务');
  });
});