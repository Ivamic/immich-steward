// SPDX-License-Identifier: AGPL-3.0-or-later
import { flushSync } from 'svelte';
import { describe, expect, it, vi } from 'vitest';

import type { AccountSettings } from '#lib/api.js';

// Not chosen yet: the account never saved its mode.
let stored: Partial<AccountSettings> = {
	ui_mode: 'work',
	ui_mode_chosen: false,
	street_shown: false
};
vi.mock('#lib/api.js', () => ({
	getAccountSettings: async () => ({ ...stored }),
	// As the core: saving the mode is choosing it.
	setAccountSettings: async (change: Partial<AccountSettings>) => {
		stored = { ...stored, ...change, ...('ui_mode' in change ? { ui_mode_chosen: true } : {}) };
		return { ...stored };
	}
}));

const { accountSettings } = await import('#lib/accountSettings.svelte.js');
const { mode } = await import('#lib/mode.svelte.js');

describe('mode', () => {
	it('asks for the mode until the account chooses one (D-271)', async () => {
		await mode.load();
		expect(mode.asking).toBe(true);
		await mode.set('work');
		expect(mode.asking).toBe(false);
	});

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
