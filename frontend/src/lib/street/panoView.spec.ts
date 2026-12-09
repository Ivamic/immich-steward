// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { renderView, toView, viewLines, viewOf, type PanoView } from './panoView.js';

const level: PanoView = { yaw: 0, pitch: 0, hfov: 90, vfov: 90 };

describe('toView', () => {
	it('puts the direction the view looks at in its middle', () => {
		expect(toView(0.5, 0.5, level)).toEqual([0.5, 0.5]);
		const right = toView(0.75, 0.5, { ...level, yaw: 90 })!;
		expect(right[0]).toBeCloseTo(0.5);
		expect(right[1]).toBeCloseTo(0.5);
	});

	it('goes across the seam of the panorama', () => {
		// 170 degrees right of the middle is 20 degrees left of a view at -170, over the seam.
		const near = toView(0.5 + 170 / 360, 0.5, { ...level, yaw: -170 })!;
		expect(near[0]).toBeCloseTo(0.5 - Math.tan((20 * Math.PI) / 180) / 2);
	});

	it('leaves out what is behind or beside the view', () => {
		expect(toView(0, 0.5, level)).toBeNull();
		expect(toView(0.5 + 60 / 360, 0.5, level)).toBeNull();
	});

	it('takes the pitch: up in the panorama is the middle of a view tilted up', () => {
		const up = toView(0.5, 0.5 - 20 / 180, { ...level, pitch: 20 })!;
		expect(up[0]).toBeCloseTo(0.5);
		expect(up[1]).toBeCloseTo(0.5);
	});

	it('maps the edge of the view to the edge of its width', () => {
		const edge = toView(0.5 + 45 / 360 - 1e-9, 0.5, level)!;
		expect(edge[0]).toBeCloseTo(1);
	});
});

describe('viewOf', () => {
	it('looks where the worker says, as wide as the photo, tilted by the points', () => {
		// The points: the middle of the photo is 30 degrees right of the middle of the
		// panorama and 10 degrees up.
		const lines: [number, number, number, number][] = [
			[0.5, 0.5, 0.5 + 30 / 360, 0.5 - 10 / 180],
			[0.5, 0.5, 0.5 + 30 / 360, 0.5 - 10 / 180]
		];
		const view = viewOf({ offset: 30, fov: 60, lines }, 4 / 3)!;
		expect(view.yaw).toBe(30);
		expect(view.pitch).toBeCloseTo(10);
		expect(view.hfov).toBe(60);
		expect(view.vfov).toBeLessThan(60);
	});

	it('takes the way from the points when the worker told none, and the usual width', () => {
		const lines: [number, number, number, number][] = [[0.5, 0.5, 0.5 - 40 / 360, 0.5]];
		const view = viewOf({ offset: null, lines }, 1)!;
		expect(view.yaw).toBeCloseTo(-40);
		expect(view.hfov).toBe(65);
	});

	it('tells nothing without lines', () => {
		expect(viewOf({ offset: 10, fov: 60, lines: [] }, 1)).toBeNull();
	});
});

describe('viewLines', () => {
	it('moves the panorama end into the view and leaves out the rest', () => {
		const lines: [number, number, number, number][] = [
			[0.2, 0.3, 0.5, 0.5],
			[0.9, 0.9, 0.0, 0.5]
		];
		expect(viewLines(lines, level)).toEqual([[0.2, 0.3, 0.5, 0.5]]);
	});
});

describe('renderView', () => {
	it('draws the part of the panorama the view looks at', () => {
		// A panorama: left half black, right half white; a view to the right sees white.
		const width = 8;
		const height = 4;
		const data = new Uint8ClampedArray(width * height * 4);
		for (let y = 0; y < height; y++)
			for (let x = 0; x < width; x++) {
				const o = (y * width + x) * 4;
				const value = x >= width / 2 ? 255 : 0;
				data.set([value, value, value, 255], o);
			}
		const pixels = renderView(
			{ data, width, height },
			{ ...level, yaw: 90, hfov: 40, vfov: 40 },
			4,
			4
		);
		expect(pixels.length).toBe(4 * 4 * 4);
		expect(pixels[(1 * 4 + 1) * 4]).toBe(255);
		expect(pixels[3]).toBe(255);
	});
});

describe('the picture and the lines', () => {
	it('agree: a place of the panorama is drawn where its line ends', () => {
		// Each column of the panorama carries its own value; the view drawn at the end of a line
		// shows the value of the column the line came from.
		const width = 256;
		const height = 128;
		const data = new Uint8ClampedArray(width * height * 4);
		for (let y = 0; y < height; y++)
			for (let x = 0; x < width; x++) data.set([x, 0, 0, 255], (y * width + x) * 4);
		const view: PanoView = { yaw: 25, pitch: 10, hfov: 60, vfov: 45 };
		const size = 200;
		const pixels = renderView({ data, width, height }, view, size, size);
		for (const column of [130, 146, 160]) {
			const at = toView((column + 0.5) / width, 0.4, view)!;
			const i = Math.min(size - 1, Math.floor(at[0] * size));
			const j = Math.min(size - 1, Math.floor(at[1] * size));
			expect(Math.abs(pixels[(j * size + i) * 4] - column)).toBeLessThanOrEqual(1);
		}
	});
});
