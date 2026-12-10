// SPDX-License-Identifier: AGPL-3.0-or-later
// The user's word on the date of a photo (D-320), as the card and the tiles say it.
import type { DateMark } from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';

const TEXT: Record<DateMark, () => string> = {
	wrong: m.date_mark_is_wrong,
	day: m.date_mark_is_day,
	month: m.date_mark_is_month,
	year: m.date_mark_is_year
};

/** "date wrong", "date to the month"; '' without a mark. */
export const dateMarkText = (mark: DateMark | null | undefined): string =>
	mark ? TEXT[mark]() : '';
