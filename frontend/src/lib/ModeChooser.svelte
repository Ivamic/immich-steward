<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The first visit asks how the app is used (D-271): one line on each mode; the choice is kept
     and the switch in the header changes it later. Closed without a choice, the mode stays. -->
<script lang="ts">
	import type { UiMode } from '#lib/api.js';
	import { mode } from '#lib/mode.svelte.js';
	import { m } from '#lib/paraglide/messages.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import Icon from '#lib/ui/Icon.svelte';

	const choices: {
		value: UiMode;
		icon: 'eye' | 'pencil';
		label: () => string;
		what: () => string;
	}[] = [
		{ value: 'view', icon: 'eye', label: m.mode_view, what: m.mode_choose_view },
		{ value: 'work', icon: 'pencil', label: m.mode_work, what: m.mode_choose_work }
	];

	const choose = (value: UiMode) => mode.set(value).catch(() => {});
</script>

<Dialog title={m.mode_choose_title()} onclose={() => choose(mode.current)}>
	<div class="choices">
		{#each choices as choice (choice.value)}
			<button
				type="button"
				class="st-btn st-btn--secondary st-btn--lg choice"
				onclick={() => choose(choice.value)}
			>
				<Icon name={choice.icon} size={20} />
				<span class="text">
					<span class="label">{choice.label()}</span>
					<span class="what">{choice.what()}</span>
				</span>
			</button>
		{/each}
	</div>
	<p class="note">{m.mode_choose_note()}</p>
</Dialog>

<style>
	.choices {
		display: grid;
		gap: var(--space-3);
	}
	.choice {
		justify-content: flex-start;
		gap: var(--space-3);
		height: auto;
		padding: var(--space-3) var(--space-4);
		text-align: start;
	}
	.text {
		display: grid;
		gap: var(--space-1);
	}
	.label {
		font-weight: 600;
	}
	.what {
		color: var(--color-text-muted);
		font-weight: 400;
		white-space: normal;
	}
	.note {
		margin: var(--space-3) 0 0;
		color: var(--color-text-muted);
		font-size: var(--text-sm);
	}
</style>
