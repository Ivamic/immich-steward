<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- When the header is too narrow (a phone, a narrow window), what does not fit goes into this
     menu: the account on top with signing out, the language and the theme, and on a phone the
     pages too. Which parts show
     is decided by the width alone, in the styles of the header. Closes on a click outside, on Esc
     and on going to a page. -->
<script lang="ts">
	import { LANGUAGE_NAMES } from '#lib/languages.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale, locales, setLocale, type Locale } from '#lib/paraglide/runtime.js';
	import { locked } from '#lib/locked.svelte.js';
	import ModeSwitcher from '#lib/ModeSwitcher.svelte';
	import ProblemMark from '#lib/ProblemMark.svelte';
	import type { ServerProblem } from '#lib/serverStatus.svelte.js';
	import ThemeSwitcher from '#lib/ThemeSwitcher.svelte';
	import BetaMark from '#lib/ui/BetaMark.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import { resolve } from '$app/paths';

	interface Page {
		href: string;
		label: string;
		current: boolean;
		/** A problem behind the page: a mark beside it, and on the menu button on a phone. */
		problem?: ServerProblem | null;
		/** Still being tried out. */
		beta?: boolean;
	}

	let {
		pages,
		about,
		user,
		onsignout,
		onunlock
	}: {
		pages: Page[];
		/** The address of the About page, after the language as in the header. */
		about: string;
		user: string;
		onsignout: () => void;
		/** Asks for the PIN code of the locked folder. */
		onunlock: () => void;
	} = $props();

	let open = $state(false);
	// The worst problem behind the pages, for the button: an error before a warning.
	const problem = $derived(
		pages.some((p) => p.problem === 'error')
			? 'error'
			: pages.some((p) => p.problem === 'warning')
				? 'warning'
				: null
	);
	let root: HTMLDivElement | undefined = $state();
	const current = getLocale();
	const letter = $derived(user.trim().charAt(0).toLocaleUpperCase() || '?');

	function closeOutside(event: PointerEvent) {
		if (open && root && !root.contains(event.target as Node)) open = false;
	}

	function closeOnEscape(event: KeyboardEvent) {
		if (!open || event.key !== 'Escape') return;
		event.preventDefault();
		open = false;
		root?.querySelector('button')?.focus();
	}
</script>

<svelte:window onpointerdown={closeOutside} onkeydown={closeOnEscape} />

<div class="st-headmenu" bind:this={root}>
	<button
		type="button"
		class="st-iconbtn"
		aria-haspopup="true"
		aria-expanded={open}
		aria-label={m.nav_menu()}
		title={m.nav_menu()}
		onclick={() => (open = !open)}
	>
		<Icon name="menu" size={18} />
	</button>
	{#if problem}<ProblemMark {problem} class="st-headmenu__mark" />{/if}
	{#if open}
		<div class="st-menu st-headmenu__panel">
			<div class="st-headmenu__user" title={user}>
				<span class="st-avatar" aria-hidden="true">{letter}</span>
				<span>{user}</span>
			</div>
			{#if locked.state && !locked.connected}
				<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- resolved, with the section -->
				<a
					class="st-menu__item"
					href="{resolve('/settings')}#locked"
					onclick={() => (open = false)}
				>
					<Icon name="lock" size={14} />
					<span class="st-menu__label">{m.locked_setup()}</span>
				</a>
			{:else if locked.connected}
				<button
					type="button"
					class="st-menu__item"
					onclick={() => {
						open = false;
						if (locked.open) locked.lock().catch(() => {});
						else onunlock();
					}}
				>
					<Icon name={locked.open ? 'lock-open' : 'lock'} size={14} />
					<span class="st-menu__label">{locked.open ? m.locked_close() : m.locked_open()}</span>
				</button>
			{/if}
			<button type="button" class="st-menu__item" onclick={onsignout}>
				<Icon name="log-out" size={14} />
				<span class="st-menu__label">{m.auth_sign_out()}</span>
			</button>
			<div class="st-menu__sep"></div>
			<nav class="st-headmenu__pages">
				<!-- eslint-disable svelte/no-navigation-without-resolve -- resolved by the layout -->
				{#each pages as page (page.href)}
					<a
						class="st-menu__item"
						href={page.href}
						aria-current={page.current ? 'page' : undefined}
						data-active={page.current}
						onclick={() => (open = false)}
					>
						<span class="st-menu__label"
							>{page.label}{#if page.beta}<BetaMark />{/if}</span
						>
						{#if page.problem}<ProblemMark problem={page.problem} />{/if}
					</a>
				{/each}
				<!-- eslint-enable svelte/no-navigation-without-resolve -->
				<div class="st-menu__sep"></div>
			</nav>
			<div class="st-menu__heading">{m.mode()}</div>
			<div class="st-headmenu__row">
				<ModeSwitcher />
			</div>
			<label class="st-menu__heading" for="st-headmenu-language">{m.language()}</label>
			<div class="st-input st-input--sm st-headmenu__row">
				<Icon name="languages" size={14} />
				<select
					id="st-headmenu-language"
					value={current}
					onchange={(event) => setLocale(event.currentTarget.value as Locale)}
				>
					{#each locales as locale (locale)}
						<option value={locale} lang={locale}>{LANGUAGE_NAMES[locale]}</option>
					{/each}
				</select>
			</div>
			<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- resolved by the layout -->
			<a class="st-menu__item" href={about} onclick={() => (open = false)}>
				<Icon name="info" size={14} />
				<span class="st-menu__label">{m.about_heading()}</span>
			</a>
			<div class="st-menu__heading">{m.theme()}</div>
			<div class="st-headmenu__row">
				<ThemeSwitcher />
			</div>
		</div>
	{/if}
</div>
