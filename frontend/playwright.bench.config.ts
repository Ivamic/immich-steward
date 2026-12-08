// SPDX-License-Identifier: AGPL-3.0-or-later
// Benchmarks in the browser (`pnpm bench:thumbnails`): the built app with its core answered by
// `e2e/fake-api.ts`, as the end-to-end tests; not run in CI.
import { defineConfig, devices } from '@playwright/test';

const PORT = 4318;

export default defineConfig({
	testDir: 'bench',
	testMatch: '*.bench.ts',
	workers: 1,
	reporter: 'list',
	use: { baseURL: `http://127.0.0.1:${PORT}`, locale: 'en-US' },
	projects: [
		{
			name: 'chromium',
			use: { ...devices['Desktop Chrome'], viewport: { width: 1400, height: 900 } }
		}
	],
	webServer: {
		command: `pnpm build && pnpm preview --host 127.0.0.1 --port ${PORT} --strictPort`,
		url: `http://127.0.0.1:${PORT}`,
		reuseExistingServer: false,
		timeout: 240_000
	}
});
