// SPDX-License-Identifier: AGPL-3.0-or-later
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { FAST_JUMP, SETTLE_MS, scrubbed, scrubbing, settled } from './scrubbing.svelte.js';

describe('scrubbing', () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => {
		settled();
		vi.useRealTimers();
	});

	it('a slow drag is not fast', () => {
		scrubbed(800 * FAST_JUMP - 1, 800);
		expect(scrubbing.fast).toBe(false);
	});

	it('a jump of half a screen is fast, until the drag settles', () => {
		scrubbed(-800 * FAST_JUMP, 800);
		expect(scrubbing.fast).toBe(true);
		vi.advanceTimersByTime(SETTLE_MS - 1);
		scrubbed(2000, 800);
		vi.advanceTimersByTime(SETTLE_MS - 1);
		expect(scrubbing.fast).toBe(true);
		vi.advanceTimersByTime(1);
		expect(scrubbing.fast).toBe(false);
	});

	it('letting go settles at once', () => {
		scrubbed(2000, 800);
		settled();
		expect(scrubbing.fast).toBe(false);
	});
});
