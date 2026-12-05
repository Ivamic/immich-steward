// SPDX-License-Identifier: AGPL-3.0-or-later
// The gallery rebuilt by a new filter stays where the user looked (D-288): at the photo that was
// on screen, or, when the filter left it out, at the photo taken closest to it.

/** The month to stand at: the month itself, or the one that follows it in the order of the
 * gallery (newest first: the next older one), or the last one when none follows. */
export function nearestMonth(
	months: readonly string[],
	month: string,
	oldest: boolean
): string | null {
	if (months.includes(month)) return month;
	const after = months.find((m) => (oldest ? m > month : m < month));
	return after ?? months.at(-1) ?? null;
}

/** Of the photos, the one taken closest in time ("YYYY-MM-DDTHH:MM:SS" local, as the gallery). */
export function nearestPhoto<T extends { local_taken_at: string }>(
	photos: readonly T[],
	taken: string
): T | null {
	const at = Date.parse(taken);
	let best: T | null = null;
	let bestOff = Infinity;
	for (const photo of photos) {
		const off = Math.abs(Date.parse(photo.local_taken_at) - at);
		if (off < bestOff) [best, bestOff] = [photo, off];
	}
	return best;
}
