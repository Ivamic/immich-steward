// SPDX-License-Identifier: AGPL-3.0-or-later
// The month grid of the calendar of the Day: plain dates ("2024-05-14"), no time zones.

/** The month of a day: "2024-05". */
export const monthOf = (day: string) => day.slice(0, 7);

/** The month `by` months on (back, if negative). */
export function shiftMonth(month: string, by: number): string {
	const index = Number(month.slice(0, 4)) * 12 + Number(month.slice(5, 7)) - 1 + by;
	const year = Math.floor(index / 12);
	return `${String(year).padStart(4, '0')}-${String((index % 12) + 1).padStart(2, '0')}`;
}

/** The weeks of the month as days, each week from `weekStart` (1 Monday … 7 Sunday); null where
 * a week runs into the month before or after. */
export function monthGrid(month: string, weekStart: number): (string | null)[] {
	const year = Number(month.slice(0, 4));
	const index = Number(month.slice(5, 7)) - 1;
	const length = new Date(Date.UTC(year, index + 1, 0)).getUTCDate();
	// 1 Monday … 7 Sunday, as `weekStart`.
	const weekday = new Date(Date.UTC(year, index, 1)).getUTCDay() || 7;
	const before = (weekday - weekStart + 7) % 7;
	const cells: (string | null)[] = Array.from({ length: before }, () => null);
	for (let day = 1; day <= length; day++) cells.push(`${month}-${String(day).padStart(2, '0')}`);
	while (cells.length % 7) cells.push(null);
	return cells;
}

/** The first day of the week where the language is spoken: 1 Monday … 7 Sunday. */
export function firstWeekday(locale: string): number {
	try {
		const info = new Intl.Locale(locale) as Intl.Locale & {
			getWeekInfo?: () => { firstDay: number };
			weekInfo?: { firstDay: number };
		};
		return info.getWeekInfo?.().firstDay ?? info.weekInfo?.firstDay ?? 1;
	} catch {
		return 1;
	}
}
