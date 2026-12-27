<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<script lang="ts">
	import favicon from '#lib/assets/favicon.svg';
	import { ApiError, getMe, logout, whenServerProblem, whenSignedOut } from '#lib/api.js';
	import AccountMenu from '#lib/AccountMenu.svelte';
	import FestiveHat from '#lib/festive/FestiveHat.svelte';
	import HeaderMenu from '#lib/HeaderMenu.svelte';
	import { errorMessage } from '#lib/errors.js';
	import { bulkNotices } from '#lib/gallery/bulk.svelte.js';
	import { saves } from '#lib/saves.svelte.js';
	import LoadError from '#lib/ui/LoadError.svelte';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { session } from '#lib/session.svelte.js';
	import LanguageSwitcher from '#lib/LanguageSwitcher.svelte';
	import LockedButton from '#lib/LockedButton.svelte';
	import LockedPinDialog from '#lib/LockedPinDialog.svelte';
	import ModeChooser from '#lib/ModeChooser.svelte';
	import ProblemMark from '#lib/ProblemMark.svelte';
	import ModeSwitcher from '#lib/ModeSwitcher.svelte';
	import { mode } from '#lib/mode.svelte.js';
	import { locked } from '#lib/locked.svelte.js';
	import SaveNotices from '#lib/SaveNotices.svelte';
	import { serverStatus, type ServerProblem } from '#lib/serverStatus.svelte.js';
	import ThemeSwitcher from '#lib/ThemeSwitcher.svelte';
	import UpdateBadge from '#lib/UpdateBadge.svelte';
	import BetaMark from '#lib/ui/BetaMark.svelte';
	import Brand from '#lib/ui/Brand.svelte';
	import Icon from '#lib/ui/Icon.svelte';
	import Tooltip from '#lib/ui/Tooltip.svelte';
	import '#lib/styles/index.css';
	import { goto, onNavigate } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page, updated } from '$app/state';
	import { untrack } from 'svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	const loginPath = resolve('/login');
	const aboutPath = resolve('/about');

	$effect(() => {
		document.documentElement.lang = getLocale();
	});

	// Who is signed in could not be asked (the core is starting, or the network is away): said with
	// a retry, and asked again by itself. Only the core's own word leads to the sign-in page.
	const ASK_AGAIN_MS = 5000;
	let unasked = $state<string | null>(null);
	let askAgain: ReturnType<typeof setTimeout> | undefined;

	async function askWho() {
		clearTimeout(askAgain);
		try {
			session.user = await getMe();
		} catch (error) {
			if (!(error instanceof ApiError && error.status === 401)) {
				// Signed in meanwhile, on the sign-in page: nothing left to ask.
				if (session.checked) return;
				unasked = errorMessage(error);
				askAgain = setTimeout(askWho, ASK_AGAIN_MS);
				return;
			}
			session.user = null;
		}
		unasked = null;
		session.checked = true;
	}
	$effect(() => {
		untrack(askWho);
		return () => clearTimeout(askAgain);
	});

	// An old tab after an update of the server: the next page it opens is loaded anew. Not while
	// something is on its way to Immich, which the page here still shows and can undo.
	onNavigate(({ from, to }) => {
		if (!updated.current || !to || to.url.pathname === from?.url.pathname) return;
		if (saves.items.some((save) => save.phase === 'pending' || save.phase === 'saving')) return;
		if (bulkNotices.busy.size) return;
		location.href = to.url.href;
		// Nothing more is drawn here.
		return new Promise(() => {});
	});

	// A request finds the session over (it expired, or another tab signed in elsewhere): to the
	// sign-in page at once, rather than a page that only shows what it had.
	whenSignedOut(() => {
		if (session.checked) session.user = null;
	});

	/** The pages for anyone. */
	const open = $derived(page.url.pathname === loginPath || page.url.pathname === aboutPath);

	// Everything except the sign-in page and About (the license and the source code are for
	// anyone who reaches the app) requires a signed-in user. After signing in, back to the page.
	$effect(() => {
		if (session.checked && !session.user && !open) {
			const back = page.url.pathname + page.url.search;
			const next = back === resolve('/') ? '' : `?next=${encodeURIComponent(back)}`;
			// eslint-disable-next-line svelte/no-navigation-without-resolve -- loginPath is resolved
			goto(`${loginPath}${next}`);
		}
	});

	// An answer that tells of a problem of the server: its mark in the menu at once.
	whenServerProblem(() => serverStatus.refresh());

	// The state of the server while signed in, for the mark of Status in the menu: now and then,
	// the page itself looks again when opened.
	const SERVER_CHECK_MS = 5 * 60_000;
	$effect(() => {
		if (!session.user) return;
		serverStatus.refresh();
		const timer = setInterval(() => serverStatus.refresh(), SERVER_CHECK_MS);
		return () => clearInterval(timer);
	});

	// The pages of the work (groups) are not in the menu while looking at the library (D-254);
	// a link still opens them. Status is in both modes: the state of the server is no work.
	const allPages: {
		href: string;
		label: string;
		current: boolean;
		problem?: ServerProblem | null;
		/** Still being tried out: marked in the menu. */
		beta?: boolean;
	}[] = $derived([
		{ href: resolve('/'), label: m.nav_gallery(), current: page.route.id === '/' },
		{ href: resolve('/map'), label: m.nav_map(), current: page.route.id === '/map' },
		{
			href: resolve('/day'),
			label: m.nav_day(),
			current: page.route.id?.startsWith('/day') ?? false,
			beta: true
		},
		{
			href: resolve('/tracks'),
			label: m.nav_tracks(),
			current: page.route.id === '/tracks',
			beta: true
		},
		{ href: resolve('/albums'), label: m.nav_albums(), current: page.route.id === '/albums' },
		{
			href: resolve('/groups'),
			label: m.nav_groups(),
			current: page.route.id?.startsWith('/groups') ?? false
		},
		{
			href: resolve('/checks'),
			label: m.nav_checks(),
			current: page.route.id === '/checks',
			beta: true
		},
		{
			href: resolve('/status'),
			label: m.nav_status(),
			current: page.route.id === '/status',
			problem: serverStatus.problem
		},
		{
			href: resolve('/settings'),
			label: m.nav_settings(),
			current: page.route.id === '/settings'
		}
	]);
	const pages = $derived(
		allPages.filter((item) => !mode.viewing || !WORK_PAGES.includes(item.href))
	);
	// The title of the tab: the page, then the app. Set here only, so that it follows every
	// change of page (a title set by a page stayed after leaving it).
	const title = $derived.by(() => {
		const name =
			page.route.id === '/about' ? m.about_heading() : allPages.find((item) => item.current)?.label;
		return name ? `${name} · ${m.app_title()}` : m.app_title();
	});
	const WORK_PAGES: string[] = [
		resolve('/groups'),
		resolve('/checks'),
		resolve('/day'),
		resolve('/tracks')
	];

	// The mode of the account, while signed in.
	$effect(() => {
		if (session.user) mode.load();
	});

	// The locked folder, while signed in.
	$effect(() => {
		if (session.user) return locked.watch();
	});

	async function signOut() {
		await logout().catch(() => {});
		session.user = null;
	}
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>{title}</title>
</svelte:head>

<header class="st-header" class:st-header--menu={session.user}>
	<!-- Signed out, the logo leads back to the sign-in (from About), but is no link on it. -->
	<FestiveHat>
		<Brand
			href={session.user ? resolve('/') : page.url.pathname !== loginPath ? loginPath : undefined}
		/>
	</FestiveHat>
	{#if session.user}
		<nav class="st-header__nav">
			<!-- eslint-disable svelte/no-navigation-without-resolve -- resolved above -->
			{#each pages as item (item.href)}
				<a
					href={item.href}
					aria-current={item.current ? 'page' : undefined}
					title={item.beta ? m.beta_hint() : undefined}
				>
					<span
						>{item.label}{#if item.beta}<BetaMark />{/if}</span
					>
					{#if item.problem}<ProblemMark problem={item.problem} />{/if}
				</a>
			{/each}
			<!-- eslint-enable svelte/no-navigation-without-resolve -->
		</nav>
	{:else}
		<span class="tagline">{m.app_tagline()}</span>
	{/if}
	<div class="st-header__end">
		<!-- In the order of the mockup (D-303): the mode, the locked folder, the language, the theme,
		     About, the account. -->
		{#if session.user}
			<UpdateBadge />
			<div class="st-header__wide">
				<ModeSwitcher />
			</div>
			<span class="st-header__wide">
				<LockedButton onunlock={() => (locked.asking = true)} />
			</span>
		{/if}
		<div class="st-header__wide">
			<LanguageSwitcher />
		</div>
		<div class="st-header__wide">
			<ThemeSwitcher />
		</div>
		<Tooltip text={m.about_heading()} below>
			<a
				class="st-iconbtn st-header__wide st-header__about"
				href={aboutPath}
				aria-label={m.about_heading()}
				aria-current={page.route.id === '/about' ? 'page' : undefined}
			>
				<Icon name="info" size={16} />
			</a>
		</Tooltip>
		{#if session.user}
			<span class="st-header__wide">
				<AccountMenu name={session.user.name} onsignout={signOut} />
			</span>
		{/if}
		{#if session.user}
			<HeaderMenu
				{pages}
				about={aboutPath}
				user={session.user.name}
				onsignout={signOut}
				onunlock={() => (locked.asking = true)}
			/>
		{/if}
	</div>
</header>

<main
	class:wide={page.route.id === '/' ||
		page.route.id === '/map' ||
		page.route.id === '/checks' ||
		page.route.id === '/photo/[id]' ||
		page.route.id?.startsWith('/day') ||
		page.route.id?.startsWith('/groups')}
>
	{#if session.checked || (unasked && open)}
		<!-- Opening or closing the locked folder shows or hides its photos everywhere. -->
		{#key locked.version}
			{@render children()}
		{/key}
	{:else if unasked}
		<LoadError text={unasked} onretry={askWho} />
	{/if}
</main>

<SaveNotices />

{#if locked.asking}
	<LockedPinDialog onclose={() => (locked.asking = false)} />
{/if}

{#if session.user && mode.asking}
	<ModeChooser />
{/if}

<style>
	.tagline {
		color: var(--color-text-muted);
		font-size: var(--text-sm);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	main {
		max-width: 48rem;
		margin: 0 auto;
		padding: var(--space-6);
	}
	main.wide {
		max-width: none;
	}
</style>
