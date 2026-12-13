// SPDX-License-Identifier: AGPL-3.0-or-later
// Who was together on the Day (D-337): the cameras and the tracks of the day as members of
// groups, keyed as their lanes are (`cameraKey`, `trackKey`).
import type { Day, DayCamera, DayMember } from '#lib/api.js';
import type { WayPoint } from '#lib/map/markers.js';
import { cameraKey, located, trackKey } from './day.js';
import { timeMs } from './sun.js';

export interface Member {
	key: string;
	member: DayMember;
	label: string;
	/** A camera of the account: a group has one at least. */
	own: boolean;
	track: boolean;
}

export const memberKey = (member: DayMember): string =>
	member.device_id
		? trackKey({ device_id: member.device_id })
		: cameraKey({ owner_id: member.owner_id ?? '', camera: member.camera ?? '' });

/** A partner's camera: whose; null for the account's own. */
export function partnerOf(day: Day, camera: DayCamera): string | null {
	return (
		camera.partner ?? day.photos.find((p) => cameraKey(p) === cameraKey(camera))?.partner ?? null
	);
}

/** The cameras of the day, then its tracks. */
export function members(day: Day, label: (camera: DayCamera) => string): Member[] {
	return [
		...day.cameras.map((camera) => ({
			key: cameraKey(camera),
			member: { owner_id: camera.owner_id, camera: camera.camera },
			label: label(camera),
			own: !partnerOf(day, camera),
			track: false
		})),
		...(day.tracks ?? []).map((track) => ({
			key: trackKey(track),
			member: { device_id: track.device_id },
			label: track.name,
			own: false,
			track: true
		}))
	];
}

/** The group of each lane of the day: its number, and the keys of the group in it. */
export function laneGroups(day: Day): Map<string, { index: number; keys: string[] }> {
	const out = new Map<string, { index: number; keys: string[] }>();
	(day.groups ?? []).forEach((group, index) => {
		const keys = group.map(memberKey);
		for (const key of keys) out.set(key, { index, keys });
	});
	return out;
}

/** The way of each group of two cameras or more: through the located photos of all its cameras,
 * by time (its tracks are drawn on their own). A place not confirmed yet stands for the photo's. */
export function sharedWays(
	day: Day,
	drafts: ReadonlyMap<string, { lat: number; lon: number }> = new Map()
): { key: string; points: WayPoint[] }[] {
	return (day.groups ?? []).flatMap((group, index) => {
		const cameras = new Set(group.filter((m) => !m.device_id).map(memberKey));
		if (cameras.size < 2) return [];
		const points = day.photos
			.filter((p) => cameras.has(cameraKey(p)) && (drafts.has(p.asset_id) || located(p)))
			.map((p) => ({ p, t: timeMs(p.time) }))
			.sort((a, b) => a.t - b.t)
			.map(({ p }): WayPoint => {
				const at = drafts.get(p.asset_id) ?? { lat: p.latitude!, lon: p.longitude! };
				return { lat: at.lat, lon: at.lon, overlap: p.overlap || undefined };
			});
		return points.length > 1 ? [{ key: `group|${index}`, points }] : [];
	});
}
