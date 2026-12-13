// SPDX-License-Identifier: AGPL-3.0-or-later
// The user's word on the date of a photo (D-320), as the card and the tiles say it; and the date
// set right (D-335), typed as exactly as it is known.
import type { DateMark } from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';

const TEXT: Record<DateMark, () => string> = {
	wrong: m.date_mark_is_wrong,
	exact: m.date_mark_is_exact,
	hour: m.date_mark_is_hour,
	day: m.date_mark_is_day,
	month: m.date_mark_is_month,
	year: m.date_mark_is_year
};

/** "date wrong", "date to the month"; '' without a mark. */
export const dateMarkText = (mark: DateMark | null | undefined): string =>
	mark ? TEXT[mark]() : '';

/** How exactly a date set right is known. */
export type FixedMark = Exclude<DateMark, 'wrong'>;

/** The field a date set right is typed in, by how exact it is. */
export const FIELD: Record<FixedMark, { type: string; length: number }> = {
	exact: { type: 'datetime-local', length: 19 },
	hour: { type: 'datetime-local', length: 16 },
	day: { type: 'date', length: 10 },
	month: { type: 'month', length: 7 },
	year: { type: 'number', length: 4 }
};

/** The date (YYYY-MM-DDTHH:MM:SS) as its field shows it. */
export const fieldValue = (at: string, mark: FixedMark) => at.slice(0, FIELD[mark].length);

/** The date with what was typed in its field: the rest kept (a year typed keeps the day). */
export function withTyped(at: string, typed: string): string | null {
	if (!/^\d{4}(-\d\d(-\d\d(T\d\d:\d\d(:\d\d)?)?)?)?$/.test(typed)) return null;
	const whole = typed.length === 16 ? `${typed}:00` : typed;
	return whole + at.slice(whole.length);
}

/** The date of the field to send for a mark: as exact as it is known. */
export const sentAt = (at: string, mark: FixedMark): string =>
	mark === 'hour' ? `${at.slice(0, 13)}:00:00` : at;
