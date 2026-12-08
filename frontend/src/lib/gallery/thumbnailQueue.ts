// SPDX-License-Identifier: AGPL-3.0-or-later
// TEMPORARY, for comparing on staging (D-306): see `thumbnailQueued.ts`.
// The order thumbnails are fetched in (D-299): those on screen first, then those about to come
// on it; at most `MAX_LOADING` at a time, so that the requests of a quick scroll do not queue up
// before the ones on screen when it stops. A thumbnail that leaves the screen before its turn is
// never asked for; one under way is dropped (and the core does not ask Immich for it either).

// As many as the core asks Immich for at a time (`immich/thumbnails.py`): fewer filled the first
// screen a round later (`pnpm bench:thumbnails`). The data of the page does not wait behind them:
// they are asked for with a low priority, and the browser gives its connections to the rest first.
export const MAX_LOADING = 8;

/** On screen, or about to come on it. */
export type Urgency = 'visible' | 'near';

export interface Ticket {
	/** The image as an object URL (the caller revokes it), or an error; never settles once
	 * cancelled. */
	readonly done: Promise<string>;
	setUrgency(urgency: Urgency): void;
	/** No longer needed: taken out of the queue, or dropped while it loads. */
	cancel(): void;
}

type Fetcher = (
	url: string,
	init: { signal: AbortSignal; priority?: RequestPriority }
) => Promise<Response>;

interface Entry {
	url: string;
	urgency: Urgency;
	// Order of asking, within an urgency.
	seq: number;
	controller: AbortController | null;
	resolve: (objectUrl: string) => void;
	reject: (error: unknown) => void;
}

export class ThumbnailQueue {
	private waiting: Entry[] = [];
	private loading = new Set<Entry>();
	private seq = 0;
	private pumpSoon = false;

	constructor(
		private readonly max = MAX_LOADING,
		private readonly fetcher: Fetcher = (url, init) => fetch(url, init),
		private readonly toObjectUrl: (blob: Blob) => string = (blob) => URL.createObjectURL(blob),
		private readonly revoke: (objectUrl: string) => void = (objectUrl) =>
			URL.revokeObjectURL(objectUrl)
	) {}

	/** How many are being fetched, and how many wait (for tests and measurements). */
	get counts() {
		return { loading: this.loading.size, waiting: this.waiting.length };
	}

	request(url: string, urgency: Urgency): Ticket {
		let resolve!: (objectUrl: string) => void;
		let reject!: (error: unknown) => void;
		const done = new Promise<string>((ok, fail) => {
			resolve = ok;
			reject = fail;
		});
		const entry: Entry = { url, urgency, seq: this.seq++, controller: null, resolve, reject };
		this.waiting.push(entry);
		this.pump();
		return {
			done,
			setUrgency: (next) => {
				entry.urgency = next;
				this.pump();
			},
			cancel: () => this.cancel(entry)
		};
	}

	private cancel(entry: Entry) {
		const at = this.waiting.indexOf(entry);
		if (at >= 0) this.waiting.splice(at, 1);
		if (this.loading.delete(entry)) {
			entry.controller?.abort();
			// Tiles leave the screen many at once (a scroll, a month taken off the page): the
			// places go out once all of them are cancelled, not to the next ones to leave.
			if (!this.pumpSoon) {
				this.pumpSoon = true;
				queueMicrotask(() => {
					this.pumpSoon = false;
					this.pump();
				});
			}
		}
	}

	/** Starts the most urgent while there is room. */
	private pump() {
		while (this.loading.size < this.max && this.waiting.length) {
			let best = 0;
			for (let i = 1; i < this.waiting.length; i++) {
				if (earlier(this.waiting[i], this.waiting[best])) best = i;
			}
			const [entry] = this.waiting.splice(best, 1);
			this.start(entry);
		}
	}

	private start(entry: Entry) {
		entry.controller = new AbortController();
		this.loading.add(entry);
		// Low, as the browser asks for images: the data of the page goes first.
		this.fetcher(entry.url, { signal: entry.controller.signal, priority: 'low' })
			.then(async (response) => {
				if (!response.ok) throw new Error(`HTTP ${response.status}`);
				return this.toObjectUrl(await response.blob());
			})
			.then(
				(objectUrl) => {
					// Cancelled just as it came: nobody takes it.
					if (this.loading.delete(entry)) entry.resolve(objectUrl);
					else this.revoke(objectUrl);
				},
				(error) => {
					if (this.loading.delete(entry)) entry.reject(error);
				}
			)
			.finally(() => this.pump());
	}
}

/** On screen before about to come on it; then in the order asked. */
function earlier(a: Entry, b: Entry): boolean {
	if (a.urgency !== b.urgency) return a.urgency === 'visible';
	return a.seq < b.seq;
}
