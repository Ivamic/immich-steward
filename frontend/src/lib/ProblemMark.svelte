<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The mark of a problem behind a menu item (the server, on Status): an error or a warning. -->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import type { ServerProblem } from '#lib/serverStatus.svelte.js';
	import Icon from '#lib/ui/Icon.svelte';

	let { problem, class: extra = '' }: { problem: ServerProblem; class?: string } = $props();

	const text = $derived(problem === 'error' ? m.nav_problem_error() : m.nav_problem_warning());
</script>

<span
	class="st-navmark st-navmark--{problem} {extra}"
	role="img"
	aria-label={text}
	title={text}
	data-problem={problem}
>
	<Icon name={problem === 'error' ? 'circle-alert' : 'triangle-alert'} size={12} />
</span>
