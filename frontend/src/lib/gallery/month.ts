// SPDX-License-Identifier: AGPL-3.0-or-later
import { getLocale } from '#lib/paraglide/runtime.js';

// A formatter is slow to make, and a month of the gallery asks for one for each of its days: one
// of each kind is kept per language.
const formatters = new Map<string, Intl.DateTimeFormat>();
function formatter(kind: string, options: Intl.DateTimeFormatOptions): Intl.DateTimeFormat {
	const key = `${getLocale()} ${kind}`;
	let made = formatters.get(key);
	if (!made) {
		made = new Intl.DateTimeFormat(getLocale(), options);
		formatters.set(key, made);
	}
	return made;
}

/** "August 2019", "Август 2019 г.": only the first letter is raised (not "2019 Г."). */
export function monthTitle(month: string): string {
	const text = formatter('month', { month: 'long', year: 'numeric' }).format(
		new Date(`${month}-01T00:00:00`)
	);
	return text.charAt(0).toLocaleUpperCase(getLocale()) + text.slice(1);
}

/** When a photo was taken, by the camera clock: "Sun, 12 May 2024, 14:37". The time has no zone
 * (D-045), so it is read and shown as local time, unchanged. */
export function takenTitle(localTakenAt: string): string {
	return formatter('taken', {
		weekday: 'short',
		day: 'numeric',
		month: 'long',
		year: 'numeric',
		hour: '2-digit',
		minute: '2-digit'
	}).format(new Date(localTakenAt.replace(/Z|[+-]\d\d:\d\d$/, '')));
}

/** "Sun, 12 May 2024": the heading of a day inside its month, with the year always (the month's
 * heading has scrolled away when a day of another year is on screen). */
export function dayTitle(day: string): string {
	const text = formatter('day', {
		weekday: 'short',
		day: 'numeric',
		month: 'long',
		year: 'numeric'
	}).format(new Date(`${day}T00:00:00`));
	return text.charAt(0).toLocaleUpperCase(getLocale()) + text.slice(1);
}

/** The photos of a month by the day they were taken (camera clock), in the order given. */
export function byDay<T extends { local_taken_at: string }>(
	items: T[]
): { day: string; items: T[] }[] {
	const days: { day: string; items: T[] }[] = [];
	for (const item of items) {
		const day = item.local_taken_at.slice(0, 10);
		if (days.at(-1)?.day !== day) days.push({ day, items: [] });
		days.at(-1)!.items.push(item);
	}
	return days;
}

// The sizes the layout of a month is made of, px; keep in sync with the CSS of MonthSection.
export const GAP = 4;
/** The heading of a day with the space under it. */
export const DAY_HEAD = 32;
/** Between the days of a month. */
export const DAY_GAP = 12;

/** Below this width (a phone) the size of the tiles is a number of columns. */
export const NARROW = 600;

/** The shape of a tile: square, or 4:3 (wider than tall). */
export type TileShape = 'square' | '4:3';

/** How the gallery shows its photos (D-301): a step of size, 0 (smallest) to 4, and a shape. */
export interface TileView {
	size: number;
	shape: TileShape;
}

export const DEFAULT_VIEW: TileView = { size: 3, shape: 'square' };

/** The width a tile aims at for each step of size on a wide screen, px: the tiles grow from it
 * to fill the row. Step 3 is the size of the tiles before the steps (160 px). */
export const TILE_SIZES = [80, 112, 136, 160, 216] as const;
/** The columns of each step of size on a phone: three at step 3, as before the steps. */
const NARROW_COLUMNS = [6, 5, 4, 3, 2] as const;

export interface Grid {
	columns: number;
	/** The width of a tile, px (not whole: the tiles fill the row). */
	tile: number;
	/** The height of a tile, px. */
	height: number;
}

/** The grid of a gallery this wide. */
export function gridFor(width: number, view: TileView = DEFAULT_VIEW): Grid {
	const step = Math.min(TILE_SIZES.length - 1, Math.max(0, Math.round(view.size)));
	const target = TILE_SIZES[step];
	const columns =
		width > 0 && width < NARROW
			? NARROW_COLUMNS[step]
			: Math.max(1, Math.floor((width + GAP) / (target + GAP)));
	const tile = width > 0 ? (width - GAP * (columns - 1)) / columns : target;
	return { columns, tile, height: view.shape === '4:3' ? (tile * 3) / 4 : tile };
}

/** Height of a month before its photos are loaded: each day starts a new row under its
 * heading. `days`: the photos of each of its days. */
export function monthHeight(days: number[], width: number, view: TileView = DEFAULT_VIEW): number {
	const { columns, height } = gridFor(width, view);
	const grids = days.map((count) => Math.ceil(count / columns) * (height + GAP) - GAP);
	return grids.reduce((sum, grid) => sum + DAY_HEAD + grid, 0) + DAY_GAP * (days.length - 1);
}
