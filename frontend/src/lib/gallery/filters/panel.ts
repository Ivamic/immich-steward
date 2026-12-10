// SPDX-License-Identifier: AGPL-3.0-or-later
// The filter panel of the gallery (D-272, D-289): its sections, the filters in each, how many
// are on, the chips of the filters on and the search of a filter. The panel draws what is here.
import {
	ANY_MODULE,
	NO_ALBUM,
	SHOW_CATEGORIES,
	type GalleryFilter,
	type Inclusion,
	type Mark,
	type Orientation,
	type Presence,
	type ShowCategory
} from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';
import { matches } from '#lib/search.js';
import { moduleName, failureReason } from '#lib/suggestions/format.js';
import type { IconName } from '#lib/ui/icons.js';
import {
	defaultFilterOf,
	PLACE_SHOW,
	placeOf,
	WORK_MARKS,
	type FilterMode,
	type Place
} from '../filter.js';

export type SectionId = 'sets' | 'todo' | 'hints' | 'content' | 'which' | 'place' | 'service';

/** The sections of each mode, in order: what to do and the hints are of the work (D-254); the
 * place of "view" is a mere choice, not work, so it comes after what the photos are (D-289). */
export const SECTIONS: Record<FilterMode, readonly SectionId[]> = {
	work: ['sets', 'todo', 'hints', 'content', 'which', 'service'],
	view: ['sets', 'content', 'which', 'place', 'service'],
	// The located photos alone: what is in them and which they are (the sets are of the gallery).
	map: ['content', 'which', 'service']
};

export const SECTION_ICON: Record<SectionId, IconName> = {
	sets: 'bookmark',
	todo: 'list-todo',
	hints: 'sparkles',
	content: 'scan-search',
	which: 'images',
	place: 'map-pin',
	service: 'wrench'
};

export const sectionTitle = (section: SectionId): string =>
	({
		sets: m.filter_section_sets,
		todo: m.filter_section_todo,
		hints: m.filter_section_hints,
		content: m.filter_section_content,
		which: m.filter_section_which,
		place: m.filter_section_place,
		service: m.filter_section_service
	})[section]();

/** What the hints are measured by, as the core says (`FilterOptions`). */
export interface PanelContext {
	nearbyMinutes: number;
	/** The key may read the Immich stacks: else the filter of the stacks says what it lacks. */
	stacksReadable?: boolean;
}

/** A filter of the panel: a mark, the archive or the locked folder ("without / with / only"), a
 * group of "what to do", or a choice of "which photos". */
export type Entry =
	| { kind: 'mark'; key: Mark; section: SectionId; color?: string }
	| { kind: 'inclusion'; key: 'archived' | 'locked_folder'; section: SectionId }
	| { kind: 'show'; key: ShowCategory; section: SectionId }
	| { kind: 'which'; key: 'orientation' | 'camera' | 'album' | 'period'; section: SectionId }
	| { kind: 'place'; key: 'place'; section: SectionId };

export const ENTRIES: readonly Entry[] = [
	...SHOW_CATEGORIES.map((key): Entry => ({ kind: 'show', key, section: 'todo' })),
	{ kind: 'mark', key: 'hinted', section: 'hints' },
	{ kind: 'mark', key: 'geoclip_confident', section: 'hints', color: 'var(--module-2)' },
	{ kind: 'mark', key: 'similar_confident', section: 'hints', color: 'var(--module-3)' },
	{ kind: 'mark', key: 'details_confirmed', section: 'hints', color: 'var(--module-5)' },
	{ kind: 'mark', key: 'nearby', section: 'hints', color: 'var(--module-1)' },
	{ kind: 'mark', key: 'people', section: 'content' },
	{ kind: 'mark', key: 'animals', section: 'content' },
	{ kind: 'mark', key: 'vehicles', section: 'content' },
	{ kind: 'mark', key: 'little_background', section: 'content' },
	{ kind: 'which', key: 'orientation', section: 'which' },
	{ kind: 'which', key: 'camera', section: 'which' },
	{ kind: 'which', key: 'album', section: 'which' },
	{ kind: 'which', key: 'period', section: 'which' },
	{ kind: 'mark', key: 'stacked', section: 'which' },
	{ kind: 'mark', key: 'spherical', section: 'which' },
	{ kind: 'mark', key: 'live', section: 'which' },
	{ kind: 'mark', key: 'date_marked', section: 'which' },
	{ kind: 'mark', key: 'place_marked', section: 'which' },
	{ kind: 'place', key: 'place', section: 'place' },
	{ kind: 'inclusion', key: 'archived', section: 'service' },
	{ kind: 'inclusion', key: 'locked_folder', section: 'service' },
	{ kind: 'mark', key: 'failed', section: 'service' }
];

/** Whether the mode offers the filter: the hints, the little background and the failed runs are
 * of the work. */
export const offered = (entry: Entry, mode: FilterMode): boolean =>
	SECTIONS[mode].includes(entry.section) &&
	!(mode !== 'work' && entry.kind === 'mark' && WORK_MARKS.includes(entry.key));

const SHOW_LABEL: Record<ShowCategory, () => string> = {
	todo: m.filter_view_todo,
	with: m.filter_view_with,
	skipped: m.filter_view_skipped,
	not_applicable: m.filter_view_not_applicable
};
const SHOW_HINT: Record<ShowCategory, () => string> = {
	todo: m.filter_view_todo_hint,
	with: m.filter_view_with_hint,
	skipped: m.filter_view_skipped_hint,
	not_applicable: m.filter_view_not_applicable_hint
};
const MARK_LABEL: Record<Mark, () => string> = {
	hinted: m.filter_hinted,
	geoclip_confident: m.filter_geoclip_confident,
	similar_confident: m.filter_similar_confident,
	details_confirmed: m.filter_details_confirmed,
	nearby: m.filter_nearby,
	people: m.filter_people,
	animals: m.filter_animals,
	vehicles: m.filter_vehicles,
	little_background: m.filter_little_background,
	stacked: m.filter_stacked,
	spherical: m.filter_spherical,
	live: m.filter_live,
	date_marked: m.filter_date_marked,
	place_marked: m.filter_place_marked,
	failed: m.filter_failed
};

const PLACE_LABEL: Record<Place, () => string> = {
	all: m.filter_place_all,
	with: m.filter_place_with,
	without: m.filter_place_without
};
export const placeLabel = (place: Place): string => PLACE_LABEL[place]();

export function entryLabel(entry: Entry): string {
	switch (entry.kind) {
		case 'place':
			return m.filter_section_place();
		case 'show':
			return SHOW_LABEL[entry.key]();
		case 'mark':
			return MARK_LABEL[entry.key]();
		case 'inclusion':
			return entry.key === 'archived' ? m.filter_archived() : m.filter_locked_folder();
		case 'which':
			return {
				orientation: m.filter_orientation,
				camera: m.filter_camera,
				album: m.filter_album,
				period: m.filter_period
			}[entry.key]();
	}
}

/** "What it is" of the filter, shown on hover and searched in. */
export function entryHint(entry: Entry, context: PanelContext): string {
	switch (entry.kind) {
		case 'place':
			return m.filter_place_hint();
		case 'show':
			return SHOW_HINT[entry.key]();
		case 'inclusion':
			return entry.key === 'archived' ? m.filter_archived_hint() : m.filter_locked_folder_hint();
		case 'which':
			return entry.key === 'orientation' ? m.filter_orientation_hint() : '';
		case 'mark':
			return {
				hinted: m.filter_hinted_hint,
				geoclip_confident: m.filter_geoclip_confident_hint,
				similar_confident: m.filter_similar_confident_hint,
				details_confirmed: m.filter_details_confirmed_hint,
				nearby: () => m.filter_nearby_hint({ minutes: context.nearbyMinutes }),
				people: m.filter_people_hint,
				animals: m.filter_animals_hint,
				vehicles: m.filter_vehicles_hint,
				little_background: m.filter_little_background_hint,
				// Why it finds nothing without the permission: the mark beside it says.
				stacked: m.filter_stacked_hint,
				spherical: m.filter_spherical_hint,
				live: m.filter_live_hint,
				date_marked: m.filter_date_marked_hint,
				place_marked: m.filter_place_marked_hint,
				failed: m.filter_failed_hint
			}[entry.key]();
	}
}

/** The three states of a filter of "without / with / only": the archive and the locked folder
 * are left out by default ("off" is "without"). */
export const inclusionPresence = (value: Inclusion): Presence =>
	value === 'off' ? 'without' : value;
export const presenceInclusion = (value: Presence): Inclusion =>
	value === 'without' ? 'off' : value;

export const presenceWord = (value: Presence): string =>
	value === 'without'
		? m.filter_without()
		: value === 'with'
			? m.filter_with()
			: m.filter_only_short();

/** Whether the filter is on: differs from the default of the mode. */
export function isOn(entry: Entry, filter: GalleryFilter, mode: FilterMode): boolean {
	const defaults = defaultFilterOf(mode);
	switch (entry.kind) {
		case 'show':
		case 'place':
			return filter.show.join() !== defaults.show.join();
		case 'mark':
			return filter.marks[entry.key] !== defaults.marks[entry.key];
		case 'inclusion':
			return filter[entry.key] !== defaults[entry.key];
		case 'which':
			return {
				orientation: filter.orientations.length > 0,
				camera: filter.cameras.length > 0,
				album: filter.album !== null,
				period: Boolean(filter.date_from || filter.date_to)
			}[entry.key];
	}
}

/** In "view", a stack shown by all its photos rather than as one (D-312): the check box "Stack as
 * one photo" under the filter of the Immich stacks, off. "Work" never joins a stack. */
export const stacksApart = (filter: GalleryFilter, mode: FilterMode): boolean =>
	filter.stacks !== defaultFilterOf(mode).stacks;

/** How many filters of the section are on ("what to do" counts once). */
export function sectionCount(section: SectionId, filter: GalleryFilter, mode: FilterMode): number {
	const entries = ENTRIES.filter((e) => e.section === section && offered(e, mode));
	const on = entries.filter((e) => e.kind !== 'show' && isOn(e, filter, mode)).length;
	const shown =
		entries.some((e) => e.kind === 'show') &&
		filter.show.join() !== defaultFilterOf(mode).show.join();
	const apart = section === 'which' && stacksApart(filter, mode);
	return on + (shown ? 1 : 0) + (apart ? 1 : 0);
}

/** The filter with the filters of the section back to the defaults of the mode (like a reset of
 * one section in an editing app, while the others stay). */
export function resetSection(
	section: SectionId,
	filter: GalleryFilter,
	mode: FilterMode
): GalleryFilter {
	const defaults = defaultFilterOf(mode);
	let next = filter;
	for (const entry of ENTRIES) {
		if (entry.section !== section || !offered(entry, mode)) continue;
		if (entry.kind === 'show' || entry.kind === 'place')
			next = { ...next, show: [...defaults.show] };
		else if (entry.kind === 'mark') next = setPresence(next, entry, defaults.marks[entry.key]);
		else if (entry.kind === 'inclusion') next = { ...next, [entry.key]: defaults[entry.key] };
		else if (entry.key === 'orientation') next = { ...next, orientations: [] };
		else if (entry.key === 'camera') next = { ...next, cameras: [] };
		else if (entry.key === 'album') next = { ...next, album: null };
		else next = { ...next, date_from: null, date_to: null };
	}
	if (section === 'which') next = { ...next, stacks: defaults.stacks };
	return next;
}

/** The filter of "view" showing the photos of the place. */
export const setPlace = (filter: GalleryFilter, place: Place): GalleryFilter => ({
	...filter,
	show: [...PLACE_SHOW[place]]
});

/** The groups of "what to do" with one turned over; the last one chosen stays. */
export function toggleShow(filter: GalleryFilter, category: ShowCategory): GalleryFilter {
	const chosen = filter.show.includes(category)
		? filter.show.filter((c) => c !== category)
		: [...filter.show, category];
	if (!chosen.length) return filter;
	return { ...filter, show: SHOW_CATEGORIES.filter((c) => chosen.includes(c)) };
}

export function setPresence(filter: GalleryFilter, entry: Entry, value: Presence): GalleryFilter {
	if (entry.kind === 'inclusion') return { ...filter, [entry.key]: presenceInclusion(value) };
	if (entry.kind !== 'mark') return filter;
	const next = { ...filter, marks: { ...filter.marks, [entry.key]: value } };
	// "With" the failed runs is no filter: the module and the reason go with it.
	return entry.key === 'failed' && value === 'with'
		? { ...next, failed_module: ANY_MODULE, failure: null }
		: next;
}

/** A filter that is on, as a chip over the gallery: what it is and how to take it away. */
export interface Chip {
	id: string;
	label: string;
	clear: (filter: GalleryFilter) => GalleryFilter;
}

/** What the chips name that the panel does not know: cameras, albums, the period. */
export interface ChipNames {
	camera: (value: string) => string;
	album: (id: string) => string;
	period: string;
}

const ORIENTATION_LABEL: Record<Orientation, () => string> = {
	landscape: m.filter_orientation_landscape,
	portrait: m.filter_orientation_portrait,
	square: m.filter_orientation_square
};
export const orientationLabel = (o: Orientation): string => ORIENTATION_LABEL[o]();

export function chips(filter: GalleryFilter, mode: FilterMode, names: ChipNames): Chip[] {
	const defaults = defaultFilterOf(mode);
	const result: Chip[] = [];
	if (mode === 'work' && filter.show.join() !== defaults.show.join()) {
		result.push({
			id: 'show',
			label: filter.show.map((c) => SHOW_LABEL[c]()).join(' + '),
			clear: (f) => ({ ...f, show: [...defaults.show] })
		});
	}
	if (filter.type !== 'all') {
		result.push({
			id: 'type',
			label: filter.type === 'image' ? m.filter_type_image() : m.filter_type_video(),
			clear: (f) => ({ ...f, type: 'all' })
		});
	}
	for (const entry of ENTRIES) {
		if (!offered(entry, mode) || entry.kind === 'show' || !isOn(entry, filter, mode)) continue;
		if (entry.kind === 'mark') {
			const value = presenceWord(filter.marks[entry.key]);
			let name = entryLabel(entry);
			if (entry.key === 'failed' && filter.failed_module !== ANY_MODULE) {
				name += ` · ${moduleName(filter.failed_module)}`;
				if (filter.failure) name += ` · ${failureReason(filter.failure)}`;
			}
			result.push({
				id: entry.key,
				label: m.filter_chip({ name, value }),
				clear: (f) => setPresence(f, entry, defaults.marks[entry.key])
			});
		} else if (entry.kind === 'place') {
			result.push({
				id: 'place',
				label: placeLabel(placeOf(filter.show)),
				clear: (f) => ({ ...f, show: [...defaults.show] })
			});
		} else if (entry.kind === 'inclusion') {
			result.push({
				id: entry.key,
				label: m.filter_chip({
					name: entryLabel(entry),
					value: presenceWord(inclusionPresence(filter[entry.key]))
				}),
				clear: (f) => ({ ...f, [entry.key]: defaults[entry.key] })
			});
		} else {
			result.push(whichChip(entry.key, filter, names));
		}
	}
	if (stacksApart(filter, mode)) {
		result.push({
			id: 'stacks',
			label: m.filter_stacks_apart(),
			clear: (f) => ({ ...f, stacks: defaults.stacks })
		});
	}
	return result;
}

function whichChip(
	key: 'orientation' | 'camera' | 'album' | 'period',
	filter: GalleryFilter,
	names: ChipNames
): Chip {
	switch (key) {
		case 'orientation':
			return {
				id: key,
				label: m.filter_chip({
					name: m.filter_orientation(),
					value: filter.orientations.map(orientationLabel).join(', ')
				}),
				clear: (f) => ({ ...f, orientations: [] })
			};
		case 'camera':
			return {
				id: key,
				label:
					filter.cameras.length === 1
						? names.camera(filter.cameras[0])
						: m.filter_cameras_count({ count: filter.cameras.length }),
				clear: (f) => ({ ...f, cameras: [] })
			};
		case 'album':
			return {
				id: key,
				label: filter.album === NO_ALBUM ? m.filter_album_none() : names.album(filter.album ?? ''),
				clear: (f) => ({ ...f, album: null })
			};
		case 'period':
			return {
				id: key,
				label: names.period,
				clear: (f) => ({ ...f, date_from: null, date_to: null })
			};
	}
}

/** The filters of the mode whose name or "what it is" has every word typed (D-289). */
export function search(query: string, mode: FilterMode, context: PanelContext): Entry[] {
	if (!query.trim()) return [];
	return ENTRIES.filter(
		(entry) =>
			offered(entry, mode) &&
			(matches(entryLabel(entry), query) || matches(entryHint(entry, context), query))
	);
}

/** The hints "at least one" sums up. */
const HINTS: readonly Mark[] = [
	'geoclip_confident',
	'similar_confident',
	'details_confirmed',
	'nearby'
];

/** "At least one of the hints" and the hints under it say opposite things: no photo fits. */
export function hintsContradict(filter: GalleryFilter): boolean {
	const { marks } = filter;
	return (
		(marks.hinted === 'without' && HINTS.some((h) => marks[h] === 'only')) ||
		(marks.hinted === 'only' && HINTS.every((h) => marks[h] === 'without'))
	);
}

/** Every mark, in the order of the panel (for the tests). */
export const MARK_ENTRIES = ENTRIES.filter((e) => e.kind === 'mark').map((e) => e.key);
