// SPDX-License-Identifier: AGPL-3.0-or-later
// The Tracks page (D-329): devices, their files and days, sorted and grouped by month.

import type { TrackDay, TrackDevice, TrackFile } from '#lib/api.js';

export type FileOrder = 'new' | 'old' | 'loaded' | 'name';

export const FILE_ORDERS: FileOrder[] = ['new', 'old', 'loaded', 'name'];

/** The devices, the one with the latest point first; one without points last. */
export function sortDevices(devices: TrackDevice[]): TrackDevice[] {
	return [...devices].sort(
		(a, b) => (b.end_at ?? '').localeCompare(a.end_at ?? '') || a.name.localeCompare(b.name)
	);
}

/** The files in the order chosen, those whose name has the words typed. */
export function sortFiles(files: TrackFile[], order: FileOrder, query = ''): TrackFile[] {
	const words = query.toLocaleLowerCase().split(/\s+/).filter(Boolean);
	const found = files.filter((f) => {
		const name = f.name.toLocaleLowerCase();
		return words.every((w) => name.includes(w));
	});
	const by: Record<FileOrder, (a: TrackFile, b: TrackFile) => number> = {
		new: (a, b) => (b.start_at ?? '').localeCompare(a.start_at ?? ''),
		old: (a, b) => (a.start_at ?? '\uffff').localeCompare(b.start_at ?? '\uffff'),
		loaded: (a, b) => b.created_at.localeCompare(a.created_at),
		name: (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })
	};
	return found.sort((a, b) => by[order](a, b) || b.created_at.localeCompare(a.created_at));
}

/** YYYY-MM of a date or a moment (as written: the local date of a day, the UTC of a file). */
export function monthOf(when: string | null): string | null {
	return when ? when.slice(0, 7) : null;
}

export interface Month<T> {
	/** YYYY-MM, or null: no date. */
	month: string | null;
	items: T[];
}

/** The items in their order, cut where the month changes. */
export function byMonth<T>(items: T[], month: (item: T) => string | null): Month<T>[] {
	const found: Month<T>[] = [];
	for (const item of items) {
		const key = month(item);
		const last = found.at(-1);
		if (last && last.month === key) last.items.push(item);
		else found.push({ month: key, items: [item] });
	}
	return found;
}

/** The days between two dates (both in), or all; only those with photos to place if asked. */
export function daysShown(
	days: TrackDay[],
	span: { from: string; to: string } | null,
	unlocatedOnly: boolean
): TrackDay[] {
	return days.filter(
		(d) =>
			(!span || (d.day >= span.from && d.day <= span.to)) && (!unlocatedOnly || d.unlocated > 0)
	);
}
