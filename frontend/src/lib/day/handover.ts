// SPDX-License-Identifier: AGPL-3.0-or-later
// Photos another page sends to the Day to be checked there (the checks, D-361). Kept for the tab,
// not in the address: there may be hundreds. Taken once, by the day they are of.
const KEY = 'steward.day-handover';

export function handOver(day: string, ids: string[]) {
	try {
		sessionStorage.setItem(KEY, JSON.stringify({ day, ids }));
	} catch {
		// Storage off: the Day opens without them checked.
	}
}

export function takeOver(day: string): string[] {
	try {
		const kept = JSON.parse(sessionStorage.getItem(KEY) ?? 'null') as {
			day: string;
			ids: string[];
		} | null;
		sessionStorage.removeItem(KEY);
		return kept?.day === day ? kept.ids : [];
	} catch {
		return [];
	}
}
