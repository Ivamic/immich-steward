<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- Notices about saved locations: countdown with cancel, then result with undo or retry. Also
     the actions on several photos chosen in the gallery (turning them, marking them). -->
<script lang="ts">
	import { bulkNotices } from '#lib/gallery/bulk.svelte.js';
	import { m } from '#lib/paraglide/messages.js';
	import { saves, type Save } from '#lib/saves.svelte.js';
	import Icon from '#lib/ui/Icon.svelte';

	let now = $state(Date.now());
	let expanded = $state(false);

	// When saving fast, only the newest notice is shown (and failures, which need attention);
	// the rest are one click away.
	let open = $derived(saves.items.filter((item) => !item.hidden));
	let shown = $derived(
		expanded
			? open
			: open.filter((item, index) => item.phase === 'failed' || index === open.length - 1)
	);
	let hidden = $derived(open.length - shown.length);
	let bulk = $derived(bulkNotices.items.filter((item) => !item.hidden));

	$effect(() => {
		if (open.length <= 1) expanded = false;
	});

	/** The newest one stands for those folded behind it: they go with it. */
	function close(save: Save) {
		if (hidden && save.phase !== 'failed') saves.hideAll();
		else saves.hide(save.key);
	}

	$effect(() => {
		if (!saves.items.some((item) => item.phase === 'pending')) return;
		const timer = setInterval(() => (now = Date.now()), 250);
		return () => clearInterval(timer);
	});

	function text(save: Save): string {
		const file = save.fileName;
		switch (save.phase) {
			case 'pending': {
				const seconds = Math.max(1, Math.ceil((save.sendAt - now) / 1000));
				return m.save_pending({ file, seconds: String(seconds) });
			}
			case 'saving':
				return m.save_saving({ file });
			case 'saved':
				return m.save_saved({ file });
			case 'undone':
				return m.save_undone({ file });
			case 'failed':
				return m.save_failed({ file, error: save.error ?? '' });
		}
	}

	/** For a batch: the photos left as they were. */
	function note(save: Save): string | null {
		if (save.phase === 'saved' && (save.skipped || save.skippedPartner)) {
			const notes = [];
			if (save.skipped) notes.push(m.save_skipped_located({ count: save.skipped }));
			if (save.skippedPartner) notes.push(m.save_skipped_partner({ count: save.skippedPartner }));
			return notes.join(' · ');
		}
		if (save.phase === 'undone' && save.kept) return m.save_kept({ count: save.kept });
		return null;
	}
</script>

<svelte:window onpagehide={() => saves.flush()} />

{#if open.length || bulk.length}
	<div class="notices" role="status" aria-live="polite">
		{#each bulk as notice (notice.key)}
			<div
				class="st-toast"
				class:st-toast--saved={notice.phase === 'done'}
				class:st-toast--failed={notice.phase === 'failed'}
			>
				<span class="st-toast__icon">
					{#if notice.phase === 'running'}
						<span class="st-spin"><Icon name="loader-circle" /></span>
					{:else if notice.phase === 'done'}
						<span class="st-draw"><Icon name="circle-check" /></span>
					{:else}
						<Icon name="circle-alert" />
					{/if}
				</span>
				<span class="st-toast__text">
					{notice.text}
					{#if notice.progress}
						<progress
							class="progress"
							max={Math.max(1, notice.progress.total)}
							value={notice.progress.done}
						></progress>
					{/if}
					{#each notice.details as detail (detail)}<span class="error">{detail}</span>{/each}
				</span>
				<span class="st-toast__actions">
					{#if notice.phase === 'done' && notice.undo}
						<button
							type="button"
							class="st-btn st-btn--sm"
							onclick={() => bulkNotices.runUndo(notice.key)}>{m.save_undo()}</button
						>
					{/if}
					<button
						type="button"
						class="st-iconbtn st-iconbtn--sm"
						aria-label={notice.phase === 'running' ? m.notice_hide() : m.save_dismiss()}
						title={notice.phase === 'running' ? m.notice_hide() : m.save_dismiss()}
						onclick={() => bulkNotices.hide(notice.key)}
					>
						<Icon name="x" />
					</button>
				</span>
			</div>
		{/each}
		{#if hidden || expanded}
			<button type="button" class="st-btn st-btn--sm" onclick={() => (expanded = !expanded)}>
				<Icon name={expanded ? 'chevron-down' : 'chevron-up'} size={14} />
				{expanded ? m.save_notices_fewer() : m.save_notices_more({ count: String(hidden) })}
			</button>
		{/if}
		{#each shown as save (save.key)}
			<div
				class="st-toast"
				class:st-toast--saved={save.phase === 'saved'}
				class:st-toast--failed={save.phase === 'failed'}
			>
				<span class="st-toast__icon">
					{#if save.phase === 'pending'}
						<Icon name="clock" />
					{:else if save.phase === 'saving'}
						<span class="st-spin"><Icon name="loader-circle" /></span>
					{:else if save.phase === 'saved'}
						<!-- The check is drawn once: the one playful moment of the app. -->
						<span class="st-draw"><Icon name="circle-check" /></span>
					{:else if save.phase === 'failed'}
						<Icon name="circle-alert" />
					{:else}
						<Icon name="undo-2" />
					{/if}
				</span>
				<span class="st-toast__text">
					{text(save)}
					{#if note(save)}<span class="error">{note(save)}</span>{/if}
					{#if save.error && save.phase !== 'failed'}<span class="error">{save.error}</span>{/if}
				</span>
				<span class="st-toast__actions">
					{#if save.phase === 'pending'}
						<button type="button" class="st-btn st-btn--sm" onclick={() => saves.cancel(save.key)}
							>{m.save_cancel()}</button
						>
					{:else if save.phase === 'failed'}
						<button type="button" class="st-btn st-btn--sm" onclick={() => saves.send(save.key)}
							>{m.save_retry()}</button
						>
					{:else if save.phase === 'saved' && save.canUndo}
						<button type="button" class="st-btn st-btn--sm" onclick={() => saves.undo(save.key)}
							>{m.save_undo()}</button
						>
					{/if}
					<button
						type="button"
						class="st-iconbtn st-iconbtn--sm"
						aria-label={save.phase === 'pending' || save.phase === 'saving'
							? m.save_hide()
							: m.save_dismiss()}
						title={save.phase === 'pending' || save.phase === 'saving'
							? m.save_hide()
							: m.save_dismiss()}
						onclick={() => close(save)}
					>
						<Icon name="x" />
					</button>
				</span>
			</div>
		{/each}
	</div>
{/if}

<style>
	.notices {
		/* Bottom left, over the empty corner of the map: away from the suggestions the user
		   picks from on the right. */
		position: fixed;
		left: var(--space-4);
		bottom: var(--space-4);
		z-index: var(--z-toast);
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		align-items: flex-start;
		width: min(28rem, calc(100vw - 2rem));
	}
	.st-toast {
		width: 100%;
	}
	.st-spin,
	.st-draw {
		display: inline-flex;
	}
	.error {
		display: block;
		color: var(--color-text-muted);
	}
	.progress {
		display: block;
		width: 100%;
		height: 4px;
		margin-top: var(--space-1-5);
		border: none;
		border-radius: var(--radius-full);
		background: var(--color-border);
		accent-color: var(--color-accent);
		appearance: none;
		overflow: hidden;
	}
	.progress::-webkit-progress-bar {
		background: var(--color-border);
	}
	.progress::-webkit-progress-value {
		background: var(--color-accent);
		transition: width var(--motion-base) var(--ease-out);
	}
	.progress::-moz-progress-bar {
		background: var(--color-accent);
	}
</style>
