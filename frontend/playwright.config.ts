// SPDX-License-Identifier: AGPL-3.0-or-later
// End-to-end tests (`pnpm test:e2e`): the built app in a browser, its core answered by
// `e2e/fake-api.ts`. The browser once: `pnpm exec playwright install chromium`.
import { defineConfig, devices } from '@playwright/test';

const PORT = 4317;

export default defineConfig({
	testDir: 'e2e',
	fullyParallel: true,
	forbidOnly: Boolean(process.env.CI),
	reporter: 'list',
	use: {
		baseURL: `http://127.0.0.1:${PORT}`,
		locale: 'en-US',
		trace: 'retain-on-failure'
	},
	projects: [
		{
			name: 'chromium',
			use: { ...devices['Desktop Chrome'], viewport: { width: 1400, height: 900 } }
		}
	],
	webServer: {
		command: `pnpm build && pnpm preview --host 127.0.0.1 --port ${PORT} --strictPort`,
		url: `http://127.0.0.1:${PORT}`,
		reuseExistingServer: !process.env.CI,
		timeout: 240_000
	}
});
