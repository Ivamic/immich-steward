// SPDX-License-Identifier: AGPL-3.0-or-later
// The way back from a photo opened on a page of the groups that is no group of its own (turned
// photos, the trash, the candidates), or from a case of the checks: the photo page takes it in `from`, so that "Back" and Esc
// lead there and not to the gallery. Only these pages are known: a link cannot send the user
// anywhere else.

/** The page a photo was opened from, as the `from` parameter of its address. */
export type BackTo =
	| 'turned'
	| 'turned:1'
	| 'turned:2'
	| 'turned:3'
	| 'turned:kept'
	| 'trash'
	| 'candidates'
	| 'candidates:scattered'
	| `checks:${string}`;

const PAGES = {
	turned: '/groups/turned',
	'turned:1': '/groups/turned?turn=1',
	'turned:2': '/groups/turned?turn=2',
	'turned:3': '/groups/turned?turn=3',
	'turned:kept': '/groups/turned?view=kept',
	trash: '/groups?view=trash',
	candidates: '/groups/candidates',
	'candidates:scattered': '/groups/candidates?tab=scattered'
} as const;

const CASE = /^checks:([0-9a-f-]{36})$/;

/** The path to go back to (for `resolve`), or null when `from` names no known page. */
export function backPath(
	from: string | null
): (typeof PAGES)[keyof typeof PAGES] | `/checks?case=${string}` | null {
	if (from === null) return null;
	const found = CASE.exec(from);
	if (found) return `/checks?case=${found[1]}`;
	return Object.hasOwn(PAGES, from) ? PAGES[from as keyof typeof PAGES] : null;
}

/** The query of a photo opened from `from`. */
export const fromQuery = (from: BackTo): `?from=${string}` => `?from=${encodeURIComponent(from)}`;
