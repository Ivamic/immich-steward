<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The page was called Library before 0.3.2: old bookmarks go to Status. -->
<script lang="ts">
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';

	$effect(() => {
		goto(resolve('/status'), { replaceState: true });
	});
</script>
