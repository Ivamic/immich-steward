// SPDX-License-Identifier: AGPL-3.0-or-later
// Sets of filters (D-289): ready ones and those the account saved. A set is the address of the
// gallery with its filters, so it opens by a link too.
import { ANY_MODULE, type GalleryFilter, type ShowCounts } from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';
import {
	activeFilters,
	defaultFilter,
	failedFilter,
	filterFromUrl,
	filterToUrl,
	type FilterMode
} from '../filter.js';

export interface ReadySet {
	id: string;
	name: () => string;
	/** What is in it. */
	what: () => string;
	filter: GalleryFilter;
}

/** The ready sets: of the work, so only in its mode. */
export const READY_SETS: readonly ReadySet[] = [
	{
		id: 'can_place',
		name: m.filter_set_can_place,
		what: m.filter_set_can_place_what,
		filter: { ...defaultFilter, marks: { ...defaultFilter.marks, hinted: 'only' } }
	},
	{
		id: 'problems',
		name: m.filter_set_problems,
		what: m.filter_set_problems_what,
		filter: failedFilter(ANY_MODULE)
	},
	{
		id: 'people',
		name: m.filter_set_people,
		what: m.filter_set_people_what,
		filter: { ...defaultFilter, marks: { ...defaultFilter.marks, people: 'only' } }
	}
];

/** The query a set keeps: the filters, the type and the order. */
export const setQuery = (filter: GalleryFilter): string => filterToUrl(filter);

/** The filter of a saved set, as the mode shows it. */
export const setFilter = (query: string, mode: FilterMode): GalleryFilter =>
	filterFromUrl(new URLSearchParams(query), mode);

/** Whether the gallery shows the set now. */
export const isShown = (set: GalleryFilter, filter: GalleryFilter): boolean =>
	filterToUrl(set) === filterToUrl(filter);

/** How many filters a saved set turns on. */
export const setSize = (query: string, mode: FilterMode): number =>
	activeFilters(setFilter(query, mode), mode);

/** The photos of a set, from the counts of "what to do" under its other filters. */
export const setCount = (filter: GalleryFilter, counts: ShowCounts): number =>
	filter.show.reduce((sum, category) => sum + counts[category], 0);

/** A period ready to pick, from today. */
export type PeriodPreset = 'today' | 'week' | 'month' | 'this_year';
export const PERIOD_PRESETS: readonly PeriodPreset[] = ['today', 'week', 'month', 'this_year'];

const iso = (day: Date): string =>
	`${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`;

/** The days of a preset: up to today; a week and a month count back from it. */
export function presetPeriod(
	preset: PeriodPreset,
	today: Date
): { date_from: string; date_to: string } {
	const from = new Date(today);
	if (preset === 'week') from.setDate(from.getDate() - 6);
	if (preset === 'month') from.setMonth(from.getMonth() - 1, from.getDate() + 1);
	if (preset === 'this_year') from.setMonth(0, 1);
	return { date_from: iso(from), date_to: iso(today) };
}

export const yearPeriod = (year: number) => ({
	date_from: `${year}-01-01`,
	date_to: `${year}-12-31`
});

/** The preset or year the period is, if it is one. */
export function periodChoice(
	filter: Pick<GalleryFilter, 'date_from' | 'date_to'>,
	today: Date
): PeriodPreset | number | null {
	for (const preset of PERIOD_PRESETS) {
		const days = presetPeriod(preset, today);
		if (days.date_from === filter.date_from && days.date_to === filter.date_to) return preset;
	}
	const year = Number(filter.date_from?.slice(0, 4));
	const whole = yearPeriod(year);
	return whole.date_from === filter.date_from && whole.date_to === filter.date_to ? year : null;
}
