import type { AssetItem } from '#lib/api.js';

/** What a tile is, as its edge shows it: a video, a Live Photo, a 360° photo, a panorama or
 * a plain photo. One kind a tile: the first that fits, in this order. */
export type MediaKind = 'video' | 'live' | 'spherical' | 'panorama' | 'photo';

/** From this ratio of the long side to the short one a photo is a panorama, wide or tall. */
export const PANORAMA_RATIO = 2;

type Media = Pick<AssetItem, 'type' | 'width' | 'height' | 'duration_s' | 'live' | 'spherical'>;

export function mediaKind(item: Media): MediaKind {
	if (item.type === 'VIDEO') return 'video';
	if (item.live) return 'live';
	if (item.spherical) return 'spherical';
	const { width, height } = item;
	if (width && height && Math.max(width, height) / Math.min(width, height) >= PANORAMA_RATIO) {
		return 'panorama';
	}
	return 'photo';
}

/** How long a video plays, as a player shows it: 0:42, 12:05, 1:02:09; empty when unknown. */
export function durationLabel(seconds: number | null | undefined): string {
	if (seconds == null || !Number.isFinite(seconds) || seconds < 0) return '';
	const whole = Math.round(seconds);
	const h = Math.floor(whole / 3600);
	const m = Math.floor((whole % 3600) / 60);
	const s = String(whole % 60).padStart(2, '0');
	return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
}
