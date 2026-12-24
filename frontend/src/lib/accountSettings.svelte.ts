// SPDX-License-Identifier: AGPL-3.0-or-later
// Personal settings of the signed-in account, loaded once and shared by the pages that use them.
import { getAccountSettings, setAccountSettings, type AccountSettings } from '#lib/api.js';

const DEFAULTS: AccountSettings = {
	gallery_tooltip: true,
	video_sound: false,
	groups_similarity: 0.47,
	groups_core_neighbors: 3,
	groups_mutual: true,
	trash_auto: true,
	trash_auto_marks: 3,
	trash_auto_similarity: 0.5,
	details_confirmed_from: 100,
	details_first: true,
	details_candidates_auto: 20,
	details_candidates_manual: 5,
	details_masked_from: 80,
	masks_enabled: true,
	masks_groups: ['person', 'animal'],
	street_shown: false,
	nearby_shown: false,
	nearby_radius_m: 250,
	nearby_batch: 25,
	ui_mode: 'work',
	// Until the settings arrive the app does not ask for the mode.
	ui_mode_chosen: true,
	filter_folded_work: false,
	filter_folded_view: true,
	filter_sections: ['todo', 'hints', 'content'],
	filter_sets: [],
	gallery_tile_size: 3,
	gallery_tile_shape: 'square',
	gallery_tile_fit: 'cover',
	check_repeats: 3
};

class AccountSettingsState {
	values = $state<AccountSettings>({ ...DEFAULTS });
	#loading: Promise<void> | null = null;

	load(): Promise<void> {
		this.#loading ??= getAccountSettings()
			.then((values) => {
				this.values = values;
			})
			.catch(() => {
				this.#loading = null; // the defaults until it works
			});
		return this.#loading;
	}

	async set(change: Partial<AccountSettings>): Promise<void> {
		this.values = await setAccountSettings(change);
	}

	/** Changes at once and keeps it in the background: for what the page shows as it is clicked
	 * (the filter panel folded, its sections). Not kept: it stays until the next load. */
	change(change: Partial<AccountSettings>): void {
		this.values = { ...this.values, ...change };
		setAccountSettings(change).catch(() => {});
	}
}

export const accountSettings = new AccountSettingsState();
