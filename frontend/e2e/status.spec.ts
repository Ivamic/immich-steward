// SPDX-License-Identifier: AGPL-3.0-or-later
// The Status page (Processing before 0.18): in both modes, with a mark in the menu when the
// server has a problem, and the fixes for a database short of shared memory or with indexes
// waiting for its new rules of sorting text.
import { expect, test } from '@playwright/test';
import { fakeCore, healthy } from './fake-api.js';

function shortOfSharedMemory() {
	const health = healthy();
	health.database.shared_memory_errors = 3;
	(health.database as Record<string, unknown>).shared_memory_last_at = '2026-12-09T07:16:46Z';
	return health;
}

test('Status is in the menu of both modes, without a mark on a healthy server', async ({
	page
}) => {
	for (const mode of ['work', 'view'] as const) {
		await page.unrouteAll();
		await fakeCore(page, undefined, { mode });
		await page.goto('/');
		const nav = page.locator('.st-header__nav');
		await expect(nav.getByRole('link', { name: 'Gallery' })).toBeVisible();
		await expect(nav.getByRole('link', { name: 'Status' })).toBeVisible();
		await expect(nav.getByRole('link', { name: 'Groups' })).toHaveCount(mode === 'view' ? 0 : 1);
		await expect(nav.locator('.st-navmark')).toHaveCount(0);
	}
});

test('a database short of shared memory: a warning mark and the fix on the page', async ({
	page
}) => {
	await fakeCore(page, undefined, { mode: 'view', health: shortOfSharedMemory() });
	await page.goto('/');
	const link = page.locator('.st-header__nav').getByRole('link', { name: /^Status/ });
	await expect(link.locator('.st-navmark--warning')).toBeVisible();

	await link.click();
	await expect(page).toHaveURL(/\/status$/);
	await expect(page.getByRole('heading', { name: 'Status', level: 1 })).toBeVisible();
	const warning = page.getByRole('status').filter({ hasText: 'ran out of shared memory' });
	await expect(warning).toContainText('Queries refused since the database started: 3');
	await expect(warning).toContainText('shm_size: 256mb');
});

test('indexes waiting for the new rules of sorting text: a warning and the commands', async ({
	page
}) => {
	const health = healthy();
	health.database.collation_changed = true;
	await fakeCore(page, undefined, { health });
	await page.goto('/status');
	await expect(page.locator('.st-header__nav .st-navmark--warning')).toBeVisible();
	const warning = page.getByRole('status').filter({ hasText: 'new rules of sorting text' });
	await expect(warning).toContainText('REINDEX DATABASE steward;');
	await expect(warning).toContainText('REFRESH COLLATION VERSION');
});

test('an unreachable Immich: an error mark', async ({ page }) => {
	const health = healthy();
	health.immich.reachable = false;
	await fakeCore(page, undefined, { health });
	await page.goto('/');
	await expect(page.locator('.st-header__nav .st-navmark--error')).toBeVisible();
});

test('on a phone the mark is on the menu button and beside the page in the menu', async ({
	page
}) => {
	await page.setViewportSize({ width: 390, height: 800 });
	await fakeCore(page, undefined, { health: shortOfSharedMemory() });
	await page.goto('/');
	await expect(page.locator('.st-headmenu__mark')).toBeVisible();
	await page.getByRole('button', { name: 'Menu' }).click();
	await expect(
		page
			.locator('.st-headmenu__pages')
			.getByRole('link', { name: /^Status/ })
			.locator('.st-navmark')
	).toBeVisible();
});

test('the old address of the page leads to Status', async ({ page }) => {
	await fakeCore(page);
	await page.goto('/processing');
	await expect(page).toHaveURL(/\/status$/);
});
