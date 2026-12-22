<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  A page that could not be opened: no such address, or its code could not be read (the server is
  away, or was updated under an open tab).
-->
<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
</script>

{#if page.status === 404}
	<EmptyState icon="triangle-alert" title={m.error_page_missing()}>
		<a class="st-btn st-btn--primary" href={resolve('/')}>{m.error_page_gallery()}</a>
	</EmptyState>
{:else}
	<EmptyState icon="triangle-alert" title={m.error_page_title()} text={m.error_page_text()}>
		<button type="button" class="st-btn st-btn--primary" onclick={() => location.reload()}>
			<Icon name="refresh-cw" size={14} />
			{m.error_page_reload()}
		</button>
	</EmptyState>
{/if}
