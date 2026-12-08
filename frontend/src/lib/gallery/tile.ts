// SPDX-License-Identifier: AGPL-3.0-or-later
// What a photo tile shows besides the picture (D-299): the hints of the modules in their
// colors, strongest first, and how much of it fits the size of the tile.
import type { AssetItem } from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';

/** The hints a tile can show, in the colors and shapes the modules have on the map. */
export type HintKind = 'details' | 'similar' | 'nearby' | 'geoclip' | 'nearby-other';

export interface TileHint {
	kind: HintKind;
	label: string;
}

/** Strongest first: a place confirmed by shared details, a confidently similar photo, a photo
 * by the same camera close in time, GeoCLIP's guess, a photo by another camera close in time. */
const STRENGTH: readonly HintKind[] = ['details', 'similar', 'nearby', 'geoclip', 'nearby-other'];

/** Icons beyond this many become "+N". */
export const MAX_HINTS = 3;

/** Below this side (px) a tile shows only what matters: a thinner edge, one hint as a shape. */
export const COMPACT_BELOW = 100;

type Hinted = Pick<
	AssetItem,
	'has_location' | 'nearby' | 'geoclip_confident' | 'similar_confident' | 'details_confirmed'
>;

/** The hints of a photo without a location, strongest first. */
export function hintsOf(item: Hinted, nearbyMinutes: number): TileHint[] {
	if (item.has_location) return [];
	const found: TileHint[] = [];
	if (item.details_confirmed) found.push({ kind: 'details', label: m.asset_details_confirmed() });
	if (item.similar_confident) found.push({ kind: 'similar', label: m.asset_similar_confident() });
	if (item.nearby === 'same_camera')
		found.push({ kind: 'nearby', label: m.asset_nearby_same({ minutes: nearbyMinutes }) });
	if (item.geoclip_confident) found.push({ kind: 'geoclip', label: m.asset_geoclip_confident() });
	if (item.nearby === 'other_camera')
		found.push({
			kind: 'nearby-other',
			label: m.asset_nearby_other({ minutes: nearbyMinutes })
		});
	return found.sort((a, b) => STRENGTH.indexOf(a.kind) - STRENGTH.indexOf(b.kind));
}

/** The hints a tile of this side draws, and how many more it only counts. */
export function shownHints(
	hints: readonly TileHint[],
	side: number
): { shown: TileHint[]; more: number } {
	const room = side < COMPACT_BELOW ? 1 : hints.length > MAX_HINTS ? MAX_HINTS - 1 : MAX_HINTS;
	const shown = hints.slice(0, room);
	// A small tile counts nothing: one hint, the strongest, is all it says.
	return { shown, more: side < COMPACT_BELOW ? 0 : hints.length - shown.length };
}
