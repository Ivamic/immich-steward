<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- What else shows the place of the point, under the map of the photo card: the street-level
     images of other people (D-244) or the account's own photos near the point (D-318). One at a
     time, switched by the buttons at the start of the row and remembered for the account. -->
<script lang="ts">
	import type { Direction } from '#lib/api.js';
	import { accountSettings } from '#lib/accountSettings.svelte.js';
	import type { LatLon } from '#lib/coords.js';
	import type { StreetMark } from '#lib/map/markers.js';
	import { m } from '#lib/paraglide/messages.js';
	import BetaBadge from '#lib/ui/BetaBadge.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import NearbyStrip from './NearbyStrip.svelte';
	import StreetStrip from './StreetStrip.svelte';

	let {
		assetId,
		point,
		photo,
		withoutPartners = false,
		active = $bindable(null),
		marks = $bindable([]),
		onpick,
		ondirection
	}: {
		assetId: string | null;
		point: LatLon | null;
		photo: string | null;
		/** The photos of partners are left out for this photo (D-269). */
		withoutPartners?: boolean;
		/** The image or photo picked, also on the map. */
		active?: string | null;
		/** What the map shows of the one switched on. */
		marks?: StreetMark[];
		/** "Put the point here", with the way the image looks when it is known. */
		onpick: (point: LatLon, direction: Direction | null) => void;
		ondirection?: (direction: Direction) => void;
	} = $props();

	accountSettings.load();
	const street = $derived(accountSettings.values.street_shown);
	const nearby = $derived(accountSettings.values.nearby_shown && !street);

	function show(which: 'street' | 'nearby') {
		const on = which === 'street' ? !street : !nearby;
		void accountSettings.set({
			street_shown: which === 'street' && on,
			nearby_shown: which === 'nearby' && on
		});
	}
</script>

{#snippet switcher()}
	<span class="switch">
		<button
			type="button"
			class="st-btn st-btn--sm"
			class:st-btn--secondary={street}
			class:st-btn--ghost={!street}
			aria-pressed={street}
			title={m.street_toggle_hint()}
			onclick={() => show('street')}
		>
			<Icon name="camera" size={14} />
			{m.street_toggle()}
		</button>
		<button
			type="button"
			class="st-btn st-btn--sm"
			class:st-btn--secondary={nearby}
			class:st-btn--ghost={!nearby}
			aria-pressed={nearby}
			title={m.nearby_toggle_hint()}
			onclick={() => show('nearby')}
		>
			<Icon name="images" size={14} />
			{m.nearby_toggle()}
		</button>
		<BetaBadge />
	</span>
{/snippet}

{#if nearby}
	<NearbyStrip
		{assetId}
		{point}
		{photo}
		{withoutPartners}
		bind:active
		bind:marks
		onpick={(at) => onpick(at, null)}
		{switcher}
	/>
{:else}
	<StreetStrip {assetId} {point} {photo} bind:active bind:marks {onpick} {ondirection} {switcher} />
{/if}

<style>
	.switch {
		display: inline-flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1);
	}
</style>
