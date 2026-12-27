// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { day } from '../../../e2e/day-data.js';
import type { Candidate, Day, ModuleSuggestions } from '#lib/api.js';
import {
	withTrial,
	shiftByTime,
	timeWithShift,
	beyondOwnWay,
	carried,
	markRadiusM,
	lanes,
	parseShift,
	scopeRange,
	shiftText,
	suggest,
	onTrack,
	recorded,
	trackColors,
	trackLanes,
	trackOf,
	trackWays,
	viewPoints,
	wayDistanceM,
	ways
} from './day.js';

describe('the shift of a clock', () => {
	it('is typed as hours and minutes, with days and seconds if need be', () => {
		expect(parseShift('+1:07')).toBe(4020);
		expect(parseShift('1:07')).toBe(4020);
		expect(parseShift('−0:05:30')).toBe(-330);
		expect(parseShift('-90')).toBe(-5400);
		expect(parseShift('+2d 3:00')).toBe(2 * 86_400 + 3 * 3600);
		expect(parseShift('1:75')).toBeNull();
		expect(parseShift('soon')).toBeNull();
	});

	it('is written back as it is typed', () => {
		for (const s of [4020, -330, 0, 2 * 86_400 + 3 * 3600, -86_400])
			expect(parseShift(shiftText(s))).toBe(s);
		expect(shiftText(4020)).toBe('+1:07');
		expect(shiftText(-330)).toBe('-0:05:30');
	});

	it('covers the clock times of the scope', () => {
		// A clock 67 minutes fast: the day is from 1:07 to 1:07 the day after, by the clock.
		expect(scopeRange('day', '2024-05-14', -4020)).toEqual({
			valid_from: '2024-05-14T01:07:00',
			valid_to: '2024-05-15T01:07:00'
		});
		expect(scopeRange('onward', '2024-05-14', 0)).toEqual({
			valid_from: '2024-05-14T00:00:00',
			valid_to: null
		});
		expect(scopeRange('always', '2024-05-14', 60)).toEqual({ valid_from: null, valid_to: null });
	});

	it('is carried to a day by stretching its period, the drift going on', () => {
		const before = {
			valid_from: '2024-05-12T00:00:00',
			valid_to: '2024-05-13T00:00:00',
			shift_s: -4020,
			drift_s_per_day: 0
		};
		expect(carried(before, '2024-05-14')).toEqual({
			valid_from: '2024-05-12T00:00:00',
			valid_to: '2024-05-15T01:07:00',
			shift_s: -4020,
			drift_s_per_day: 0
		});
		// A period after the day, drifting 10 s a day: it starts two days and 10 minutes earlier.
		const after = {
			valid_from: '2024-05-16T00:00:00',
			valid_to: null,
			shift_s: 600,
			drift_s_per_day: 10
		};
		const stretched = carried(after, '2024-05-14');
		expect(stretched.valid_from).toBe('2024-05-13T23:50:00');
		expect(stretched.valid_to).toBeNull();
		expect(stretched.shift_s).toBe(600 - 20);
	});
});

describe('places put on the map and not confirmed yet', () => {
	const of = day as unknown as Day;

	it('stand for the location of the photo in the way, marked', () => {
		const moved = ways(of, new Map([['p2', { lat: 1, lon: 2 }]]));
		const phone = moved.find((w) => w.key.endsWith('iPhone 15 Pro'))!;
		expect(phone.points).toEqual([
			{ lat: 38.71, lon: -9.14 },
			{ lat: 1, lon: 2, draft: true }
		]);
	});

	it('put a photo without a location on the way of its camera', () => {
		const put = ways(of, new Map([['c1', { lat: 3, lon: 4 }]]));
		const canon = put.find((w) => w.key.endsWith('Canon EOS 600D'))!;
		expect(canon.points).toEqual([{ lat: 3, lon: 4, draft: true }]);
	});

	it('are drafts on the scale, with the count of the camera', () => {
		const found = lanes(of, null, new Map(), (c) => c.label, undefined, new Set(['c1']));
		const canon = found.find((l) => l.key.endsWith('Canon EOS 600D'))!;
		expect(canon.count).toBe('0/2');
		expect(canon.strokes.map((s) => [s.id, s.located, s.draft])).toEqual([
			['c1', true, true],
			['c2', false, false]
		]);
	});
});

describe('the steps back of a clock on the scale', () => {
	it('are one each, two photos at the same time apart', () => {
		const canon = (day as unknown as Day).photos.find((p) => p.asset_id === 'c1')!;
		const of = {
			...(day as unknown as Day),
			photos: [...day.photos, { ...canon, asset_id: 'c3', time: canon.time }],
			cuts: ['c1', 'c3'].map((after) => ({
				owner_id: canon.owner_id,
				camera: canon.camera,
				before: 'c2',
				after,
				step_s: -600
			}))
		} as unknown as Day;
		const lane = lanes(of, null, new Map(), (c) => c.label).find((l) =>
			l.key.endsWith('Canon EOS 600D')
		)!;
		expect(lane.cuts!.map((c) => c.id)).toEqual(['c1', 'c3']);
		expect(lane.cuts![0].t).toBe(lane.cuts![1].t);
	});
});

describe('the points offered, found again with the drafts', () => {
	const photos = (day as unknown as Day).photos;
	const at = (found: ReturnType<typeof suggest>, id: string) =>
		found.find((s) => s.asset_id === id);
	// The Canon linked with the phone on the day (D-337): it goes along the phone's way.
	const canon = 'u-account|Canon\u001fCanon EOS 600D';
	const phone = 'u-account|Apple\u001fiPhone 15 Pro';
	const linked = new Map([
		[canon, [canon, phone]],
		[phone, [canon, phone]]
	]);

	it('keep to the own camera when it is linked with none', () => {
		expect(at(suggest(photos, new Map()), 'c1')).toBeUndefined();
	});

	it('lie on the way between the photos just before and after, as the core finds them', () => {
		const found = suggest(photos, new Map(), linked);
		const c1 = at(found, 'c1')!;
		expect([c1.before, c1.after]).toEqual(['p1', 'p2']);
		expect(c1.latitude).toBeCloseTo(38.715, 6);
		expect(c1.radius_m).toBeLessThan(10_000);
	});

	it('follow a photo moved on the map, with the circle of its precision', () => {
		const moved = new Map([['p2', { point: { lat: 38.73, lon: -9.14 }, mark: 'city' }]]);
		const c1 = at(suggest(photos, moved, linked), 'c1')!;
		expect(c1.latitude).toBeCloseTo(38.72, 6);
		expect(c1.radius_m).toBe(10_000);
	});

	it('take a photo put on the map as placed, and lead the next from it', () => {
		const put = new Map([['c1', { point: { lat: 40, lon: -9.14 }, mark: null }]]);
		const found = suggest(photos, put, linked);
		expect(at(found, 'c1')).toBeUndefined();
		expect(at(found, 'c2')!.before).toBe('p2');
	});
});

describe('how far a suggestion is from the ways of the day', () => {
	const way = {
		points: [
			{ lat: 0, lon: 0 },
			{ lat: 0, lon: 1 }
		]
	};
	it('is measured to the line, not only to its points', () => {
		// 0.01° north of the middle of the line: about 1.1 km.
		expect(wayDistanceM({ lat: 0.01, lon: 0.5 }, [way])).toBeCloseTo(1112, -1);
	});
	it('past the end, to the end; a lone point counts too; none without ways', () => {
		expect(wayDistanceM({ lat: 0, lon: 1.01 }, [way])).toBeCloseTo(1112, -1);
		expect(wayDistanceM({ lat: 0.01, lon: 5 }, [{ points: [{ lat: 0, lon: 5 }] }])).toBeCloseTo(
			1112,
			-1
		);
		expect(wayDistanceM({ lat: 0, lon: 0 }, [])).toBeNull();
	});
});

describe('the suggestions of a photo on the Day', () => {
	const photos = (day as unknown as Day).photos;
	const by = (...neighbors: [string, boolean][]) =>
		({
			rank: 1,
			evidence: {
				neighbors: neighbors.map(([asset_id, same_camera]) => ({ asset_id, same_camera }))
			}
		}) as unknown as Candidate;
	const module = (name: string, ...candidates: Candidate[]) =>
		({ module: name, candidates }) as unknown as ModuleSuggestions;
	const kept = (modules: ModuleSuggestions[]) =>
		beyondOwnWay(modules, photos).map((m) => m.candidates.length);

	it('leave out "Nearby in time" by its own camera on its way: the way shows as much', () => {
		expect(
			kept([module('time_neighbors', by(['p1', true]), by(['p1', true], ['p2', true]))])
		).toEqual([0]);
	});
	it('keep it by another camera, or by a photo not on the map that day', () => {
		const other = by(['p1', false]);
		const mixed = by(['p1', true], ['p2', false]);
		const away = by(['x9', true]);
		const notPlaced = by(['c2', true]);
		expect(kept([module('time_neighbors', other, mixed, away, notPlaced)])).toEqual([4]);
	});
	it('keep the other modules as they are', () => {
		expect(kept([module('similar', by(['p1', true]))])).toEqual([1]);
	});
});

describe('the circle of a place right only to a level', () => {
	it('is as wide as the level, none when exact', () => {
		expect(markRadiusM('city')).toBe(10_000);
		expect(markRadiusM(null)).toBe(0);
	});
});

describe('the GPS tracks of a day (D-329)', () => {
	const point = (time: string, latitude: number) => ({
		time,
		latitude,
		longitude: -9.14,
		accuracy: null
	});
	const tracked: Day = {
		...(day as unknown as Day),
		tracks: [
			{
				device_id: 'd1',
				name: 'Logger',
				cameras: [],
				likely: [],
				points: [
					point('2024-05-13T23:58:00', 38.7),
					point('2024-05-14T00:01:00', 38.701),
					point('2024-05-14T00:03:00', 38.702),
					// Twenty minutes without a point: the track breaks off.
					point('2024-05-14T00:23:00', 38.71)
				],
				runs: [
					['2024-05-13T23:58:00', '2024-05-14T00:03:00'],
					['2024-05-14T00:23:00', '2024-05-14T00:23:00']
				],
				files: []
			}
		]
	};

	it('have their colors after the cameras, and a lane with the spans they cover', () => {
		const colors = trackColors(tracked);
		expect(colors.get('track|d1')).toBe('var(--module-3)');
		const [lane] = trackLanes(tracked, colors);
		expect(lane).toMatchObject({ key: 'track|d1', label: 'Logger', track: true, strokes: [] });
		expect(lane.runs).toEqual([
			{ from: Date.parse('2024-05-13T23:58:00Z'), to: Date.parse('2024-05-14T00:03:00Z') },
			{ from: Date.parse('2024-05-14T00:23:00Z'), to: Date.parse('2024-05-14T00:23:00Z') }
		]);
	});

	it('are lines broken where they break off, pale before the day', () => {
		const lines = trackWays(tracked);
		expect(lines.map((l) => l.key)).toEqual(['track|d1|0', 'track|d1|1']);
		expect(lines[0].points.map((p) => p.overlap)).toEqual([true, undefined, undefined]);
		expect(lines[1].points).toHaveLength(1);
	});

	it('say what they have for the photos of a camera with a location', () => {
		const [photo] = tracked.photos;
		const at = (asset_id: string, time: string, more: object = {}) => ({
			...photo,
			asset_id,
			time,
			partner: null,
			overlap: false,
			latitude: 38.7,
			longitude: -9.14,
			...more
		});
		const of: Day = {
			...tracked,
			photos: [
				at('elsewhere', '2024-05-14T00:01:00'),
				at('there', '2024-05-14T00:02:00'),
				// Within a minute of the end of a run, then in the break.
				at('edge', '2024-05-14T00:03:40'),
				at('break', '2024-05-14T00:10:00'),
				at('evening', '2024-05-14T20:00:00'),
				// Without a location: counted only when the track has nothing for it.
				at('none', '2024-05-14T00:01:00', { latitude: null, longitude: null }),
				at('another', '2024-05-14T00:01:00', { camera: 'x' })
			],
			over: [
				{
					asset_id: 'elsewhere',
					latitude: 38.71,
					longitude: -9.14,
					radius_m: 15,
					distance_m: 1100,
					track_id: 'd1'
				}
			]
		};
		expect(onTrack(of, of.tracks![0], photo.camera)).toEqual({
			over: 1,
			there: 2,
			outside: 2
		});
		// Of the evening before, only from midnight on.
		expect(recorded(of, of.tracks![0])).toEqual([
			{ from: Date.parse('2024-05-14T00:00:00Z'), to: Date.parse('2024-05-14T00:03:00Z') },
			{ from: Date.parse('2024-05-14T00:23:00Z'), to: Date.parse('2024-05-14T00:23:00Z') }
		]);
	});

	it('are where the map of the day opens, with no photo located', () => {
		const bare: Day = { ...tracked, photos: [], suggestions: [] };
		// The point before midnight is of the day before: left out.
		expect(viewPoints(bare).map((p) => p.lat)).toEqual([38.701, 38.702, 38.71]);
		const before: Day = {
			...bare,
			tracks: [{ ...tracked.tracks![0], points: [point('2024-05-13T23:58:00', 38.7)] }]
		};
		// Nothing of the day itself: the hours around count.
		expect(viewPoints(before).map((p) => p.lat)).toEqual([38.7]);
		expect(viewPoints(tracked).length).toBeGreaterThan(3);
	});

	it('are found from a point offered on them', () => {
		expect(trackOf(tracked, { track_id: 'd1' })?.name).toBe('Logger');
		expect(trackOf(tracked, { track_id: null })).toBeNull();
	});
});

describe('the time of a photo and the shift of its clock', () => {
	it('gives the time with the shift, and the shift for a time typed', () => {
		expect(timeWithShift('2024-05-14T17:47:22', 0)).toBe('17:47:22');
		expect(timeWithShift('2024-05-14T17:47:22', -4020)).toBe('16:40:22');
		expect(shiftByTime('2024-05-14T17:47:22', 0, '17:52')).toBe(4 * 60 + 38);
		expect(shiftByTime('2024-05-14T17:47:22', 60, '17:47:22')).toBe(0);
		// Past midnight: the next day, not 23 hours back.
		expect(shiftByTime('2024-05-14T23:50:00', 0, '00:10')).toBe(20 * 60);
		expect(shiftByTime('2024-05-14T00:10:00', 0, '23:50')).toBe(-20 * 60);
		expect(shiftByTime('2024-05-14T00:10:00', 0, 'noon')).toBeNull();
	});
});

describe('a shift tried, at once', () => {
	it('moves the photos of the camera by the change of their shift, from a photo on if asked', () => {
		const tried = withTrial(day as unknown as Day, {
			owner_id: 'u-account',
			camera: 'Canon\u001fCanon EOS 600D',
			shift_s: -3600
		});
		const before = new Map((day as unknown as Day).photos.map((p) => [p.asset_id, p]));
		const canon = tried.photos.filter((p) => p.camera === 'Canon\u001fCanon EOS 600D');
		expect(canon.length).toBeGreaterThan(0);
		for (const p of canon) {
			const was = before.get(p.asset_id)!;
			expect(p.shift_s).toBe(-3600);
			// Moved by the change of its shift.
			expect(Date.parse(`${p.time}Z`) - Date.parse(`${was.time.slice(0, 19)}Z`)).toBe(
				(-3600 - was.shift_s) * 1000
			);
		}
		// The same shift: the day as it is.
		expect(
			withTrial(tried, {
				owner_id: 'u-account',
				camera: 'Canon\u001fCanon EOS 600D',
				shift_s: -3600
			})
		).toBe(tried);
		const from = withTrial(day as unknown as Day, {
			owner_id: 'u-account',
			camera: 'Canon\u001fCanon EOS 600D',
			shift_s: 0,
			from: '2024-05-14T11:00:00'
		});
		const moved = from.photos.filter((p) => p.shift_s === 0 && p.camera.startsWith('Canon'));
		expect(moved.every((p) => p.clock >= '2024-05-14T11:00:00')).toBe(true);
	});
});
