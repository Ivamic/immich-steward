<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The Day from the menu: opens the latest day with a photo without a location. -->
<script lang="ts">
	import { getLatestDay } from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { Latest } from '#lib/latest.js';
	import LoadError from '#lib/ui/LoadError.svelte';
	import { m } from '#lib/paraglide/messages.js';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';

	let none = $state(false);
	let error = $state<string | null>(null);
	const asked = new Latest();

	function find() {
		error = null;
		asked
			.run((signal) => getLatestDay(signal))
			.then(({ day }) => {
				if (day) goto(resolve('/day/[date]', { date: day }), { replaceState: true });
				else none = true;
			})
			.catch((e) => (error = errorMessage(e)));
	}
	// Left before the answer: it opens no day over the page the user went to.
	$effect(() => {
		find();
		return () => asked.cancel();
	});
</script>

<div class="latest">
	{#if error}
		<LoadError text={error} onretry={find} />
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
