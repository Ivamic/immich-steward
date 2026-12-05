// SPDX-License-Identifier: AGPL-3.0-or-later
// A drop-down of a side panel shown beside the panel, over the page (the top layer of the
// browser's Popover API): a panel that scrolls cuts off nothing in it and does not grow. It
// stands at the height of its control, moved up as far as it must to stay in the window.

const GAP = 8;

/** Svelte action: `use:beside={anchor}`, the element is shown while it is in the page. */
export function beside(node: HTMLElement, anchor: HTMLElement | undefined) {
	let current = anchor;
	node.setAttribute('popover', 'manual');
	node.showPopover?.();

	function place() {
		if (!current) return;
		const at = current.getBoundingClientRect();
		// Beside the side panel the control is in, or beside the control itself.
		const edge = current.closest('aside')?.getBoundingClientRect().right ?? at.right;
		const width = node.offsetWidth;
		const height = node.offsetHeight;
		const left = Math.max(GAP, Math.min(edge + GAP, window.innerWidth - width - GAP));
		const top = Math.max(GAP, Math.min(at.top, window.innerHeight - height - GAP));
		node.style.left = `${left}px`;
		node.style.top = `${top}px`;
	}

	place();
	const sized = new ResizeObserver(place);
	sized.observe(node);
	window.addEventListener('resize', place);
	// Any scroll (the panel's, the page's) moves the control.
	window.addEventListener('scroll', place, true);

	return {
		update(next: HTMLElement | undefined) {
			current = next;
			place();
		},
		destroy() {
			sized.disconnect();
			window.removeEventListener('resize', place);
			window.removeEventListener('scroll', place, true);
			if (node.isConnected) node.hidePopover?.();
		}
	};
}
