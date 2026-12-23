import { expect, request, type Locator, type Page } from '@playwright/test';

export const AUTH_API = 'http://127.0.0.1:8790';
export const NOAUTH_API = 'http://127.0.0.1:8791';
export const ADMIN_KEY = 'adm-e2e';
export const LOGIN_PASSWORD = 'e2e-pass-123';

export function dateKeyShanghai(d: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai' }).format(d);
}

export function addDays(key: string, delta: number): string {
  const [y, m, d] = key.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + delta));
  return dt.toISOString().slice(0, 10);
}

/** 上海日期 + HH:MM → UTC ISO 字符串 */
export function shanghaiIso(dateKey: string, hhmm: string): string {
  return new Date(`${dateKey}T${hhmm}:00+08:00`).toISOString();
}

export interface SeedEvent {
  task_id?: string;
  event_id?: string;
  event_type: 'started' | 'progress' | 'blocked' | 'finished';
  status: string;
  occurred_at: string;
  title?: string;
  summary?: string;
  outcome?: string;
  blocker?: string;
  next_action?: string;
  project?: string | null;
  artifacts?: unknown[];
}

export async function postEvent(apiBase: string, ev: SeedEvent, agentKey?: string): Promise<unknown> {
  const ctx = await request.newContext({ baseURL: apiBase });
  try {
    const r = await ctx.post('/api/v1/events', {
      headers: agentKey ? { Authorization: 'Bearer ' + agentKey } : {},
      data: {
        task_id: ev.task_id || crypto.randomUUID(),
        event_id: ev.event_id || crypto.randomUUID(),
        ...ev,
      },
    });
    expect(r.status(), await r.text()).toBe(200);
    return await r.json();
  } finally {
    await ctx.dispose();
  }
}

export async function getJson(apiBase: string, path: string, key: string = ADMIN_KEY): Promise<any> {
  const ctx = await request.newContext({ baseURL: apiBase });
  try {
    const r = await ctx.get(path, { headers: key ? { Authorization: 'Bearer ' + key } : {} });
    expect(r.status(), await r.text()).toBe(200);
    return await r.json();
  } finally {
    await ctx.dispose();
  }
}

/** 清空某个测试 API 的全部任务与事件，保证用例之间互不影响 */
export async function resetApi(apiBase: string, key = ADMIN_KEY): Promise<void> {
  const ctx = await request.newContext({ baseURL: apiBase });
  try {
    const r = await ctx.get('/api/v1/tasks', { headers: { Authorization: 'Bearer ' + key } });
    expect(r.status(), await r.text()).toBe(200);
    const tasks = await r.json();
    for (const t of tasks) {
      const del = await ctx.delete(`/api/v1/tasks/${t.task_id}`, { headers: { Authorization: 'Bearer ' + key } });
      expect([200, 404]).toContain(del.status());
    }
  } finally {
    await ctx.dispose();
  }
}

export async function listTasks(apiBase: string, key = ADMIN_KEY): Promise<any[]> {
  return await getJson(apiBase, '/api/v1/tasks', key);
}

export async function listEvents(apiBase: string, key = ADMIN_KEY): Promise<any[]> {
  return await getJson(apiBase, '/api/v1/events', key);
}

/** 打开 auth 模式的网页客户端并输入管理员密钥通过闸门 */
export async function login(page: Page, url: string): Promise<void> {
  await page.goto(url);
  await page.locator('#gate-input').waitFor({ state: 'visible' });
  await page.locator('#gate-input').fill(LOGIN_PASSWORD);
  await page.locator('#gate-submit').click();
  await expect(page.locator('#key-gate')).toHaveCount(0);
  await expect(page.locator('#status-text')).toContainText('已连接');
}

/** 打开免验证客户端，等待首屏连接完成 */
export async function openNoAuth(page: Page, url: string): Promise<void> {
  await page.goto(url);
  await expect(page.locator('#status-text')).toContainText('本地免验证');
}

export async function selectDay(page: Page, dateKey: string): Promise<void> {
  await page.locator(`#calendar-grid .day[data-date="${dateKey}"]`).click();
  await expect(page.locator(`#calendar-grid .day[data-date="${dateKey}"]`)).toHaveClass(/selected/);
}

/** 点击会触发 window.confirm 的按钮：先挂监听自动接受/取消，再等待点击完成，返回弹窗文案 */
export async function clickDialog(page: Page, locator: Locator, action: 'accept' | 'dismiss' = 'accept'): Promise<string> {
  let message = '';
  page.once('dialog', async d => {
    message = d.message();
    if (action === 'accept') await d.accept();
    else await d.dismiss();
  });
  await locator.click();
  await expect.poll(() => message).not.toBe('');
  return message;
}
