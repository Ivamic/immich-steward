// SPDX-License-Identifier: AGPL-3.0-or-later
// A 360 degree street-level panorama (equirectangular) seen as from the photo: an ordinary view
// cut out of it towards where the photo looks, as wide as the photo, so that the two look alike
// side by side and the points both show are not spread over the whole panorama (or cut by its
// seam). The way and the width come from the worker (`offset`, `fov`); the tilt from the points.

/** Where a view looks and how wide it is, in degrees. Yaw 0 is the middle of the panorama, to
 * the right positive (as `offset` of the worker); pitch up positive. */
export interface PanoView {
	yaw: number;
	pitch: number;
	hfov: number;
	vfov: number;
}

type Line = [number, number, number, number];

/** The width of view assumed for the photo when the worker found none (as its PHOTO_FOV). */
const PHOTO_FOV = 65;
const MOST_PITCH = 45;
const rad = (degrees: number) => (degrees * Math.PI) / 180;
const deg = (radians: number) => (radians * 180) / Math.PI;

function median(values: number[]): number {
	const sorted = [...values].sort((a, b) => a - b);
	const middle = sorted.length >> 1;
	return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

/** Degrees from -180 to 180. */
const wrap = (degrees: number) => ((((degrees + 180) % 360) + 360) % 360) - 180;

/**
 * The view of a panorama as from the photo, by what the worker found: `offset` (degrees the
 * photo looks to the right of the middle of the panorama), `fov` (the width of view of the
 * photo) and the lines between the points (the photo, then the panorama, 0..1). `aspect`: the
 * width of the photo over its height. Null when the lines tell nothing.
 */
export function viewOf(
	match: { offset: number | null; fov?: number | null; lines: Line[] },
	aspect: number
): PanoView | null {
	if (!match.lines.length || !(aspect > 0)) return null;
	const hfov = Math.min(120, Math.max(20, match.fov ?? PHOTO_FOV));
	const vfov = deg(2 * Math.atan(Math.tan(rad(hfov) / 2) / aspect));
	const tx = Math.tan(rad(hfov) / 2);
	const ty = Math.tan(rad(vfov) / 2);
	// The angle of a point of the photo from its middle, and of the same point in the panorama.
	const across = (x: number) => deg(Math.atan((2 * x - 1) * tx));
	const up = (y: number) => deg(Math.atan((1 - 2 * y) * ty));
	const yaw =
		match.offset ?? median(match.lines.map(([x1, , x2]) => wrap((x2 - 0.5) * 360 - across(x1))));
	const pitch = median(match.lines.map(([, y1, , y2]) => (0.5 - y2) * 180 - up(y1)));
	return {
		yaw: wrap(yaw),
		pitch: Math.min(MOST_PITCH, Math.max(-MOST_PITCH, pitch)),
		hfov,
		vfov
	};
}

/** The direction to a place of the view (-1..1 across, -1..1 down), as longitude and latitude
 * in the panorama, in radians. */
function toPano(u: number, v: number, view: PanoView, tx: number, ty: number): [number, number] {
	const yaw = rad(view.yaw);
	const pitch = rad(view.pitch);
	const x = u * tx;
	const y = -v * ty;
	// Tilted up by the pitch, then turned right by the yaw.
	const y1 = y * Math.cos(pitch) + Math.sin(pitch);
	const z1 = -y * Math.sin(pitch) + Math.cos(pitch);
	const x2 = x * Math.cos(yaw) + z1 * Math.sin(yaw);
	const z2 = -x * Math.sin(yaw) + z1 * Math.cos(yaw);
	return [Math.atan2(x2, z2), Math.atan2(y1, Math.hypot(x2, z2))];
}

/** A place in the panorama (0..1 across and down) as a place in the view, 0..1; null when the
 * view does not show it. */
export function toView(x: number, y: number, view: PanoView): [number, number] | null {
	const lon = (x - 0.5) * 2 * Math.PI;
	const lat = (0.5 - y) * Math.PI;
	const yaw = rad(view.yaw);
	const pitch = rad(view.pitch);
	const x2 = Math.cos(lat) * Math.sin(lon);
	const y1 = Math.sin(lat);
	const z2 = Math.cos(lat) * Math.cos(lon);
	const px = x2 * Math.cos(yaw) - z2 * Math.sin(yaw);
	const z1 = x2 * Math.sin(yaw) + z2 * Math.cos(yaw);
	const py = y1 * Math.cos(pitch) - z1 * Math.sin(pitch);
	const pz = y1 * Math.sin(pitch) + z1 * Math.cos(pitch);
	if (pz <= 0) return null;
	const u = px / pz / Math.tan(rad(view.hfov) / 2);
	const v = -py / pz / Math.tan(rad(view.vfov) / 2);
	if (Math.abs(u) > 1 || Math.abs(v) > 1) return null;
	return [(u + 1) / 2, (v + 1) / 2];
}

/** The lines of the worker with their panorama end moved into the view; those it does not show
 * are left out. */
export function viewLines(lines: Line[], view: PanoView): Line[] {
	return lines.flatMap(([x1, y1, x2, y2]) => {
		const at = toView(x2, y2, view);
		return at ? [[x1, y1, at[0], at[1]] as Line] : [];
	});
}

/** The pixels of the view (RGBA, `width` × `height`) from those of the panorama, smoothed
 * between neighbouring pixels; across its seam the panorama goes on from the other side. */
export function renderView(
	pano: { data: Uint8ClampedArray; width: number; height: number },
	view: PanoView,
	width: number,
	height: number
): Uint8ClampedArray<ArrayBuffer> {
	const out = new Uint8ClampedArray(width * height * 4);
	const { data, width: pw, height: ph } = pano;
	const tx = Math.tan(rad(view.hfov) / 2);
	const ty = Math.tan(rad(view.vfov) / 2);
	for (let j = 0; j < height; j++) {
		const v = ((j + 0.5) / height) * 2 - 1;
		for (let i = 0; i < width; i++) {
			const u = ((i + 0.5) / width) * 2 - 1;
			const [lon, lat] = toPano(u, v, view, tx, ty);
			const fx = ((lon / (2 * Math.PI) + 0.5) * pw - 0.5 + pw) % pw;
			const fy = Math.min(ph - 1, Math.max(0, (0.5 - lat / Math.PI) * ph - 0.5));
			const x0 = Math.floor(fx);
			const y0 = Math.floor(fy);
			const x1 = (x0 + 1) % pw;
			const y1 = Math.min(ph - 1, y0 + 1);
			const ax = fx - x0;
			const ay = fy - y0;
			const a = (y0 * pw + x0) * 4;
			const b = (y0 * pw + x1) * 4;
			const c = (y1 * pw + x0) * 4;
			const d = (y1 * pw + x1) * 4;
			const o = (j * width + i) * 4;
			for (let k = 0; k < 3; k++) {
				const top = data[a + k] * (1 - ax) + data[b + k] * ax;
				const bottom = data[c + k] * (1 - ax) + data[d + k] * ax;
				out[o + k] = top * (1 - ay) + bottom * ay;
			}
			out[o + 3] = 255;
		}
	}
	return out;
}
