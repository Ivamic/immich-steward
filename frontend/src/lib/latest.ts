// SPDX-License-Identifier: AGPL-3.0-or-later
// Only the answer to the last question counts.

/** Runs one request at a time: a new one gives up the one before. The promise of a request given
 * up never settles, so that neither its answer nor its error reaches the page. */
export class Latest {
	#current: AbortController | null = null;

	run<T>(ask: (signal: AbortSignal) => Promise<T>): Promise<T> {
		this.cancel();
		const mine = new AbortController();
		this.#current = mine;
		return new Promise((resolve, reject) => {
			ask(mine.signal).then(
				(answer) => {
					if (!mine.signal.aborted) resolve(answer);
				},
				(error) => {
					if (!mine.signal.aborted) reject(error);
				}
			);
		});
	}

	/** Gives up the request under way, if any: the page or the part of it has gone. */
	cancel() {
		this.#current?.abort();
		this.#current = null;
	}
}
