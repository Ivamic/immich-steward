// SPDX-License-Identifier: AGPL-3.0-or-later
// A day of two cameras for the tests of the Day on the map (D-319).

const tile = (id: string, file: string, located: boolean) => ({
	id,
	local_taken_at: '2024-05-14T10:00:00',
	type: 'IMAGE',
	file_name: file,
	has_location: located,
	geoclip_confident: false,
	similar_confident: false,
	details_confirmed: false,
	nearby: located ? null : 'other_camera',
	width: 400,
	height: 300,
	camera_make: null,
	camera_model: null,
	version: null
});

const OWNER = 'u-account';
const PHONE = 'Apple\u001fiPhone 15 Pro';
const CANON = 'Canon\u001fCanon EOS 600D';

function photo(
	id: string,
	file: string,
	camera: string,
	time: string,
	place: { lat: number; lon: number } | null,
	shift = 0
) {
	return {
		asset_id: id,
		file_name: file,
		type: 'IMAGE',
		owner_id: OWNER,
		camera,
		clock: time,
		time,
		shift_s: shift,
		period_id: null,
		owner_shift_s: null,
		latitude: place?.lat ?? null,
		longitude: place?.lon ?? null,
		place: place ? 'camera' : null,
		place_source: null,
		version: null,
		partner: null,
		overlap: false,
		copies: [],
		item: tile(id, file, place !== null)
	};
}

export const day = {
	day: '2024-05-14',
	start: '2024-05-13T21:00:00',
	end: '2024-05-15T03:00:00',
	cameras: [
		{
			owner_id: OWNER,
			camera: PHONE,
			label: 'Apple iPhone 15 Pro',
			photos: 2,
			located: 2,
			periods: [],
			carry: null,
			differs: false,
			hidden: false
		},
		{
			owner_id: OWNER,
			camera: CANON,
			label: 'Canon EOS 600D',
			photos: 2,
			located: 0,
			periods: [],
			carry: null,
			differs: false,
			hidden: false
		}
	],
	photos: [
		photo('p1', 'PHONE_1.HEIC', PHONE, '2024-05-14T09:00:00', { lat: 38.71, lon: -9.14 }),
		photo('c1', 'IMG_0050.JPG', CANON, '2024-05-14T10:00:00', null, -4020),
		photo('p2', 'PHONE_2.HEIC', PHONE, '2024-05-14T11:00:00', { lat: 38.72, lon: -9.14 }),
		photo('c2', 'IMG_0051.JPG', CANON, '2024-05-14T11:30:00', null, -4020)
	],
	suggestions: [
		{
			asset_id: 'c1',
			latitude: 38.715,
			longitude: -9.14,
			radius_m: 400,
			before: 'p1',
			after: 'p2',
			gap_s: 3600
		}
	],
	moved: [],
	cuts: [],
	rough: [],
	undated: 0,
	utc_offset_s: 3600,
	previous: '2024-05-10',
	next: null,
	previous_unlocated: '2024-05-10',
	next_unlocated: null,
	first: '2020-01-01',
	last: '2024-05-14'
};
