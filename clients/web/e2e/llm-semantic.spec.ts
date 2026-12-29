import { expect, test } from '@playwright/test';
import {
  dateKeyShanghai,
  openNoAuth,
  postEvent,
  resetApi,
  shanghaiIso,
  NOAUTH_API,
} from './helpers';

test('本地免认证模式可配置自定义模型厂商并执行 AI 语义查询与返回', async ({ page }) => {
  await resetApi(NOAUTH_API, '');
  const today = dateKeyShanghai();
  const taskId = crypto.randomUUID();
  await postEvent(NOAUTH_API, {
    task_id: taskId,
    event_type: 'started',
    status: 'running',
    occurred_at: shanghaiIso(today, '09:00'),
    title: '域名 HTTPS 证书续期',
    summary: '更新 Caddy 自动续签配置',
    project: 'infra',
  });
  await postEvent(NOAUTH_API, {
    task_id: taskId,
    event_type: 'finished',
    status: 'completed',
    occurred_at: shanghaiIso(today, '10:30'),
    title: '域名 HTTPS 证书续期',
    summary: '续签成功并完成校检',
    outcome: '证书有效期延长 90 天',
    project: 'infra',
  });

  // Mock 连通性测试与语义查询响应（厂商 CRUD 真实落盘到后端 SQLite）
  await page.route('**/api/v1/llm/providers/test', async route => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        ok: true,
        latency_ms: 142,
        model: 'deepseek-chat',
        reply_preview: 'OK',
        error: null,
      }),
    });
  });

  await page.route('**/api/v1/calendar/semantic-search', async route => {
    const reqBody = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        query: reqBody.query,
        provider_id: reqBody.provider_id || 'mock-id',
        provider_name: 'DeepSeek',
        model: 'deepseek-chat',
        answer: '找到 1 项与证书续期直接相关的已完成任务。',
        interpreted_filters: {
          date_from: today,
          date_to: today,
          agent: null,
          status: 'completed',
          keywords: ['HTTPS', '证书'],
          intent_summary: '查询证书续期记录',
        },
        total: 1,
        items: [
          {
            task_id: taskId,
            score: 96,
            reason: '标题和成果均直接记录 HTTPS 证书续期',
            task: {
              task_id: taskId,
              status: 'completed',
              occurred_at: shanghaiIso(today, '10:30'),
              title: '域名 HTTPS 证书续期',
              summary: '续签成功并完成校检',
              outcome: '证书有效期延长 90 天',
              project: 'infra',
              agent: 'local',
            },
            latest_event: {
              task_id: taskId,
              event_id: crypto.randomUUID(),
              event_type: 'finished',
              status: 'completed',
              occurred_at: shanghaiIso(today, '10:30'),
              title: '域名 HTTPS 证书续期',
              summary: '续签成功并完成校检',
              outcome: '证书有效期延长 90 天',
              project: 'infra',
              agent: 'local',
            },
            matched_event_count: 2,
          },
        ],
        latency_ms: 820,
        mode: 'single_pass',
      }),
    });
  });

  await openNoAuth(page, 'http://127.0.0.1:4174');

  // 1. 打开 AI 模型配置弹窗（本地免认证模式下直接显示 AI 模型按钮）
  await page.locator('#llm-config-btn').click();
  await expect(page.locator('#agents-modal')).toBeVisible();
  await page.getByRole('button', { name: '+ 添加模型厂商' }).click();

  // 使用 DeepSeek 快捷预设并填写 API Key
  await page.getByRole('button', { name: 'DeepSeek', exact: true }).click();
  await page.locator('input[type="password"]').fill('sk-e2e-test-key-9988');

  // 测试连通性
  await page.getByRole('button', { name: '测试连通性' }).click();
  await expect(page.locator('#agents-modal')).toContainText('连通成功');

  // 保存并确认 API Key 脱敏展示
  await page.getByRole('button', { name: '保存配置' }).click();
  await expect(page.locator('#agents-modal')).toContainText('sk-e****9988');
  await expect(page.locator('#agents-modal')).not.toContainText('sk-e2e-test-key-9988');
  await page.getByRole('button', { name: '关闭' }).click();

  // 2. 切换顶部搜索为 AI 语义模式并发起自然语言查询
  await page.locator('#search-mode-semantic').click();
  await expect(page.locator('#detail-title')).toHaveText('AI 语义查询');
  await page.locator('#search-input').fill('证书续期完成了吗？');
  await page.locator('#semantic-submit-btn').click();

  await expect(page.locator('.semantic-summary-card')).toContainText('找到 1 项与证书续期直接相关的已完成任务');
  await expect(page.locator('.semantic-score')).toContainText('96% 相关');
  await expect(page.locator('.semantic-reason')).toContainText('标题和成果均直接记录 HTTPS 证书续期');

  // 3. 点击匹配任务进入详情，再点返回应保留语义查询结果
  await page.locator(`.semantic-card[data-task-id="${taskId}"] .task-link`).click();
  await expect(page.locator('#detail-title')).toHaveText('任务详情');
  await page.locator('#back-btn').click();
  await expect(page.locator('#detail-title')).toHaveText('AI 语义查询');
  await expect(page.locator('.semantic-summary-card')).toContainText('找到 1 项与证书续期直接相关的已完成任务');

  // 清理测试厂商配置
  await page.locator('#llm-config-btn').click();
  page.once('dialog', async d => d.accept());
  await page.locator('.llm-provider-card').getByRole('button', { name: '删除' }).click();
  await expect(page.locator('#agents-modal')).toContainText('暂未配置任何 LLM 模型厂商');
});
