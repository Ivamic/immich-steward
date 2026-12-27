// SPDX-License-Identifier: AGPL-3.0-or-later
// Locations the user saved, on their way to Immich.
//
// A save waits a few seconds before it is sent: until then it can be cancelled without touching
// Immich at all. After that it can still be undone through the history. Saves outlive the photo card (the card moves on to the
// next photo right away) and are shown as notices by SaveNotices.svelte.
//
// A save may be for several photos chosen in the gallery (a batch, D-149): one location for all,
// undone together.
import {
	setLocation,
	setSelectionLocation,
	undoLocation,
	undoSelectionLocation,
	type AssetDetail,
	type Direction,
	type LocationVia,
	type PendingPoint,
	type PlaceMark,
	type SelectionUndone,
	type SelectionWritten
} from '#lib/api.js';
import type { LatLon } from '#lib/coords.js';
import { errorMessage } from '#lib/errors.js';
import { galleryChanged } from '#lib/gallery/selection.svelte.js';

export const GRACE_MS = 5000;
// How long a notice about a finished save stays on screen.
export const NOTICE_MS = 8000;

export type SavePhase = 'pending' | 'saving' | 'saved' | 'undone' | 'failed';

export interface Batch {
	ids: string[];
	/** Also the photos that already have a location. */
	overwrite: boolean;
	/** Without `overwrite`: the photos that keep their location (not sent as pending). */
	keep?: string[];
}

export interface Save {
	key: number;
	/** The photo; '' for a batch. */
	assetId: string;
	/** The file name, or "12 photos" for a batch. */
	fileName: string;
	point: LatLon;
	/** Which way the camera looked from there, kept with the location (one photo only). */
	direction: Direction | null;
	/** How exact the point is (D-321); null: exact. */
	placeMark: PlaceMark | null;
	/** Set on the way of the Day (one photo only, D-328). */
	via?: LocationVia | null;
	batch: Batch | null;
	/** A batch once saved: what to undo (a write per batch of `MAX_IDS` photos), and the photos
	 * left as they were. */
	batchIds: string[];
	skipped: number;
	/** Of them, photos of partners: never changed (D-269). */
	skippedPartner: number;
	/** A batch undone: the photos changed since, left as they are. */
	kept: number;
	phase: SavePhase;
	/** When a pending save is sent (ms since epoch). */
	sendAt: number;
	/** After saving: the core reports the write can be undone. */
	canUndo: boolean;
	error: string | null;
	/** Its notice was closed while it was on its way: it goes on, and shows again if it fails. */
	hidden: boolean;
}

interface Api {
	save: (
		id: string,
		point: LatLon,
		keepalive: boolean,
		direction: Direction | null,
		placeMark: PlaceMark | null,
		via?: LocationVia | null
	) => Promise<AssetDetail>;
	undo: (id: string) => Promise<AssetDetail>;
	saveBatch: (
		batch: Batch,
		point: LatLon,
		keepalive: boolean,
		placeMark: PlaceMark | null
	) => Promise<SelectionWritten>;
	undoBatch: (batchIds: string[]) => Promise<SelectionUndone>;
}

const realApi: Api = {
	save: (id, point, keepalive, direction, placeMark, via) =>
		setLocation(id, point, null, keepalive, direction, placeMark, via ?? null),
	undo: (id) => undoLocation(id),
	saveBatch: (batch, point, keepalive, placeMark) =>
		setSelectionLocation(batch.ids, point, batch.overwrite, keepalive, placeMark),
	undoBatch: (batchIds) => undoSelectionLocation(batchIds)
};

export class Saves {
	items = $state<Save[]>([]);
	/** The asset whose location changed in Immich last, with a counter so repeats are seen. */
	changed = $state<{ assetId: string; count: number } | null>(null);

	// Not reactive on purpose: timers never drive the UI.
	// eslint-disable-next-line svelte/prefer-svelte-reactivity
	#timers = new Map<number, ReturnType<typeof setTimeout>>();
	// Those being sent, to wait for.
	// eslint-disable-next-line svelte/prefer-svelte-reactivity
	#sending = new Set<Promise<void>>();
	#nextKey = 1;
	#count = 0;

	constructor(private readonly api: Api = realApi) {}

	/** Queues a save; a pending save of the same photo is replaced. */
	schedule(
		assetId: string,
		fileName: string,
		point: LatLon,
		direction: Direction | null = null,
		placeMark: PlaceMark | null = null,
		via: LocationVia | null = null
	) {
		for (const item of this.items) {
			if (item.assetId === assetId && item.phase === 'pending') this.cancel(item.key);
		}
		this.#add({ assetId, fileName, point, direction, placeMark, via, batch: null });
	}

	/** Queues one location for several photos (`label`: "12 photos"). */
	scheduleBatch(batch: Batch, label: string, point: LatLon, placeMark: PlaceMark | null = null) {
		this.#add({ assetId: '', fileName: label, point, direction: null, placeMark, batch });
	}

	#add(
		fields: Pick<Save, 'assetId' | 'fileName' | 'point' | 'direction' | 'placeMark' | 'batch'> &
			Partial<Pick<Save, 'via'>>
	) {
		const save: Save = {
			key: this.#nextKey++,
			...fields,
			batchIds: [],
			skipped: 0,
			skippedPartner: 0,
			kept: 0,
			phase: 'pending',
			sendAt: Date.now() + GRACE_MS,
			canUndo: false,
			error: null,
			hidden: false
		};
		this.items.push(save);
		this.#later(save.key, GRACE_MS, () => this.send(save.key));
	}

	/** Locations not in Immich yet (waiting or being sent), photo by photo: other photos count
	 * them as their time neighbors at once. */
	get pendingPoints(): PendingPoint[] {
		return this.items
			.filter((item) => item.phase === 'pending' || item.phase === 'saving')
			.flatMap((item) => {
				if (!item.batch) return [{ assetId: item.assetId, point: item.point }];
				const keep = item.batch.overwrite ? [] : (item.batch.keep ?? []);
				return item.batch.ids
					.filter((id) => !keep.includes(id))
					.map((assetId) => ({ assetId, point: item.point }));
			});
	}

	pendingFor(assetId: string): Save | undefined {
		return this.items.find((item) => item.assetId === assetId && item.phase === 'pending');
	}

	cancel(key: number) {
		if (this.#get(key)?.phase !== 'pending') return;
		this.dismiss(key);
	}

	/** Closes the notice only: a save on its way goes on. */
	hide(key: number) {
		const save = this.#get(key);
		if (save?.phase === 'pending' || save?.phase === 'saving') save.hidden = true;
		else this.dismiss(key);
	}

	/** Closes the notices of all but those that failed. */
	hideAll() {
		for (const item of [...this.items]) if (item.phase !== 'failed') this.hide(item.key);
	}

	dismiss(key: number) {
		this.#clearTimer(key);
		this.items = this.items.filter((item) => item.key !== key);
	}

	/** Sends a pending (or failed) save now. */
	send(key: number, keepalive = false): Promise<void> {
		const sending = this.#send(key, keepalive).finally(() => this.#sending.delete(sending));
		this.#sending.add(sending);
		return sending;
	}

	/** Sends every pending save now and waits until all are in Immich (or failed): what comes
	 * next must not be overtaken by them. */
	async finish() {
		for (const item of this.items) if (item.phase === 'pending') void this.send(item.key);
		await Promise.all(this.#sending);
	}

	async #send(key: number, keepalive: boolean) {
		const save = this.#get(key);
		if (!save || (save.phase !== 'pending' && save.phase !== 'failed')) return;
		this.#clearTimer(key);
		save.phase = 'saving';
		save.error = null;
		try {
			if (save.batch) {
				const written = await this.api.saveBatch(save.batch, save.point, keepalive, save.placeMark);
				save.batchIds = written.batch_ids;
				save.skipped = written.skipped_located;
				save.skippedPartner = written.skipped_partner ?? 0;
				save.canUndo = written.batch_ids.length > 0;
			} else {
				save.canUndo = (
					await this.api.save(
						save.assetId,
						save.point,
						keepalive,
						save.direction,
						save.placeMark,
						save.via ?? null
					)
				).can_undo;
			}
			save.phase = 'saved';
			this.#markChanged(save.assetId);
			this.#later(key, NOTICE_MS, () => this.dismiss(key));
		} catch (error) {
			save.phase = 'failed';
			save.hidden = false;
			save.error = errorMessage(error);
		}
	}

	async undo(key: number) {
		const save = this.#get(key);
		if (!save || save.phase !== 'saved' || !save.canUndo) return;
		this.#clearTimer(key);
		try {
			if (save.batch) save.kept = (await this.api.undoBatch(save.batchIds)).changed;
			else await this.api.undo(save.assetId);
			save.phase = 'undone';
			this.#markChanged(save.assetId);
		} catch (error) {
			save.error = errorMessage(error);
		}
		this.#later(key, NOTICE_MS, () => this.dismiss(key));
	}

	/** Sends every pending save right away; called when the page is being closed. */
	flush() {
		for (const item of this.items) {
			if (item.phase === 'pending') void this.send(item.key, true);
		}
	}

	#get(key: number): Save | undefined {
		return this.items.find((item) => item.key === key);
	}

	#markChanged(assetId: string) {
		this.changed = { assetId, count: ++this.#count };
		galleryChanged();
	}

	#later(key: number, ms: number, action: () => void) {
		this.#clearTimer(key);
		this.#timers.set(key, setTimeout(action, ms));
	}

	#clearTimer(key: number) {
		clearTimeout(this.#timers.get(key));
		this.#timers.delete(key);
	}
}

export const saves = new Saves();
