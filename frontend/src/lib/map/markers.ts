// SPDX-License-Identifier: AGPL-3.0-or-later
// HTML markers over the map: module suggestions (shape × color × number) and pins (the picked
// point, the location in Immich). Styles: `.st-marker`, `.st-pin` (styles/components/map.css).

/** A photo shown as a point on the map; `chosen` marks it, `apart` tells it from the others. */
export interface MapDot {
	id: string;
	lat: number;
	lon: number;
	chosen: boolean;
	apart?: boolean;
	/** Its own color (the group in a folder); not on the circles that join several dots. */
	color?: string;
	/** Its location was set here, not by the camera (the Day): a dark ring around it. */
	placed?: boolean;
	/** Set on the map and not confirmed yet (the Day): hollow, in its color. */
	draft?: boolean;
	/** Of another day (the Day: the evening before, the morning after): small and pale. */
	faded?: boolean;
}

/** The way of a camera through a day (the Day, D-319): a line through its located photos. */
export interface MapWay {
	id: string;
	/** As `rgb()`: map layers take no CSS variables. */
	color: string;
	/** `draft`: set on the map and not confirmed yet; the line to and from it is dashed.
	 * `overlap`: of another day; the line to and from it is pale. */
	points: WayPoint[];
	/** A GPS track (D-329): a thinner line, under the ways of the photos. */
	track?: boolean;
	/** The way of cameras that were together (D-337): wide and pale, under the others. */
	shared?: boolean;
}

export interface WayPoint {
	lat: number;
	lon: number;
	draft?: boolean;
	overlap?: boolean;
}

/** A way cut into runs drawn alike: dashed where a point at either end is a draft, pale where
 * one is of another day. */
export function wayRuns(
	points: WayPoint[]
): { draft: boolean; overlap: boolean; points: WayPoint[] }[] {
	const runs: { draft: boolean; overlap: boolean; points: WayPoint[] }[] = [];
	for (let i = 1; i < points.length; i++) {
		const [a, b] = [points[i - 1], points[i]];
		const draft = Boolean(a.draft || b.draft);
		const overlap = Boolean(a.overlap || b.overlap);
		const last = runs.at(-1);
		if (last && last.draft === draft && last.overlap === overlap) last.points.push(b);
		else runs.push({ draft, overlap, points: [a, b] });
	}
	return runs;
}

/** A point offered for a photo without a location (the Day): a ring in the color of its camera. */
export interface MapRing {
	id: string;
	lat: number;
	lon: number;
	color: string;
	chosen: boolean;
}

/** One of the places compared (the checks, D-361): a circle with its letter. */
export interface MapPlace {
	lat: number;
	lon: number;
	letter: string;
	label: string;
	/** CSS colors: of the circle and of the letter. */
	color: string;
	on: string;
}

/** A street-level image on the map (D-244): its point, which way it looks, the one picked. */
export interface StreetMark {
	/** "source:id". */
	key: string;
	lat: number;
	lon: number;
	/** Degrees clockwise from north; null: unknown. */
	heading: number | null;
	/** A 360-degree panorama: a ring, no sector. */
	pano: boolean;
	active: boolean;
	/** Compared with the photo: 2 the very same scene, 1 maybe, 0 not (or not compared). */
	match?: 0 | 1 | 2;
	/** Compared and no match, while others matched: drawn faint. */
	faded?: boolean;
}

/** Photos gathered on the server into a cell of the map (the page "Map", D-207). */
export interface MapCell {
	lat: number;
	lon: number;
	photos: number;
	bounds: MapBounds;
	/** The photo, when it is alone. */
	asset_id: string | null;
	/** The newest photo of the cell, for its picture close up. */
	cover_id: string;
	cover_version: string | null;
	/** Where the newest photo was taken: its picture stands there, not on the average. */
	cover_lat: number;
	cover_lon: number;
}

export interface MapBounds {
	south: number;
	west: number;
	north: number;
	east: number;
}

/** What the map shows: its bounds (longitudes within -180…180), zoom and center. */
export interface MapViewState extends MapBounds {
	zoom: number;
	lat: number;
	lon: number;
}

/** Colors of the groups of a folder on the map, apart from the chosen (orange) and far (violet)
 * dots; they repeat after six. */
export const GROUP_COLORS = ['#0969da', '#1a7f37', '#9a6700', '#1b7c83', '#bf3989', '#57606a'];

// Shapes on a 28 × 28 grid. Shape tells modules apart without relying on color (FR-31).
const SHAPES: Record<string, string> = {
	circle: '<circle cx="14" cy="14" r="12"/>',
	ring: '<circle cx="14" cy="14" r="11"/>',
	square: '<rect x="2.5" y="2.5" width="23" height="23" rx="5"/>',
	diamond: '<path d="M14 0.8 27.2 14 14 27.2 0.8 14Z" stroke-linejoin="round"/>',
	triangle: '<path d="M14 1.5 27 25.5H1Z" stroke-linejoin="round"/>',
	hexagon: '<path d="M14 1 25.5 7.5v13L14 27 2.5 20.5v-13Z" stroke-linejoin="round"/>',
	pentagon: '<path d="M14 1.2 26.8 10.5 21.9 26H6.1L1.2 10.5Z" stroke-linejoin="round"/>',
	shield:
		'<path d="M3.5 2.5h21v11.5c0 6.5-5 10.5-10.5 12.5C8.5 24.5 3.5 20.5 3.5 14Z" stroke-linejoin="round"/>'
};

const shapeOf = (shape: string) => (shape in SHAPES ? shape : 'circle');

/** The marker drawing: halo (highlight), outline (selected) and the shape itself. */
export function shapeSvg(shape: string): string {
	const figure = SHAPES[shapeOf(shape)];
	const withClass = (cls: string, extra = '') =>
		figure.replace(/^<(\w+)/, `<$1 class="${cls}"${extra}`);
	return (
		'<svg viewBox="0 0 28 28" aria-hidden="true">' +
		withClass('st-marker__halo') +
		withClass('st-marker__sel', ' transform="translate(14 14) scale(1.28) translate(-14 -14)"') +
		withClass('st-marker__shape') +
		'</svg>'
	);
}

/**
 * A suggestion marker. The outer element is the one MapLibre positions (with a transform), so
 * the hover and highlight scaling is done on the inner one.
 */
export function markerElement(options: {
	shape: string;
	number: number | string;
	color: string;
	on: string;
	part: boolean;
	weak: boolean;
	label: string;
}): HTMLDivElement {
	const outer = document.createElement('div');
	outer.className = 'steward-candidate';
	const marker = document.createElement('span');
	marker.className = `st-marker st-marker--${shapeOf(options.shape)}`;
	if (options.part) marker.classList.add('st-marker--part');
	if (options.weak) {
		marker.dataset.weak = 'true';
		marker.dataset.state = 'weak';
	}
	marker.style.setProperty('--_c', options.color);
	marker.style.setProperty('--_on', options.on);
	marker.setAttribute('role', 'img');
	marker.setAttribute('aria-label', options.label);
	marker.innerHTML = shapeSvg(options.shape);
	const number = document.createElement('span');
	number.className = 'st-marker__num';
	number.textContent = String(options.number);
	marker.append(number);
	outer.append(marker);
	return outer;
}

/** The picked point (dark, green dot) or the location stored in Immich (grey). */
export function pinElement(
	variant: 'picked' | 'current',
	label: string,
	/** A picture in its head: the photo it is for (the Day). */
	picture: string | null = null
): HTMLDivElement {
	const outer = document.createElement('div');
	const pin = document.createElement('span');
	pin.className =
		(variant === 'current' ? 'st-pin st-pin--current' : 'st-pin') +
		(picture ? ' st-pin--photo' : '');
	pin.setAttribute('role', 'img');
	pin.setAttribute('aria-label', label);
	pin.innerHTML =
		'<svg viewBox="0 0 28 36" aria-hidden="true">' +
		'<path class="st-pin__body" d="M14 1.5C7.1 1.5 1.5 6.9 1.5 13.6 1.5 22.5 14 34.5 14 34.5S26.5 22.5 26.5 13.6C26.5 6.9 20.9 1.5 14 1.5Z"/>' +
		'<circle class="st-pin__dot" cx="14" cy="13.5" r="4.5"/>' +
		'</svg>';
	if (picture) {
		const img = document.createElement('img');
		img.src = picture;
		img.alt = '';
		img.draggable = false;
		pin.append(img);
	}
	outer.append(pin);
	return outer;
}
