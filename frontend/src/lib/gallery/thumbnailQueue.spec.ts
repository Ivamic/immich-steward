// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { ThumbnailQueue } from './thumbnailQueue.js';

/** A server whose answers the test lets go one by one; it remembers what was asked and dropped. */
function server() {
	const asked: string[] = [];
	const dropped: string[] = [];
	const pending = new Map<string, () => void>();
	const fetcher = (url: string, init: { signal: AbortSignal }) =>
		new Promise<Response>((resolve, reject) => {
			asked.push(url);
			init.signal.addEventListener('abort', () => {
				dropped.push(url);
				reject(new DOMException('aborted', 'AbortError'));
			});
			pending.set(url, () => resolve(new Response(url)));
		});
	const answer = async (url: string) => {
		pending.get(url)!();
		// The answer, its body and the next start.
		await new Promise((resolve) => setTimeout(resolve, 10));
	};
	const revoked: string[] = [];
	const queue = new ThumbnailQueue(
		2,
		fetcher,
		() => `blob:${asked.length}`,
		(url) => revoked.push(url)
	);
	return { queue, asked, dropped, answer, revoked };
}

describe('thumbnails are fetched in order of need (D-299)', () => {
	it('fetches at most so many at a time, those on screen first', async () => {
		const { queue, asked, answer } = server();
		queue.request('a', 'near');
		queue.request('b', 'near');
		queue.request('c', 'near');
		queue.request('d', 'visible');
		expect(asked).toEqual(['a', 'b']);
		expect(queue.counts).toEqual({ loading: 2, waiting: 2 });

		await answer('a');
		// On screen goes ahead of what was asked for earlier.
		expect(asked).toEqual(['a', 'b', 'd']);
	});

	it('a thumbnail that comes on screen goes ahead of the others', async () => {
		const { queue, asked, answer } = server();
		queue.request('a', 'near');
		queue.request('b', 'near');
		queue.request('c', 'near');
		const late = queue.request('d', 'near');
		late.setUrgency('visible');
		await answer('a');
		expect(asked).toEqual(['a', 'b', 'd']);
	});

	it('one cancelled before its turn is never asked for', async () => {
		const { queue, asked, answer } = server();
		queue.request('a', 'visible');
		queue.request('b', 'visible');
		queue.request('c', 'near').cancel();
		queue.request('d', 'near');
		await answer('a');
		expect(asked).toEqual(['a', 'b', 'd']);
	});

	it('one cancelled while it loads is dropped, and its place goes to the next', async () => {
		const { queue, asked, dropped } = server();
		const a = queue.request('a', 'visible');
		queue.request('b', 'visible');
		queue.request('c', 'visible');
		a.cancel();
		expect(dropped).toEqual(['a']);
		await Promise.resolve();
		expect(asked).toEqual(['a', 'b', 'c']);
		expect(queue.counts).toEqual({ loading: 2, waiting: 0 });
	});

	it('tiles that leave together give their places to none of them', async () => {
		const { queue, asked } = server();
		const leaving = ['a', 'b', 'c', 'd'].map((url) => queue.request(url, 'visible'));
		queue.request('e', 'near');
		for (const ticket of leaving) ticket.cancel();
		await Promise.resolve();
		expect(asked).toEqual(['a', 'b', 'e']);
	});

	it('gives the image, and an error when the server refuses', async () => {
		const asked: string[] = [];
		const queue = new ThumbnailQueue(
			2,
			async (url) => {
				asked.push(url);
				return new Response('x', { status: url === 'bad' ? 502 : 200 });
			},
			() => 'blob:1'
		);
		await expect(queue.request('good', 'visible').done).resolves.toBe('blob:1');
		await expect(queue.request('bad', 'visible').done).rejects.toThrow('HTTP 502');
		expect(queue.counts).toEqual({ loading: 0, waiting: 0 });
	});
});
