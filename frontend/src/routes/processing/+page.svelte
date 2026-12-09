<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The page was called Processing before 0.18: old bookmarks and links go to Status. -->
<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';

	$effect(() => {
		goto(resolve('/status'), { replaceState: true });
	});
</script>
