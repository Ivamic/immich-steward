// SPDX-License-Identifier: AGPL-3.0-or-later
// The scrubber dragged fast (D-310): nobody looks at the photos flying by, so the months coming on
// screen wait with their placeholders (the month's heading, the height of its photos) and are
// fetched and drawn once the drag stops or slows down. A slow drag shows them as it goes.

/** Farther than this part of a screen in one move of the pointer: fast. */
export const FAST_JUMP = 0.5;
/** Slow or still for this long: the drag has stopped. */
export const SETTLE_MS = 150;

export const scrubbing = $state({ fast: false });

let timer: ReturnType<typeof setTimeout> | undefined;

/** A move of the drag that scrolled the page by `jump` px. */
export function scrubbed(jump: number, screen: number): void {
	if (Math.abs(jump) < screen * FAST_JUMP) return;
	scrubbing.fast = true;
	clearTimeout(timer);
	timer = setTimeout(settled, SETTLE_MS);
}

/** The drag stopped (let go, or slow for a while). */
export function settled(): void {
	clearTimeout(timer);
	timer = undefined;
	scrubbing.fast = false;
}
