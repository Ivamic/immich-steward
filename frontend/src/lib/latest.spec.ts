// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { Latest } from './latest.js';

/** A request answered by hand. */
function question<T>() {
	let answer!: (value: T) => void;
	let fail!: (error: unknown) => void;
	let signal!: AbortSignal;
	const ask = (given: AbortSignal) => {
		signal = given;
		return new Promise<T>((resolve, reject) => {
			answer = resolve;
			fail = reject;
		});
	};
	return {
		ask,
		answer: (v: T) => answer(v),
		fail: (e: unknown) => fail(e),
		aborted: () => signal.aborted
	};
}

const settled = () => new Promise((done) => setTimeout(done));

describe('Latest', () => {
	it('passes on the answer and the error of a request alone', async () => {
		const latest = new Latest();
		await expect(latest.run(async () => 1)).resolves.toBe(1);
		await expect(latest.run(async () => Promise.reject(new Error('no')))).rejects.toThrow('no');
	});

	it('gives up the request before: neither its answer nor its error comes', async () => {
		const latest = new Latest();
		const seen: string[] = [];
		const [a, b, c] = [question<string>(), question<string>(), question<string>()];
		for (const q of [a, b, c])
			latest.run(q.ask).then(
				(v) => seen.push(v),
				() => seen.push('error')
			);
		expect([a.aborted(), b.aborted(), c.aborted()]).toEqual([true, true, false]);
		c.answer('c');
		a.answer('a');
		b.fail(new Error('late'));
		await settled();
		expect(seen).toEqual(['c']);
	});

	it('says nothing after it was cancelled', async () => {
		const latest = new Latest();
		const seen: string[] = [];
		const a = question<string>();
		latest.run(a.ask).then((v) => seen.push(v));
		latest.cancel();
		a.answer('a');
		await settled();
		expect(a.aborted()).toBe(true);
		expect(seen).toEqual([]);
	});
});
