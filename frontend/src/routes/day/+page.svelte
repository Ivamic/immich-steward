<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The Day from the menu: opens the latest day with a photo without a location. -->
<script lang="ts">
	import { getLatestDay } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';

	let none = $state(false);
	let error = $state<string | null>(null);

	$effect(() => {
		getLatestDay()
			.then(({ day }) => {
				if (day) goto(resolve('/day/[date]', { date: day }), { replaceState: true });
				else none = true;
			})
			.catch((e) => (error = errorMessage(e)));
	});
</script>

<div class="latest">
	{#if error}
		<p role="alert">{error}</p>
	{:else if none}
		<p>{m.day_none_without()}</p>
	{/if}
</div>

<style>
	.latest {
		padding: var(--space-4);
		color: var(--color-text-muted);
	}
</style>
