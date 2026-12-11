// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import type { Candidate, ModuleSuggestions, NeighborEvidence, TrackPoint } from '#lib/api.js';
import {
	cameraName,
	candidateLabel,
	candidateRemarks,
	clockNote,
	displayedModules,
	formatDelta,
	formatDistance,
	formatDuration,
	hasPartners,
	hiddenModules,
	neighborMeta,
	numberCandidates,
	spreadNote,
	visibleSuggestions
} from './format.js';

const candidate = (rank: number): Candidate => ({
	rank,
	latitude: 0,
	longitude: 0,
	score: 1,
	radius_m: null,
	kind: 'before',
	evidence: {},
	tier: 'normal'
});

const module = (id: string, count: number): ModuleSuggestions => ({
	module: id,
	version: '1',
	color: '#000',
	shape: 'circle',
	candidates: Array.from({ length: count }, (_, i) => candidate(i + 1)),
	track: [],
	cameras: [],
	status: 'ready',
	runnable: false,
	worker_available: true,
	paused: false,
	worker_loading: false,
	error: null,
	error_code: null,
	key: id,
	region: null,
	turn: 0,
	finished_at: null,
	queue_position: null,
	note: null,
	hidden: false
});

const similarModule = module('similar', 0);

describe('suggestion formatting', () => {
	it('leaves hidden modules out until revealed', () => {
		const geoclip = { ...module('geoclip', 1), hidden: true };
		const part = { ...geoclip, key: 'geoclip:region' };
		const modules = [module('time_neighbors', 1), geoclip, part];
		expect(displayedModules(modules, []).map((m) => m.key)).toEqual(['time_neighbors']);
		expect(hiddenModules(modules, [])).toEqual(['geoclip']);
		expect(displayedModules(modules, ['geoclip'])).toEqual(modules);
		expect(hiddenModules(modules, ['geoclip'])).toEqual([]);
	});

	it('formats durations and deltas', () => {
		expect(formatDuration(45)).toBe('45 s');
		expect(formatDuration(-720)).toBe('12 min');
		expect(formatDuration(7500)).toBe('2 h 5 min');
		expect(formatDuration(-10_800)).toBe('3 h');
		expect(formatDelta(-240)).toBe('−4 min');
		expect(formatDelta(420)).toBe('+7 min');
	});

	it('formats distances', () => {
		expect(formatDistance(654)).toBe('650 m');
		expect(formatDistance(2345)).toBe('2.3 km');
		expect(formatDistance(20_000)).toBe('20 km');
	});

	it('gives keys 1–9 to the first nine candidates across modules', () => {
		const numbered = numberCandidates([module('a', 5), module('b', 6)]);
		expect(numbered.map((item) => item.key)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, null, null]);
		expect(numbered.map((item) => item.number)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
		expect(numbered[5].module.module).toBe('b');
		expect(numbered[5].candidate.rank).toBe(1);
	});

	it('folds weak candidates unless their module is unfolded', () => {
		const geoclip = module('geoclip', 3);
		geoclip.candidates[2] = { ...geoclip.candidates[2], tier: 'weak' };
		const folded = visibleSuggestions([geoclip], []);
		expect(folded[0].candidates.map((c) => c.rank)).toEqual([1, 2]);
		expect(numberCandidates(folded).map((item) => item.key)).toEqual([1, 2]);
		expect(visibleSuggestions([geoclip], ['geoclip'])[0].candidates).toHaveLength(3);
	});

	it('labels the point of a GPS track by its device and how near in time (D-329)', () => {
		const onTrack: Candidate = {
			...candidate(1),
			kind: 'track',
			evidence: { device: 'Logger', gap_s: 20 }
		};
		expect(candidateLabel(onTrack)).toMatch(/^On the track Logger, .+ from its point$/);
	});

	it('labels similar photos by the most similar one', () => {
		const photo = (file_name: string, estimated = false): NeighborEvidence => ({
			asset_id: file_name,
			file_name,
			delta_s: -3600,
			estimated,
			similarity: 0.42,
			local_taken_at: '2019-07-14T12:00:00'
		});
		const similar = (neighbors: NeighborEvidence[]): Candidate => ({
			...candidate(1),
			kind: 'similar',
			evidence: { neighbors }
		});
		expect(candidateLabel(similar([photo('a.jpg')]))).toBe('Like a.jpg');
		expect(candidateLabel(similar([photo('a.jpg'), photo('b.jpg'), photo('c.jpg')]))).toBe(
			'Like a.jpg and 2 more'
		);
		// No camera to compare with: never "another camera".
		expect(candidateRemarks(similar([photo('a.jpg')]))).toEqual([]);
		expect(neighborMeta(photo('a.jpg'), '')).toBe('42% alike · 2019-07-14');
		expect(neighborMeta(photo('a.jpg', true), '')).toContain('set by hand');
		// Compared point by point: the shared details are said, even when there are none.
		expect(neighborMeta({ ...photo('a.jpg'), details: 132 }, '')).toBe(
			'42% alike · 2019-07-14 · 132 shared details'
		);
		expect(neighborMeta({ ...photo('a.jpg'), details: 0 }, '')).toContain('0 shared details');
		expect(neighborMeta({ ...photo('a.jpg'), details: null }, '')).not.toContain('details');
	});

	it('says whose partners the photos behind a suggestion are, and offers to leave them out', () => {
		const photo = (file_name: string, partner: string | null = null): NeighborEvidence => ({
			asset_id: file_name,
			file_name,
			delta_s: -3600,
			estimated: false,
			similarity: 0.42,
			local_taken_at: '2019-07-14T12:00:00',
			partner
		});
		const on = (neighbors: NeighborEvidence[]): Candidate => ({
			...candidate(1),
			kind: 'similar',
			evidence: { neighbors }
		});
		const mixed = on([photo('a.jpg', 'Alex'), photo('b.jpg'), photo('c.jpg', 'Alex')]);
		expect(candidateRemarks(mixed)).toEqual(["partner's photos: Alex"]);
		expect(candidateRemarks(on([photo('a.jpg', 'Alex'), photo('b.jpg', 'Sam')]))).toEqual([
			"partner's photos: Alex, Sam"
		]);
		expect(candidateRemarks(on([photo('a.jpg')]))).toEqual([]);

		const block = module('similar', 0);
		expect(hasPartners(block)).toBe(false);
		expect(hasPartners({ ...block, candidates: [mixed] })).toBe(true);
		const point: TrackPoint = {
			...photo('t.jpg', 'Alex'),
			local_taken_at: '2019-07-14T13:00:00',
			latitude: 1,
			longitude: 2,
			camera: '',
			role: null
		};
		expect(hasPartners({ ...block, track: [point] })).toBe(true);
	});

	it('says once when the most similar photos lie far apart', () => {
		const spread = (kind: 'point' | 'apart' | 'wide' | null, km: number | null) =>
			spreadNote({
				...similarModule,
				candidates: [
					{ ...candidate(1), kind: 'similar', evidence: { spread: kind, spread_km: km } }
				]
			});
		expect(spread('point', 0.2)).toBeNull();
		expect(spread(null, null)).toBeNull();
		expect(spread('apart', 3.4)).toContain('about 3.4 km apart');
		expect(spread('wide', 120)).toContain('does not tell the place');
		expect(spreadNote({ ...similarModule, candidates: [] })).toBeNull();
	});

	it('describes a time neighbor by its time and camera', () => {
		const neighbor: NeighborEvidence = {
			asset_id: 'x',
			file_name: 'x.jpg',
			delta_s: -720,
			same_camera: true,
			estimated: false
		};
		expect(neighborMeta(neighbor, 'Canon EOS')).toBe(`${formatDelta(-720)} · Canon EOS`);
		expect(neighborMeta({ ...neighbor, shift_s: -4020 }, 'Canon EOS')).toBe(
			`${formatDelta(-720)} · Canon EOS · clock ${formatDelta(-4020)}`
		);
	});

	it('says when the clocks of the cameras were taken with their shifts', () => {
		const block = module('time_neighbors', 0);
		const point: TrackPoint = {
			asset_id: 'p',
			file_name: 'p.jpg',
			delta_s: 60,
			estimated: false,
			local_taken_at: '2019-07-14T13:00:00',
			latitude: 1,
			longitude: 2,
			camera: '',
			role: null
		};
		expect(clockNote(block)).toBeNull();
		expect(clockNote({ ...block, shift_s: -4020 })).toContain(formatDelta(-4020));
		expect(clockNote({ ...block, track: [{ ...point, shift_s: 600 }] })).toContain('Other cameras');
		expect(clockNote({ ...block, track: [point] })).toBeNull();
		expect(clockNote({ ...module('similar', 0), shift_s: 60 })).toBeNull();
	});
});

describe('camera name', () => {
	it('does not repeat the make', () => {
		expect(cameraName('Canon', 'Canon EOS 550D')).toBe('Canon EOS 550D');
		expect(cameraName('samsung', 'SM-S9010')).toBe('samsung SM-S9010');
		expect(cameraName(null, 'iPhone 5')).toBe('iPhone 5');
		expect(cameraName(null, null)).toBe('');
	});
});
