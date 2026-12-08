import { describe, expect, it } from 'vitest';
import { durationLabel, mediaKind } from './media.js';

const photo = { type: 'IMAGE', width: 4000, height: 3000 };

describe('mediaKind', () => {
	it('tells a video, a Live Photo and a 360° photo by their fields', () => {
		expect(mediaKind({ ...photo, type: 'VIDEO', width: 4000, height: 1000 })).toBe('video');
		expect(mediaKind({ ...photo, live: true })).toBe('live');
		expect(mediaKind({ ...photo, width: 6000, height: 3000, spherical: true })).toBe('spherical');
	});

	it('tells a panorama by its sides, wide or tall', () => {
		expect(mediaKind({ ...photo, width: 6000, height: 3000 })).toBe('panorama');
		expect(mediaKind({ ...photo, width: 1000, height: 2500 })).toBe('panorama');
		expect(mediaKind({ ...photo, width: 1920, height: 1080 })).toBe('photo');
	});

	it('takes a photo with unknown sides or fields from an older core for a plain one', () => {
		expect(mediaKind({ type: 'IMAGE', width: null, height: null })).toBe('photo');
		expect(mediaKind({ type: 'IMAGE', width: 0, height: 3000 })).toBe('photo');
		expect(mediaKind(photo)).toBe('photo');
	});
});

describe('durationLabel', () => {
	it('shows minutes and seconds, and hours when there are any', () => {
		expect(durationLabel(0)).toBe('0:00');
		expect(durationLabel(42.4)).toBe('0:42');
		expect(durationLabel(62.5)).toBe('1:03');
		expect(durationLabel(725)).toBe('12:05');
		expect(durationLabel(3729)).toBe('1:02:09');
	});

	it('shows nothing when the length is unknown', () => {
		expect(durationLabel(null)).toBe('');
		expect(durationLabel(undefined)).toBe('');
		expect(durationLabel(Number.NaN)).toBe('');
	});
});
