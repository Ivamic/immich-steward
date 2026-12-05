// SPDX-License-Identifier: AGPL-3.0-or-later
// What the gallery and the map both say of their filters: the period as words, and the names
// the chips of the filters on take from the options of the account.
import { NO_ALBUM, type FilterOptions, type GalleryFilter } from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';
import { getLocale } from '#lib/paraglide/runtime.js';
import { cameraName } from '#lib/suggestions/format.js';
import type { ChipNames } from './panel.js';

/** The options before they arrive: nothing to choose from yet. */
export const NO_OPTIONS: FilterOptions = {
	cameras: [],
	albums: [],
	failed_modules: [],
	nearby_minutes: 15
};

/** The period of the filter in words, or "Period" when there is none. */
export function periodLabel(filter: GalleryFilter): string {
	const format = new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium' });
	const day = (value: string) => {
		const [y, mo, d] = value.split('-').map(Number);
		return format.format(new Date(y, mo - 1, d));
	};
	const { date_from: from, date_to: to } = filter;
	if (from && to) return m.filter_period_range({ from: day(from), to: day(to) });
	if (from) return m.filter_period_from({ date: day(from) });
	if (to) return m.filter_period_to({ date: day(to) });
	return m.filter_period();
}

export function chipNames(options: FilterOptions, period: string): ChipNames {
	return {
		camera: (value) => {
			const camera = options.cameras.find((c) => c.value === value);
			return (camera && cameraName(camera.make, camera.model)) || m.filter_camera_unknown();
		},
		album: (id) =>
			id === NO_ALBUM
				? m.filter_album_none()
				: (options.albums.find((a) => a.id === id)?.name ?? m.filter_album()),
		period
	};
}
