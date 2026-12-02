// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushSync } from 'svelte';
import { describe, expect, it, vi } from 'vitest';

import type { AccountSettings } from '#lib/api.js';

let stored: Partial<AccountSettings> = { ui_mode: 'work', street_shown: false };
vi.mock('#lib/api.js', () => ({
	getAccountSettings: async () => ({ ...stored }),
	setAccountSettings: async (change: Partial<AccountSettings>) => {
		stored = { ...stored, ...change };
		return { ...stored };
	}
}));

const { accountSettings } = await import('#lib/accountSettings.svelte.js');
const { mode } = await import('#lib/mode.svelte.js');

describe('mode', () => {
	it('follows the mode alone, not every personal setting saved', async () => {
		await mode.load();
		const seen: string[] = [];
		const stop = $effect.root(() => {
			$effect(() => {
				seen.push(mode.current);
			});
		});
		flushSync();
		expect(seen).toEqual(['work']);

		// A setting saved on the photo card (the street-level images shown) left the card as it
		// was: before, it loaded the card again and dropped the picked point.
		await accountSettings.set({ street_shown: true });
		flushSync();
		expect(seen).toEqual(['work']);

		await mode.set('view');
		flushSync();
		expect(seen).toEqual(['work', 'view']);
		stop();
	});
});
