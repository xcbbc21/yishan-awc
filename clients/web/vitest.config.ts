import { defineConfig } from 'vitest/config';

// 单元测试只跑 src 下的纯逻辑用例；e2e/ 下的 Playwright 用例由 playwright.config.ts 管理。
export default defineConfig({
  test: {
    include: ['src/**/*.test.ts'],
  },
});
