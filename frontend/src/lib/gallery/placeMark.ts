// SPDX-License-Identifier: AGPL-3.0-or-later
// The user's word on how exact a location is (D-321), as the card, the tiles and the choices
// say it.
import type { PlaceMark } from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';

/** From the most exact to the roughest. */
export const PLACE_MARKS: PlaceMark[] = ['district', 'city', 'region', 'country'];

const LABEL: Record<PlaceMark, () => string> = {
	district: m.place_mark_district,
	city: m.place_mark_city,
	region: m.place_mark_region,
	country: m.place_mark_country
};

const TEXT: Record<PlaceMark, () => string> = {
	district: m.place_mark_is_district,
	city: m.place_mark_is_city,
	region: m.place_mark_is_region,
	country: m.place_mark_is_country
};

/** The name of a choice: "Exact", "To the city". */
export const placeMarkLabel = (mark: PlaceMark | null): string =>
	mark ? LABEL[mark]() : m.place_mark_exact();

/** "place to the city"; '' when exact. */
export const placeMarkText = (mark: PlaceMark | null | undefined): string =>
	mark ? TEXT[mark]() : '';
