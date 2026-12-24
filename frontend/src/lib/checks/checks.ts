// SPDX-License-Identifier: AGPL-3.0-or-later
// Places to check (D-361): what the page says of a case.
import type { CasePhoto, CheckSide, PlaceCase } from '#lib/api.js';
import { formatCoordinates } from '#lib/coords.js';
import { m } from '#lib/paraglide/messages.js';
import { formatDuration } from '#lib/suggestions/format.js';

/** The two places: their letter and their colors, the same on the map, the scale and the tiles. */
export const SIDES = [
	{ letter: m.checks_side_a, color: 'var(--module-1)', on: 'var(--module-1-on)' },
	{ letter: m.checks_side_b, color: 'var(--module-2)', on: 'var(--module-2-on)' }
] as const;

/** "City, country", as far as Immich knows it; else the coordinates. */
export function placeName(side: CheckSide): string {
	const names = [side.city ?? side.state, side.country].filter(Boolean);
	return names.length
		? names.join(', ')
		: formatCoordinates({ lat: side.latitude, lon: side.longitude });
}

/** Why the case is asked about. */
export function reason(of: PlaceCase): string {
	const time = formatDuration(of.lasted_s);
	return of.switches > 2
		? m.checks_jumps({ count: of.switches, time })
		: of.fast
			? m.checks_jump({ time })
			: m.checks_jumps({ count: of.switches, time });
}

/** The places the chosen photos can be put at: those some of them are not at. */
export function targets(photos: CasePhoto[], chosen: ReadonlySet<string>): number[] {
	const from = new Set(photos.filter((p) => chosen.has(p.item.id)).map((p) => p.side));
	return [0, 1].filter((side) => from.has(1 - side));
}
