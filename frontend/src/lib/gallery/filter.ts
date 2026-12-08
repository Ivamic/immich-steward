// SPDX-License-Identifier: AGPL-3.0-or-later
// The gallery filter lives in the page URL, so that a filtered view can be bookmarked and
// survives going to a photo and back.
import {
	ANY_MODULE,
	filterParams,
	inclusionOf,
	MARKS,
	ORIENTATIONS,
	SHOW_CATEGORIES,
	type GalleryFilter,
	type Mark,
	type Presence,
	type ShowCategory,
	type UiMode
} from '#lib/api.js';

const noMarks = (): Record<Mark, Presence> =>
	Object.fromEntries(MARKS.map((mark) => [mark, 'with'])) as Record<Mark, Presence>;

export const defaultFilter: GalleryFilter = {
	show: ['todo'],
	type: 'all',
	cameras: [],
	album: null,
	date_from: null,
	date_to: null,
	orientations: [],
	archived: 'off',
	locked_folder: 'off',
	marks: noMarks(),
	failed_module: ANY_MODULE,
	failure: null,
	order: 'newest',
	stacks: 'all'
};

/** The gallery of the mode "view" (D-254): the whole library, without the filters of the work,
 * an Immich stack as one photo (D-312). */
export const viewFilter: GalleryFilter = {
	...defaultFilter,
	show: [...SHOW_CATEGORIES],
	stacks: 'one'
};

/** Where the filter is used: the gallery in a mode of the app, or the map, which shows the
 * located photos alone and so none of the work on places (D-289). */
export type FilterMode = UiMode | 'map';

export const defaultFilterOf = (mode: FilterMode): GalleryFilter =>
	mode === 'view' ? viewFilter : defaultFilter;

/** The marks only the work filters by (D-254): the hints and the failed runs. */
export const WORK_MARKS: readonly Mark[] = [
	'hinted',
	'geoclip_confident',
	'similar_confident',
	'details_confirmed',
	'nearby',
	'little_background',
	'failed'
];

/** The place in "view" (D-289): every photo, those with a location, those without one. It is
 * the groups of "what to do" of the work, taken whole: with a location, or the other three. */
export type Place = 'all' | 'with' | 'without';
export const PLACES: readonly Place[] = ['all', 'with', 'without'];
export const PLACE_SHOW: Record<Place, readonly ShowCategory[]> = {
	all: SHOW_CATEGORIES,
	with: ['with'],
	without: ['todo', 'skipped', 'not_applicable']
};

/** The place the groups shown make; any other choice of groups (of the work) is every photo. */
export function placeOf(show: readonly ShowCategory[]): Place {
	const same = (place: Place) => show.join() === PLACE_SHOW[place].join();
	return same('with') ? 'with' : same('without') ? 'without' : 'all';
}

/** The filter as the mode shows it: in "view" and on the map, what only the work filters by (the
 * groups of "what to do" beyond the place, the hints, the failed runs) is off, also when the URL
 * came from the mode "work". The map keeps the groups: it does not filter by them, and a photo
 * opened from it goes on in the gallery's. */
export function forMode(filter: GalleryFilter, mode: FilterMode): GalleryFilter {
	// The work is on each photo: the photos of a stack are marked, never joined (D-312).
	if (mode === 'work') return { ...filter, stacks: 'all' };
	const marks = { ...filter.marks };
	for (const mark of WORK_MARKS) marks[mark] = 'with';
	return {
		...filter,
		show: mode === 'map' ? filter.show : [...PLACE_SHOW[placeOf(filter.show)]],
		marks,
		failed_module: ANY_MODULE,
		failure: null
	};
}

const oneOf = <T extends string>(value: string | null, allowed: readonly T[], fallback: T): T =>
	allowed.includes(value as T) ? (value as T) : fallback;

/** A mark of the address: "true" of older links is "only" (D-289). */
const presenceOf = (value: string | null): Presence =>
	value === 'true' || value === 'only' ? 'only' : value === 'without' ? 'without' : 'with';

export function filterFromUrl(
	params: Pick<URLSearchParams, 'get' | 'getAll'>,
	mode: FilterMode = 'work'
): GalleryFilter {
	// Kept in a fixed order, so that equal filters give equal URLs.
	const show = SHOW_CATEGORIES.filter((category) => params.getAll('show').includes(category));
	const filter = fromUrl(params, show.length ? show : defaultFilterOf(mode).show);
	// "View" shows a stack as one photo unless the address says every photo (D-312).
	filter.stacks = params.get('stacks') === 'all' ? 'all' : defaultFilterOf(mode).stacks;
	return forMode(filter, mode);
}

function fromUrl(
	params: Pick<URLSearchParams, 'get' | 'getAll'>,
	show: GalleryFilter['show']
): GalleryFilter {
	const marks = noMarks();
	for (const mark of MARKS) marks[mark] = presenceOf(params.get(mark));
	// A module named alone: its failed runs only, as older links say.
	const module = params.get('failed_module');
	if (module && !params.get('failed')) marks.failed = 'only';
	return {
		show,
		type: oneOf(params.get('type'), ['all', 'image', 'video'] as const, defaultFilter.type),
		// Sorted and without repeats, so that equal filters give equal URLs.
		cameras: [...new Set(params.getAll('camera'))].sort(),
		album: params.get('album'),
		date_from: params.get('date_from'),
		date_to: params.get('date_to'),
		// In a fixed order, so that equal filters give equal URLs.
		orientations: ORIENTATIONS.filter((o) => params.getAll('orientation').includes(o)),
		archived: inclusionOf(params.get('archived')),
		locked_folder: inclusionOf(params.get('locked_folder')),
		marks,
		failed_module: (marks.failed !== 'with' && module) || ANY_MODULE,
		failure: marks.failed !== 'with' && module ? params.get('failure') : null,
		order: oneOf(params.get('order'), ['newest', 'oldest'] as const, defaultFilter.order),
		stacks: oneOf(params.get('stacks'), ['one', 'all'] as const, 'all')
	};
}

/** Every photo, whatever its review status, whose latest run of the module failed so. */
export const failedFilter = (module: string, failure: string | null = null): GalleryFilter => ({
	...defaultFilter,
	show: [...SHOW_CATEGORIES],
	archived: 'with',
	marks: { ...defaultFilter.marks, failed: 'only' },
	failed_module: module,
	failure
});

export type FilterQuery = `?${string}`;

/** Gallery URL query that opens the timeline at this photo, like Immich's `?at=`. */
export const atPhoto = (query: FilterQuery, id: string): FilterQuery =>
	`${query}${query.length > 1 ? '&' : ''}at=${encodeURIComponent(id)}`;

/** URL query for the page: the same as the API query (`show` is always explicit). */
/** The address of the gallery with this filter. Of the stacks it says only what differs from the
 * mode: "every photo" in "view" (the core is asked `stacks=one` for the opposite). */
export function filterToUrl(filter: GalleryFilter, mode: FilterMode = 'work'): FilterQuery {
	const params = filterParams(filter);
	params.delete('stacks');
	if (mode === 'view' && filter.stacks === 'all') params.set('stacks', 'all');
	return `?${params}`;
}

/** The gallery at a photo with the whole library shown ("Show in the timeline", like Immich): the
 * archive and the locked folder taken in when the photo is there. */
export function timelineAt(
	id: string,
	place: { archived?: boolean; locked?: boolean } = {}
): FilterQuery {
	const filter: GalleryFilter = {
		...viewFilter,
		archived: place.archived ? 'with' : 'off',
		locked_folder: place.locked ? 'with' : 'off'
	};
	return atPhoto(filterToUrl(filter), id);
}

/** How many filters differ from the default ones: the count on the filter button of a phone. */
export function activeFilters(filter: GalleryFilter, mode: FilterMode = 'work'): number {
	const defaults = defaultFilterOf(mode);
	const fields = ['type', 'album', 'archived', 'locked_folder'] as const;
	const changed = fields.filter((field) => filter[field] !== defaults[field]).length;
	const marks = MARKS.filter((mark) => filter.marks[mark] !== defaults.marks[mark]).length;
	const shown = filter.show.join() !== defaults.show.join() ? 1 : 0;
	const cameras = filter.cameras.length ? 1 : 0;
	const orientations = filter.orientations.length ? 1 : 0;
	const period = filter.date_from || filter.date_to ? 1 : 0;
	const stacks = filter.stacks !== defaults.stacks ? 1 : 0;
	return changed + marks + shown + cameras + orientations + period + stacks;
}
