<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  Photo card in three columns that fill the window: the map (always in view), a panel to pick
  the location with the actions and the suggestions, and the reference column. Only the panels
  scroll. On medium screens the panel and the reference column share one column with tabs, the
  photo on top of the place, above the coordinates; on small ones everything is stacked. Narrow column: reference information as it is now (photo, details, current location, history).
-->
<script lang="ts">
	import {
		ApiError,
		forgetDirection,
		setDirection,
		getAsset,
		getMapConfig,
		getPhotoGroup,
		getSuggestions,
		isComparing,
		isPending,
		markPhotos,
		restorePhotos,
		rotateInImmich,
		runModule,
		setDateMark,
		setPlaceMark,
		setReview,
		setSelectionLocation,
		getDownloadAllowed,
		originalUrl,
		thumbnailUrl,
		undoLocation,
		videoUrl,
		type AssetDetail,
		type AssetItem,
		type Candidate,
		type Direction,
		type GalleryFilter,
		type MapConfig,
		type ModuleSuggestions,
		type Region,
		type DateMark,
		type PlaceMark,
		type ReviewStatus,
		type Turn,
		compareDetailsAgain,
		undoTimeWrite,
		writeFixedDate
	} from '#lib/api.js';
	import { formatDelta } from '#lib/suggestions/format.js';
	import AlbumPicker from '#lib/albums/AlbumPicker.svelte';
	import { albumGalleryQuery, takeOutOfAlbum } from '#lib/albums/albums.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import DateMarkDialog from '#lib/gallery/DateMarkDialog.svelte';
	import PlaceMarkDialog from '#lib/gallery/PlaceMarkDialog.svelte';
	import PlacePrecision from '#lib/gallery/PlacePrecision.svelte';
	import { placeMarkLabel } from '#lib/gallery/placeMark.js';
	import { dateMarkText } from '#lib/gallery/dateMark.js';
	import { formatCoordinates, metersBetween, parseCoordinates, type LatLon } from '#lib/coords.js';
	import { errorMessage } from '#lib/errors.js';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import { locked } from '#lib/locked.svelte.js';
	import PauseBar from '#lib/PauseBar.svelte';
	import { backPath } from '#lib/backTo.js';
	import { directionText } from '#lib/direction.js';
	import PlaceLookups from '#lib/street/PlaceLookups.svelte';
	import type { StreetMark } from '#lib/map/markers.js';
	import { atPhoto, filterFromUrl, filterToUrl, timelineAt } from '#lib/gallery/filter.js';
	import { mode } from '#lib/mode.svelte.js';
	import SelectionLocation from '#lib/gallery/SelectionLocation.svelte';
	import { galleryChanged, galleryChanges } from '#lib/gallery/selection.svelte.js';
	import KeysDialog from '#lib/KeysDialog.svelte';
	import GeocoderSearch from '#lib/map/GeocoderSearch.svelte';
	import MapView from '#lib/map/MapView.svelte';
	import PhotoViewer from '#lib/PhotoViewer.svelte';
	import SphereView from '#lib/SphereView.svelte';
	import { shortcutKey } from '#lib/keys.js';
	import RegionPicker from '#lib/RegionPicker.svelte';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { saves } from '#lib/saves.svelte.js';
	import { cameraFilter } from '#lib/suggestions/cameraFilter.svelte.js';
	import {
		displayedModules,
		hiddenModules,
		cameraName,
		numberCandidates,
		PART_KEY_MODULE,
		visibleSuggestions
	} from '#lib/suggestions/format.js';
	import SuggestionList from '#lib/suggestions/SuggestionList.svelte';
	import { Latest } from '#lib/latest.js';
	import Icon from '#lib/ui/Icon.svelte';
	import LoadError from '#lib/ui/LoadError.svelte';
	import Kbd from '#lib/ui/Kbd.svelte';
	import Tooltip from '#lib/ui/Tooltip.svelte';
	import type { Highlight } from '#lib/suggestions/highlight.js';
	import GoogleMapsMenu from '#lib/GoogleMapsMenu.svelte';
	import CopyButton from '#lib/ui/CopyButton.svelte';
	import { onDestroy, onMount, tick, untrack } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import { LIVE_PATH } from '#lib/gallery/mediaIcons.js';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';

	const id = $derived(page.params.id ?? '');
	const filter = $derived(filterFromUrl(page.url.searchParams, mode.current));
	const query = $derived(filterToUrl(filter));
	// Opened from a group: the way back goes there, also after stepping through other photos.
	const fromGroup = $derived(page.url.searchParams.get('group'));
	const groupView = $derived.by((): '' | `?${string}` => {
		const view = page.url.searchParams.get('view');
		return view ? `?view=${encodeURIComponent(view)}` : '';
	});
	// Opened from the map: back to the same place of it (its position, as the map keeps it).
	const fromMap = $derived(page.url.searchParams.get('map'));
	// Opened from a folder: back there.
	const fromFolder = $derived(page.url.searchParams.get('folder'));
	// Opened from turned photos, the trash or the candidates: back there.
	const fromPage = $derived(page.url.searchParams.get('from'));
	const pageBack = $derived(backPath(fromPage));
	// Opened from the Day on the map: back to that day.
	const fromDay = $derived.by(() => {
		const day = page.url.searchParams.get('day');
		return day && /^\d{4}-\d{2}-\d{2}$/.test(day) ? day : null;
	});
	const stepQuery = $derived.by((): `?${string}` => {
		if (pageBack) return `${query}&from=${encodeURIComponent(fromPage ?? '')}`;
		if (fromMap) return `${query}&map=${encodeURIComponent(fromMap)}`;
		if (fromDay) return `${query}&day=${fromDay}`;
		if (fromFolder) return `${query}&folder=${encodeURIComponent(fromFolder)}`;
		if (!fromGroup) return query;
		const view = groupView ? `&${groupView.slice(1)}` : '';
		return `${query}&group=${encodeURIComponent(fromGroup)}${view}`;
	});
	// Else back to the gallery at the photo shown now (after stepping through others, too).
	const backUrl = $derived(
		pageBack
			? resolve(pageBack)
			: fromMap
				? resolve(`/map${query}&map=${encodeURIComponent(fromMap)}`)
				: fromDay
					? resolve('/day/[date]', { date: fromDay })
					: fromFolder
						? resolve('/groups/folders/[id]', { id: fromFolder })
						: fromGroup
							? resolve(`/groups/[id]${groupView}`, { id: fromGroup })
							: resolve(`/${atPhoto(query, id)}`)
	);

	// The gallery is named; any other page the photo was opened from, not.
	const backLabel = $derived(
		pageBack || fromMap || fromDay || fromFolder || fromGroup
			? m.photo_back_there()
			: m.photo_back()
	);

	/** The photo as last read. While the next one is on its way it is still the one before, so that
	 * nothing jumps: only for showing. What works on a photo takes `ready`. */
	let asset = $state<AssetDetail | null>(null);
	/** The photo of the address, once read: the only one to change. */
	const ready = $derived(asset?.id === id ? asset : null);

	/** Shows the photo as an answer gave it, unless the user has gone on to another one. */
	function show(result: AssetDetail) {
		if (result.id === id) asset = result;
	}

	// The photo takes long to come: what is known of the one before fades, its buttons rest.
	// Later than most answers, so that stepping through photos does not flicker.
	const SLOW_MS = 300;
	let late = $state(false);
	$effect(() => {
		if (ready) return;
		const timer = setTimeout(() => (late = true), SLOW_MS);
		return () => {
			clearTimeout(timer);
			late = false;
		};
	});
	let groups = $state<Awaited<ReturnType<typeof getPhotoGroup>> | null>(null);
	let mapConfig = $state<MapConfig | null>(null);
	let error = $state<string | null>(null);
	// The photo itself could not be read: said with the button to ask again.
	let unread = $state<string | null>(null);
	// A photo of the locked folder while it is closed: nothing of it is shown, only the way in.
	let lockedClosed = $state(false);
	let busy = $state(false);
	let picked = $state<LatLon | null>(null);
	let coordinatesText = $state('');
	let coordinatesInput = $state<HTMLInputElement>();
	let currentCoords = $state<HTMLElement>();
	let coordinatesInvalid = $state(false);
	let mapView = $state<ReturnType<typeof MapView>>();
	// Street-level images near the point (D-244): the one picked, and the images on the map.
	let streetActive = $state<string | null>(null);
	let streetMarks = $state<StreetMark[]>([]);
	// Which way the camera looked, from the street-level image the point was put on: saved with
	// the location (D-245).
	let pendingDirection = $state<Direction | null>(null);
	// The cone on the map: at the point put, else at the location of the photo; the direction
	// that comes with the point, else the one kept.
	const cone = $derived.by(() => {
		const at = picked ?? current;
		const shown = (picked && pendingDirection) || asset?.direction;
		return at && shown
			? { ...at, heading: shown.heading, accuracy: shown.accuracy, faded: directionDropped }
			: null;
	});
	// The point put far from the place of the photo: saved there, the direction kept goes (the
	// core drops it, D-246), as it was found at the old place.
	const MOVED_FAR_M = 100;
	// Worked out when read: `current` is declared further down.
	const directionDropped = $derived.by(() =>
		Boolean(
			picked &&
			!pendingDirection &&
			asset?.direction &&
			current &&
			metersBetween(current, picked) > MOVED_FAR_M
		)
	);

	async function takeTheDirection(direction: Direction) {
		if (!ready || busy) return;
		busy = true;
		try {
			show(await setDirection(ready.id, direction, filter));
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
	async function forgetTheDirection() {
		if (!ready || busy) return;
		busy = true;
		try {
			show(await forgetDirection(ready.id, filter));
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
	let viewerOpen = $state(false);
	let albumOpen = $state(false);
	// The album to take the photo out of, while asking whether to; and why it failed.
	let leaving = $state<{ id: string; name: string } | null>(null);
	let leaveError = $state('');
	let leaveBusy = $state(false);
	let keysOpen = $state(false);
	// The module to choose a part of the photo for, and the part to start from (FR-35).
	let partPicker = $state<{ module: string; region: Region | null } | null>(null);
	// The part outlined on the photo while its suggestions are hovered.
	let shownPart = $state<Region | null>(null);
	// How the user turned the photo here (not in Immich); back to 0 on another photo.
	let turn = $state<Turn>(0);
	// Outcome of the last rotation saved to Immich.
	let rotationNotice = $state<string | null>(null);
	const version = $derived(asset?.version ?? null);
	let suggestions = $state<ModuleSuggestions[]>([]);
	let suggestionsLoading = $state(false);

	const current = $derived<LatLon | null>(
		asset?.latitude != null && asset.longitude != null
			? { lat: asset.latitude, lon: asset.longitude }
			: null
	);
	const clockFormat = $derived(
		new Intl.DateTimeFormat(getLocale(), {
			dateStyle: 'long',
			timeStyle: 'medium',
			// Local wall-clock time arrives without a zone: show it exactly as it is.
			timeZone: 'UTC'
		})
	);
	const takenAt = $derived(asset ? clockFormat.format(new Date(asset.local_taken_at + 'Z')) : '');
	/** Immich moved the camera clock to the zone of the location (D-322): its time, and zone. */
	const immichShows = $derived(
		asset?.immich_local_at
			? m.photo_clock_moved({
					time: clockFormat.format(new Date(asset.immich_local_at + 'Z')),
					zone: asset.time_zone ?? ''
				})
			: null
	);
	// The time Steward wrote with the shift of the clock (D-322, 3b), being put back.
	let timeUndoing = $state(false);
	async function undoTimeWritten() {
		const of = ready;
		if (!of?.time_write_id) return;
		timeUndoing = true;
		try {
			await undoTimeWrite({ write_id: of.time_write_id });
			// The core puts it back in a moment: the card once it has.
			for (let i = 0; i < 30; i++) {
				await new Promise((done) => setTimeout(done, 1000));
				const found = await getAsset(of.id, filter);
				if (
					found.written_shift_s !== of.written_shift_s ||
					found.time_write_id !== of.time_write_id ||
					i === 29
				) {
					show(found);
					break;
				}
			}
		} catch (e) {
			error = errorMessage(e);
		} finally {
			timeUndoing = false;
		}
	}
	/** The date set right written in Immich by its button (D-335); the card once it is. */
	async function writeDate() {
		const of = ready;
		if (!of?.date_fixed_writable) return;
		timeUndoing = true;
		try {
			await writeFixedDate(of.id);
			for (let i = 0; i < 30; i++) {
				await new Promise((done) => setTimeout(done, 1000));
				const found = await getAsset(of.id, filter);
				if (found.time_write_id !== of.time_write_id || i === 29) {
					show(found);
					break;
				}
			}
		} catch (e) {
			error = errorMessage(e);
		} finally {
			timeUndoing = false;
		}
	}
	const camera = $derived(
		cameraName(asset?.camera_make ?? null, asset?.camera_model ?? null) || m.photo_no_camera()
	);
	// Modules whose weak suggestions the user unfolded; kept while moving between photos.
	let unfolded = $state<string[]>([]);
	// Hidden modules (Settings page) shown in the card anyway; kept while moving between photos.
	let revealed = $state<string[]>([]);
	// The suggestion under the pointer, in the list or on the map.
	let highlight = $state<Highlight | null>(null);
	// Medium screens: which of the two side panels is shown.
	let tab = $state<'place' | 'info'>('place');
	/** Medium screens (the styles below): the photo goes on top of the place, not into a tab. */
	const medium = new MediaQuery('(min-width: 50.0625rem) and (max-width: 80rem)');
	// A video plays in the card. It is not turned: Immich cannot save that, and the card alone
	// gains nothing from it.
	const playable = $derived(asset?.type === 'VIDEO');
	// Its original, saved by the browser under its name (D-311); the key may lack the permission.
	let downloadable = $state<{ allowed: boolean; permission: string } | null>(null);
	onMount(() => {
		getDownloadAllowed()
			.then((answer) => (downloadable = answer))
			.catch(() => (downloadable = null));
	});
	const canDownload = $derived(!!asset && !asset.partner && !lockedClosed);

	function download() {
		if (!canDownload || !downloadable?.allowed) return;
		const link = document.createElement('a');
		link.href = originalUrl(id);
		link.download = '';
		link.click();
	}

	// The photos of its Immich stack (D-312): the others without a location can take this one's.
	const stack = $derived(asset?.stack ?? []);
	const stackUnplaced = $derived(stack.filter((f) => f.id !== id && !f.has_location));
	let stackSaving = $state(false);
	let stackSaved = $state<number | null>(null);
	$effect(() => {
		void id;
		stackSaved = null;
	});

	async function placeTheStack() {
		const of = ready;
		if (!of || of.latitude == null || of.longitude == null) return;
		stackSaving = true;
		try {
			const ids = stackUnplaced.map((f) => f.id);
			const done = await setSelectionLocation(ids, { lat: of.latitude, lon: of.longitude }, false);
			if (of.id === id) stackSaved = done.written;
			galleryChanged();
			show(await getAsset(of.id, filter));
		} catch (e) {
			error = errorMessage(e);
		} finally {
			stackSaving = false;
		}
	}

	// A Live Photo: its moving part plays over the photo, from its button (D-311).
	const live = $derived(asset?.live === true && asset.type === 'IMAGE');
	let moving = $state(false);
	$effect(() => {
		void id;
		moving = false;
	});
	// A 360 degree photo is shown as a sphere (D-305), unless the user chose to see it flat (kept
	// by the browser) or the sphere could not be drawn.
	const FLAT_KEY = 'steward.sphere-flat';
	let sphereFlat = $state(rememberedFlat());
	let sphereFailed = $state(false);
	const spherical = $derived(asset?.spherical === true && asset.type === 'IMAGE');
	const asSphere = $derived(spherical && !sphereFlat && !sphereFailed);
	function rememberedFlat(): boolean {
		try {
			return globalThis.localStorage?.getItem(FLAT_KEY) === '1';
		} catch {
			return false;
		}
	}
	function setFlat(value: boolean) {
		sphereFlat = value;
		try {
			globalThis.localStorage?.setItem(FLAT_KEY, value ? '1' : '0');
		} catch {
			// private mode: for this page only
		}
	}
	$effect(() => {
		void id;
		sphereFailed = false;
	});
	// On a phone the details of the photo are folded under the map; elsewhere always shown.
	let factsOpen = $state(false);
	const listed = $derived(displayedModules(suggestions, revealed));
	const shown = $derived(visibleSuggestions(listed, unfolded));
	const numbered = $derived(numberCandidates(shown));
	const pending = $derived(ready ? saves.pendingFor(ready.id) : undefined);
	const changedAt = new Intl.DateTimeFormat(getLocale(), {
		dateStyle: 'medium',
		timeStyle: 'short'
	});
	const place = $derived([asset?.city, asset?.state, asset?.country].filter(Boolean).join(', '));
	// A partner's photo (D-269): only to look at, whatever the mode; nothing of it is changed.
	const partner = $derived(asset?.partner ?? null);
	const looking = $derived(mode.viewing || partner !== null);

	// Apart from the photo: the card works without it.
	$effect(() => {
		const asked = id;
		groups = null;
		getPhotoGroup(asked)
			.then((answer) => {
				if (asked === id) groups = answer;
			})
			.catch(() => {});
	});

	$effect(() => {
		getMapConfig()
			.then((config) => (mapConfig = config))
			.catch((e) => (error = errorMessage(e)));
	});

	// Only another photo or filter loads the card again: what `load` reads on the way (the camera
	// filter, the saves waiting to be sent) must not, or every notice would reload it.
	$effect(() => {
		const assetId = id;
		const currentFilter = filter;
		untrack(() => load(assetId, currentFilter));
	});

	// A save sent from the notices (after the card moved on) may concern the photo shown now. Any
	// other photo saved may be its neighbor in time: the suggestions are fetched again (the map
	// stays where it is, the picked point too).
	$effect(() => {
		const changed = saves.changed;
		if (!changed) return;
		if (changed.assetId === untrack(() => id)) untrack(() => load(id, filter));
		else if (untrack(() => asset)) untrack(() => fetchSuggestions(id));
	});

	/** Locations of other photos saved a moment ago: they are time neighbors at once. */
	function pendingOthers(assetId: string) {
		return saves.pendingPoints.filter((p) => p.assetId !== assetId);
	}

	// A save of another photo queued, cancelled or sent: the neighbors change.
	const pendingKey = $derived(JSON.stringify(pendingOthers(id)));
	let seenPending = '';
	$effect(() => {
		const key = pendingKey;
		if (key === seenPending) return;
		seenPending = key;
		if (untrack(() => asset)) untrack(() => fetchSuggestions(id));
	});

	// Cameras excluded or included again: recompute the suggestions of this photo.
	$effect(() => {
		void cameraFilter.excluded;
		void cameraFilter.sameOnly;
		void cameraFilter.withoutPartners;
		if (untrack(() => asset)) untrack(() => fetchSuggestions(id));
	});

	// Photos changed elsewhere on the page (e.g. an undo in a notice took it out of an album):
	// the card shows the photo as it is now.
	let seenChanges = galleryChanges.count;
	$effect(() => {
		const count = galleryChanges.count;
		if (count === seenChanges) return;
		seenChanges = count;
		untrack(refresh);
	});

	/** The photo as it is now, in place of what is shown of it; one on its way comes as it is. */
	function refresh() {
		const of = ready;
		if (!of) return;
		getAsset(of.id, filter)
			.then(show)
			.catch((e) => {
				if (of.id === id) error = errorMessage(e);
			});
	}

	/** Back in this tab (e.g. after fixing a neighbor in another one): bring the data up to date. */
	function onvisibilitychange() {
		if (document.visibilityState !== 'visible' || !ready) return;
		refresh();
		fetchSuggestions(id);
	}

	// Counts the finished looks for a result: each one starts the wait for the next. Without it
	// the looking stopped after the first answer that changed nothing (unchanged results are not
	// assigned, see setSuggestions), and a job longer than a couple of seconds showed its result
	// only after the page was loaded again.
	let polls = $state(0);

	// While a worker module is queued or running, look for its result every few seconds.
	$effect(() => {
		void polls;
		if (!suggestions.some((block) => isPending(block) || isComparing(block))) return;
		const assetId = id;
		const timer = setTimeout(() => {
			fetchSuggestions(assetId)
				.catch(() => {})
				.finally(() => (polls += 1));
		}, 2000);
		return () => clearTimeout(timer);
	});

	function setSuggestions(assetId: string, result: ModuleSuggestions[]) {
		// The user may have moved on to another photo meanwhile. Unchanged results are kept as they
		// are, so that polling does not redraw the map (and close an open preview).
		if (assetId === id && JSON.stringify(result) !== JSON.stringify(suggestions)) {
			suggestions = result;
		}
	}

	/** Forgets the comparisons of details of the photo and compares it again now. */
	async function compareAgain() {
		if (!ready) return;
		const assetId = ready.id;
		try {
			setSuggestions(assetId, await compareDetailsAgain(assetId));
		} catch (e) {
			error = errorMessage(e);
		}
	}

	async function run(module: string, region: Region | null = null) {
		if (!ready) return;
		const assetId = ready.id;
		try {
			setSuggestions(
				assetId,
				await runModule(
					assetId,
					module,
					cameraFilter.excluded,
					region,
					cameraFilter.sameOnly,
					turn,
					cameraFilter.withoutPartners === assetId
				)
			);
		} catch (e) {
			error = errorMessage(e);
		}
	}

	// R: a part of the photo (of the preview frame of a video) for GeoCLIP, starting from the part
	// chosen last time.
	function pickPart() {
		if (!ready) return;
		const block = suggestions.find((s) => s.module === PART_KEY_MODULE && s.region);
		// One part at a time: wait until the run on the last one is over.
		if (block && isPending(block)) return;
		startPart(PART_KEY_MODULE, block?.region ?? null);
	}

	/** The last part is a start only when it was chosen on the photo turned as it is now. */
	function startPart(module: string, region: Region | null) {
		const block = suggestions.find((s) => s.module === module && s.region);
		partPicker = { module, region: block?.turn === turn ? region : null };
	}

	/** Saves the rotation to Immich; the photo then comes from Immich rotated. */
	async function saveRotation() {
		if (!ready || busy || !turn) return;
		busy = true;
		rotationNotice = null;
		const before = ready;
		try {
			const saved = await rotateInImmich(before.id, turn, filter);
			// Turned meanwhile, the next photo keeps its own turn.
			if (saved.id !== id) return;
			show(saved);
			turn = 0;
			shownPart = null;
			rotationNotice =
				saved.version !== before.version
					? m.photo_rotation_saved()
					: m.photo_rotation_saved_later();
			fetchSuggestions(saved.id);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	function resetRotation() {
		turn = 0;
		shownPart = null;
	}

	function rotate(by: 90 | -90) {
		if (playable) return;
		rotationNotice = null;
		turn = ((((turn + by) % 360) + 360) % 360) as Turn;
		shownPart = null;
	}

	let suggestionsAsked = new AbortController();
	let suggestionsOf = '';
	onDestroy(() => suggestionsAsked.abort());

	function fetchSuggestions(assetId: string): Promise<ModuleSuggestions[]> {
		// A partner's photo has none: nothing of it is the account's to find (D-269).
		if (untrack(() => asset?.id === assetId && asset.partner)) return Promise.resolve([]);
		// Those of a photo left are given up.
		if (suggestionsOf !== assetId) {
			suggestionsAsked.abort();
			suggestionsAsked = new AbortController();
			suggestionsOf = assetId;
		}
		const { signal } = suggestionsAsked;
		suggestionsLoading = true;
		const found = getSuggestions(
			assetId,
			cameraFilter.excluded,
			cameraFilter.sameOnly,
			pendingOthers(assetId),
			cameraFilter.withoutPartners === assetId,
			signal
		).then((result) => {
			setSuggestions(assetId, result);
			return result;
		});
		found
			.catch((e) => {
				if (signal.aborted) return;
				// Not the account's photo: the card itself tells (a partner's, or none at all).
				if (!(e instanceof ApiError && e.code === 'asset_not_found')) error = errorMessage(e);
			})
			.finally(() => {
				if (!signal.aborted) suggestionsLoading = false;
			});
		return found;
	}

	// The window of the place, in View (D-254).
	let placeOpen = $state(false);

	/** The photo of the card as the window of the place of several photos takes it. */
	function asItem(detail: AssetDetail): AssetItem {
		return {
			id: detail.id,
			local_taken_at: detail.local_taken_at,
			type: detail.type,
			file_name: detail.file_name,
			has_location: detail.latitude != null,
			geoclip_confident: false,
			similar_confident: false,
			nearby: null,
			width: detail.width,
			height: detail.height,
			camera_make: detail.camera_make,
			camera_model: detail.camera_model,
			version: detail.version ?? null,
			locked: detail.locked
		};
	}

	// The card changed its layout (View / Work): the map is another size now. After the new
	// layout is drawn, it is fitted to it and centered on the place of the photo (D-254).
	let seenViewing = untrack(() => looking);
	$effect(() => {
		const viewing = looking;
		if (viewing === seenViewing) return;
		seenViewing = viewing;
		void tick().then(() =>
			requestAnimationFrame(() => {
				const place =
					asset?.latitude != null && asset.longitude != null
						? { lat: asset.latitude, lon: asset.longitude }
						: null;
				mapView?.relayout(place);
			})
		);
	});

	const photoAsked = new Latest();
	onDestroy(() => photoAsked.cancel());

	// The windows over the card are of the photo they were opened for.
	$effect(() => {
		void id;
		albumOpen = false;
		leaving = null;
		placing = false;
		dating = false;
		placeOpen = false;
		partPicker = null;
	});

	function load(assetId: string, currentFilter: GalleryFilter) {
		error = null;
		unread = null;
		lockedClosed = false;
		picked = null;
		turn = 0;
		rotationNotice = null;
		coordinatesText = '';
		coordinatesInvalid = false;
		suggestions = [];
		// Partners left out for another photo count again here.
		if (cameraFilter.withoutPartners !== assetId) cameraFilter.withoutPartners = null;
		const located = photoAsked
			.run((signal) => getAsset(assetId, currentFilter, signal))
			.then((result) => {
				show(result);
				return result.latitude != null && result.longitude != null
					? { lat: result.latitude, lon: result.longitude }
					: null;
			});
		const suggested = fetchSuggestions(assetId);
		located
			.then(async (point) => {
				if (point) {
					mapView?.flyTo(point);
					return;
				}
				// No location yet: show the suggestions and the photos around them; without any,
				// the map stays where it was (neighbors are usually close).
				const found = await suggested.catch(() => null);
				if (found && assetId === id) mapView?.fitTo(suggestionPoints(found));
			})
			.catch((e) => {
				if (assetId !== id) return;
				// Nothing of the photo before is shown beside this one.
				if (!ready) asset = null;
				if (e instanceof ApiError && e.code === 'locked_closed') lockedClosed = true;
				else unread = errorMessage(e);
			});
	}

	/** What to fit the map to: the suggestions as shown (with their circles) and the neighbors. */
	function suggestionPoints(modules: ModuleSuggestions[]) {
		return visibleSuggestions(displayedModules(modules, revealed), unfolded).flatMap((module) => [
			...module.candidates.map((c) => ({
				lat: c.latitude,
				lon: c.longitude,
				radius_m: c.radius_m
			})),
			...module.track.filter((p) => p.role).map((p) => ({ lat: p.latitude, lon: p.longitude }))
		]);
	}

	function locate(module: string, candidate: Candidate) {
		mapView?.fitTo([
			{ lat: candidate.latitude, lon: candidate.longitude, radius_m: candidate.radius_m }
		]);
		highlight = { module, rank: candidate.rank, from: 'map' };
	}

	function choose(candidate: Candidate) {
		pick({ lat: candidate.latitude, lon: candidate.longitude });
	}

	function pick(point: LatLon) {
		// A point put by other means: the way a street-level image looked no longer applies.
		pendingDirection = null;
		picked = point;
		coordinatesText = formatCoordinates(point);
		coordinatesInvalid = false;
	}

	function clearPicked() {
		pendingDirection = null;
		picked = null;
		coordinatesText = '';
	}

	function applyCoordinatesText() {
		const point = parseCoordinates(coordinatesText);
		coordinatesInvalid = point === null && coordinatesText.trim() !== '';
		if (point) {
			pick(point);
			mapView?.flyTo(point);
		}
	}

	function open(targetId: string | null | undefined) {
		if (targetId) goto(resolve(`/photo/[id]${stepQuery}`, { id: targetId }));
	}

	/** Marks the photo as showing no sign of a place, or takes its own mark off: other photos
	 * get their place from it no more (or again); its suggestions follow at once. */
	async function setNoSign(on: boolean) {
		if (!ready || busy) return;
		const assetId = ready.id;
		busy = true;
		try {
			await (on ? markPhotos([assetId]) : restorePhotos([assetId]));
			const answer = await getPhotoGroup(assetId);
			if (assetId === id) groups = answer;
			fetchSuggestions(assetId);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	// The window of the word on the date (D-320).
	let dating = $state(false);
	let datingError = $state<string | null>(null);

	// How exact the place about to be saved is, and the window to change that of the saved one
	// (D-321). Exact for each new photo.
	let pickedMark = $state<PlaceMark | null>(null);
	$effect(() => {
		void id;
		pickedMark = null;
	});
	let placing = $state(false);
	let placingError = $state<string | null>(null);

	async function savePlaceMark(mark: PlaceMark | null) {
		if (!ready || busy) return;
		busy = true;
		placingError = null;
		try {
			show(await setPlaceMark(ready.id, mark, filter));
			placing = false;
		} catch (e) {
			placingError = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	async function saveDateMark(mark: DateMark | null, fixedAt: string | null) {
		if (!ready || busy) return;
		busy = true;
		datingError = null;
		try {
			show(await setDateMark(ready.id, mark, filter, fixedAt));
			dating = false;
		} catch (e) {
			datingError = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	async function review(status: ReviewStatus) {
		if (!ready || busy || ready.review_status === status) return;
		busy = true;
		try {
			const updated = await setReview(ready.id, status, filter);
			if (updated.id !== id) return;
			// The photo may have left the filtered list: go on to the next one (FR-39).
			if (status !== 'new' && updated.next_id) open(updated.next_id);
			else show(updated);
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	/** Queues the write (it can be cancelled for a few seconds) and moves on (FR-39). */
	function save() {
		if (!ready || !picked) return;
		if (picked.lat === 0 && picked.lon === 0) {
			error = m.error_location_null_island();
			return;
		}
		saves.schedule(ready.id, ready.file_name, picked, pendingDirection, pickedMark);
		if (ready.next_id) open(ready.next_id);
		else clearPicked();
	}

	async function undo() {
		if (!ready || busy) return;
		busy = true;
		try {
			const undone = await undoLocation(ready.id, filter);
			if (undone.id !== id) return;
			show(undone);
			if (undone.latitude != null && undone.longitude != null) {
				mapView?.flyTo({ lat: undone.latitude, lon: undone.longitude });
			}
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}

	// The control last pressed with the mouse: it keeps the focus, but Enter should still save.
	let pointerControl: Element | null = null;

	function onpointerdown(event: PointerEvent) {
		pointerControl = (event.target as HTMLElement).closest('button, a');
	}

	function onkeydown(event: KeyboardEvent) {
		if (event.key === 'Tab') pointerControl = null;
		// The viewer and the windows handle their own keys (Esc closes them).
		if (viewerOpen || partPicker || keysOpen || albumOpen || leaving) return;
		// Any other window over the card (a street-level image, the details of a similar photo):
		// its arrows step through its own images, Esc closes it, not the card.
		if (document.querySelector('dialog[open]')) return;
		if (event.ctrlKey || event.metaKey || event.altKey) return;
		// A focused player keeps its own keys (arrows seek, space plays).
		if ((event.target as HTMLElement).closest('input, textarea, select, video')) return;
		const actions: Record<string, () => void> = {
			enter: save,
			arrowleft: () => open(ready?.previous_id),
			arrowright: () => open(ready?.next_id),
			escape: () => goto(backUrl),
			n: () => review('not_applicable'),
			s: () => review('skipped'),
			u: () => review('new'),
			z: () => (viewerOpen = true),
			a: () => (albumOpen = !!ready),
			r: pickPart,
			'[': () => rotate(-90),
			']': () => rotate(90),
			'?': () => (keysOpen = true)
		};
		// Shift + D downloads the original, as in Immich.
		if (event.shiftKey) actions.d = download;
		// Looking at the library (D-254): the keys of the work on the place do nothing; on a
		// partner's photo (D-269), no key changes anything.
		if (looking) {
			for (const work of ['enter', 'n', 's', 'u', 'r']) delete actions[work];
		}
		if (partner !== null) {
			for (const change of ['a', '[', ']']) delete actions[change];
		}
		const key = shortcutKey(event);
		const suggestion = looking ? undefined : numbered.find((item) => String(item.key) === key);
		if (suggestion) {
			event.preventDefault();
			// Shift + number: show the suggestion on the map (and its row in the list), without
			// picking it, as a click on its row does.
			if (event.shiftKey) locate(suggestion.module.key, suggestion.candidate);
			else choose(suggestion.candidate);
			return;
		}
		// Enter on a button or link reached with the keyboard belongs to that control.
		const control = (event.target as HTMLElement).closest('button, a');
		if (key === 'enter' && control && control !== pointerControl) return;
		const action = actions[key];
		if (action) {
			event.preventDefault();
			action();
		}
	}
</script>

<svelte:window {onkeydown} {onpointerdown} />
<svelte:document {onvisibilitychange} />

<!-- Fills the window under the header: the card takes what the bars above it leave. -->
<div class="page" class:late>
	<nav class="toolbar" class:bare={lockedClosed}>
		<Tooltip text={backLabel} keys="Esc" below>
			<a class="st-iconbtn" href={backUrl} aria-label={backLabel}>
				<Icon name="arrow-left" size={18} />
			</a>
		</Tooltip>
		{#if asset}
			<div class="title">
				<strong>{asset.file_name}</strong>
				<span
					>{takenAt}{#if immichShows}<Tooltip text={m.photo_clock_moved_hint()} below
							><em class="date-mark">&nbsp;· {immichShows}</em></Tooltip
						>{:else if asset.time_zone}&nbsp;({asset.time_zone}){/if}{#if asset.date_fixed_from}<Tooltip
							text={m.photo_date_fixed_from({
								time: clockFormat.format(new Date(asset.date_fixed_from + 'Z'))
							})}
							below
							><em class="date-mark"
								>&nbsp;<Icon name="pencil" size={12} />
								{dateMarkText(asset.date_mark)}</em
							></Tooltip
						>{:else if asset.date_mark}<em class="date-mark"
							>&nbsp;· {dateMarkText(asset.date_mark)}</em
						>{/if}</span
				>
				{#if asset.date_fixed_from && !asset.partner && !mode.viewing}
					<!-- The date set right (D-335): in Immich by this button, undone from here. -->
					<span class="written">
						{#if asset.time_write_id}
							{m.photo_date_written()}
							<button
								type="button"
								class="st-btn st-btn--sm"
								disabled={timeUndoing || late}
								onclick={undoTimeWritten}
							>
								<Icon name="rotate-ccw" size={14} />{m.photo_time_written_undo()}
							</button>
						{:else if asset.date_fixed_writable}
							<button
								type="button"
								class="st-btn st-btn--sm"
								title={m.photo_date_write_hint({ time: takenAt })}
								disabled={timeUndoing || late}
								onclick={writeDate}
							>
								<Icon name="cloud-upload" size={14} />{m.photo_date_write()}
							</button>
						{/if}
					</span>
				{/if}
				{#if asset.written_shift_s != null && !asset.partner}
					<span class="written">
						{m.photo_time_written({ shift: formatDelta(asset.written_shift_s) })}
						{#if asset.time_write_id && !mode.viewing}
							<button
								type="button"
								class="st-btn st-btn--sm"
								disabled={timeUndoing || late}
								onclick={undoTimeWritten}
							>
								<Icon name="rotate-ccw" size={14} />{m.photo_time_written_undo()}
							</button>
						{/if}
					</span>
				{/if}
			</div>
			{#if !mode.viewing && !asset.partner}
				<Tooltip text={m.date_mark_open()} below>
					<button
						type="button"
						class="st-iconbtn st-iconbtn--sm"
						aria-label={m.date_mark_open()}
						aria-pressed={!!asset.date_mark}
						onclick={() => {
							datingError = null;
							dating = true;
						}}
					>
						<Icon name="calendar" size={16} />
					</button>
				</Tooltip>
			{/if}
			{#if !mode.viewing}
				<!-- The Day on the map of the photo (D-319): every camera of that day on one time. -->
				<Tooltip text={m.photo_open_day()} below>
					<a
						class="st-iconbtn st-iconbtn--sm"
						href={resolve('/day/[date]', { date: asset.local_taken_at.slice(0, 10) })}
						aria-label={m.photo_open_day()}
					>
						<Icon name="route" size={16} />
					</a>
				</Tooltip>
			{/if}
		{/if}
		<span class="spacer"></span>
		<Tooltip text={m.photo_previous()} keys="←" below>
			<button
				type="button"
				class="st-btn st-btn--sm"
				disabled={!asset?.previous_id || late}
				onclick={() => open(ready?.previous_id)}
			>
				<Icon name="chevron-left" />
				{m.photo_previous()}
			</button>
		</Tooltip>
		<Tooltip text={m.photo_next()} keys="→" below>
			<button
				type="button"
				class="st-btn st-btn--sm"
				disabled={!asset?.next_id || late}
				onclick={() => open(ready?.next_id)}
			>
				{m.photo_next()}
				<Icon name="chevron-right" />
			</button>
		</Tooltip>
		{#if partner === null}
			<!-- A partner's photo is not in the account's timeline. -->
			<Tooltip text={m.photo_timeline_hint()} below>
				<a
					class="st-btn st-btn--sm"
					href={resolve(`/${timelineAt(id, { archived: asset?.archived, locked: asset?.locked })}`)}
				>
					<Icon name="calendar" size={14} />
					{m.photo_timeline()}
				</a>
			</Tooltip>
		{/if}
		<Tooltip text={m.photo_keys()} keys="?" below>
			<button
				type="button"
				class="st-iconbtn keys"
				aria-label={m.photo_keys()}
				onclick={() => (keysOpen = true)}
			>
				<Icon name="keyboard" size={18} />
			</button>
		</Tooltip>
		{#if canDownload}
			<Tooltip
				text={downloadable && !downloadable.allowed
					? m.selection_download_not_allowed({ permission: downloadable.permission })
					: m.photo_download()}
				keys="Shift+D"
				below
			>
				<button
					type="button"
					class="st-iconbtn"
					aria-label={m.selection_download()}
					disabled={!downloadable?.allowed}
					onclick={download}
				>
					<Icon name="download" size={18} />
				</button>
			</Tooltip>
		{/if}
		{#if asset?.immich_url}
			<Tooltip text={m.photo_open_in_immich()} below>
				<!-- eslint-disable svelte/no-navigation-without-resolve -- external link -->
				<a
					class="st-iconbtn"
					href={asset.immich_url}
					target="_blank"
					rel="noopener"
					aria-label={m.photo_open_in_immich()}
				>
					<Icon name="external-link" size={18} />
				</a>
				<!-- eslint-enable svelte/no-navigation-without-resolve -->
			</Tooltip>
		{/if}
	</nav>

	<PauseBar />

	{#if lockedClosed}
		<EmptyState icon="lock" title={m.locked_photo_title()} text={m.locked_photo_text()}>
			<button type="button" class="st-btn st-btn--primary" onclick={() => (locked.asking = true)}>
				<Icon name="lock-open" size={14} />
				{m.locked_open()}
			</button>
		</EmptyState>
	{:else}
		{#if unread}
			<LoadError text={unread} onretry={() => load(id, filter)} />
		{:else if error}
			<p class="error" role="alert">{error}</p>
		{/if}

		{#snippet preview()}
			<figure class="preview">
				{#if playable}
					{#key id}
						<!-- Videos of a library have no captions to offer. -->
						<!-- svelte-ignore a11y_media_has_caption -->
						<video
							class="player"
							controls
							playsinline
							preload="metadata"
							poster={thumbnailUrl(id, 'preview', 0, version)}
							src={videoUrl(id)}
						></video>
					{/key}
				{:else if asSphere}
					<div class="sphere-stage">
						<img src={thumbnailUrl(id, 'preview', 0, version)} alt="" />
						{#key id}
							<!-- Turning slowly at first, so that it is seen to be a sphere. -->
							<SphereView
								src={thumbnailUrl(id, 'preview', 0, version)}
								label={asset?.file_name ?? ''}
								spin
								onerror={() => (sphereFailed = true)}
							/>
						{/key}
					</div>
				{:else}
					<button
						type="button"
						class="zoom"
						aria-label={m.photo_zoom()}
						onclick={() => (viewerOpen = true)}
					>
						<span class="framed">
							<!-- Re-created for each photo and turn, so that the new one fades in. -->
							{#key `${id}:${turn}`}
								<img
									src={thumbnailUrl(id, 'preview', turn, version)}
									alt={asset?.file_name ?? ''}
								/>
							{/key}
							{#if moving && turn === 0}
								<video
									class="motion"
									src={videoUrl(id)}
									autoplay
									muted
									playsinline
									aria-hidden="true"
									onended={() => (moving = false)}
									onerror={() => (moving = false)}
								></video>
							{/if}
							{#if shownPart}
								<span
									class="part"
									style:left="{shownPart.x * 100}%"
									style:top="{shownPart.y * 100}%"
									style:width="{shownPart.w * 100}%"
									style:height="{shownPart.h * 100}%"
								></span>
							{/if}
						</span>
					</button>
				{/if}
				{#if !playable}
					<div class="tools">
						{#if partner === null}
							<div class="st-glass group">
								<Tooltip text={m.photo_turn_left()} keys="[">
									<button
										type="button"
										class="st-iconbtn st-iconbtn--sm"
										aria-label={m.photo_turn_left()}
										onclick={() => rotate(-90)}
									>
										<Icon name="rotate-ccw" />
									</button>
								</Tooltip>
								<Tooltip text={m.photo_turn_right()} keys="]">
									<button
										type="button"
										class="st-iconbtn st-iconbtn--sm"
										aria-label={m.photo_turn_right()}
										onclick={() => rotate(90)}
									>
										<Icon name="rotate-cw" />
									</button>
								</Tooltip>
							</div>
						{/if}
						<div class="st-glass group">
							{#if live && turn === 0}
								<Tooltip text={m.photo_play_live()}>
									<button
										type="button"
										class="st-iconbtn st-iconbtn--sm"
										aria-label={m.photo_play_live()}
										aria-pressed={moving}
										onclick={() => (moving = !moving)}
									>
										<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
											<path fill="currentColor" d={LIVE_PATH} />
										</svg>
									</button>
								</Tooltip>
							{/if}
							{#if spherical && !sphereFailed}
								{@const label = sphereFlat ? m.photo_as_sphere() : m.photo_as_flat()}
								<Tooltip text={label}>
									<button
										type="button"
										class="st-iconbtn st-iconbtn--sm"
										aria-label={label}
										aria-pressed={!sphereFlat}
										onclick={() => setFlat(!sphereFlat)}
									>
										<Icon name={sphereFlat ? 'globe' : 'image'} />
									</button>
								</Tooltip>
							{/if}
							<Tooltip text={m.photo_zoom()} keys="Z">
								<button
									type="button"
									class="st-iconbtn st-iconbtn--sm"
									aria-label={m.photo_zoom()}
									onclick={() => (viewerOpen = true)}
								>
									<Icon name="maximize-2" />
								</button>
							</Tooltip>
						</div>
					</div>
				{/if}
			</figure>
			{#if stack.length > 1}
				<!-- Its Immich stack (D-312): the photos glued to it, each opens its card. -->
				<section class="stack" aria-label={m.photo_stack({ count: stack.length })}>
					<h3>
						<Icon name="layers" size={14} />
						{m.photo_stack({ count: stack.length })}
					</h3>
					<div class="frames">
						{#each stack as frame (frame.id)}
							<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- resolved -->
							<a
								href={resolve(`/photo/[id]${stepQuery}`, { id: frame.id })}
								class:current={frame.id === id}
								aria-current={frame.id === id ? 'page' : undefined}
								title={frame.primary
									? `${frame.file_name} · ${m.photo_stack_primary()}`
									: frame.file_name}
							>
								<img
									src={thumbnailUrl(frame.id, 'thumbnail', 0, frame.version)}
									alt={frame.file_name}
								/>
								{#if frame.has_location}
									<span class="located" role="img" aria-label={m.photo_stack_located()}>
										<Icon name="map-pin" size={11} strokeWidth={2.5} />
									</span>
								{/if}
								{#if frame.primary}<span class="primary" aria-hidden="true">1</span>{/if}
							</a>
						{/each}
					</div>
					{#if !looking && asset?.latitude != null && stackUnplaced.length && partner === null}
						<button
							type="button"
							class="st-btn st-btn--sm"
							title={m.photo_stack_place_hint()}
							disabled={stackSaving || late}
							onclick={placeTheStack}
						>
							<Icon name="map-pin" size={14} />
							{m.photo_stack_place({ count: stackUnplaced.length })}
						</button>
					{/if}
					{#if stackSaved}<p class="stack-saved" role="status">
							{m.photo_stack_placed({ count: stackSaved })}
						</p>{/if}
				</section>
			{/if}
		{/snippet}

		<div class="card" class:show-info={tab === 'info'} class:view={looking}>
			{#if looking}
				<!-- Looking at the library (D-254): the photo first and large. -->
				<div class="photo">{@render preview()}</div>
			{/if}
			<!-- The map with the street-level images under it, in one cell of the card. -->
			<div class="map-area">
				<div class="map">
					{#if mapConfig}
						<MapView
							bind:this={mapView}
							styleUrl={mapConfig.style_url}
							styleUrlDark={mapConfig.style_url_dark}
							sources={mapConfig.sources}
							auto={mapConfig.auto}
							{current}
							{picked}
							suggestions={looking ? [] : shown}
							onpick={(point) => {
								if (!looking) pick(point);
							}}
							{highlight}
							onhighlight={(h) => (highlight = h)}
							scrollingPage
							streets={streetMarks}
							onstreet={(key) => (streetActive = key)}
							direction={cone}
						/>
					{/if}
				</div>
				{#if !looking}
					<PlaceLookups
						assetId={asset?.id ?? null}
						withoutPartners={!!asset && cameraFilter.withoutPartners === asset.id}
						point={picked ?? current}
						photo={asset ? thumbnailUrl(id, 'preview', turn, version) : null}
						bind:active={streetActive}
						bind:marks={streetMarks}
						ondirection={takeTheDirection}
						onpick={(point, direction) => {
							pick(point);
							pendingDirection = direction;
							mapView?.flyTo(point);
						}}
					/>
				{/if}
			</div>

			<div class="tabs st-tabs" role="tablist">
				<button
					type="button"
					role="tab"
					aria-selected={tab === 'place'}
					onclick={() => (tab = 'place')}>{m.photo_tab_place()}</button
				>
				<button
					type="button"
					role="tab"
					aria-selected={tab === 'info'}
					onclick={() => (tab = 'info')}>{m.photo_tab_info()}</button
				>
			</div>

			<section class="panel">
				{#if medium.current && !looking}{@render preview()}{/if}
				<!-- Stays in view: only the search and the suggestions below scroll. -->
				<div class="pinned">
					{#if asset}
						<label
							class="point st-input st-input--mono"
							class:picked
							data-invalid={coordinatesInvalid}
							title={m.photo_coordinates()}
						>
							<Icon name="locate-fixed" />
							<input
								type="text"
								bind:this={coordinatesInput}
								bind:value={coordinatesText}
								placeholder={m.photo_coordinates()}
								aria-label={m.photo_coordinates()}
								aria-invalid={coordinatesInvalid}
								onchange={applyCoordinatesText}
								onkeydown={(e) => e.key === 'Enter' && applyCoordinatesText()}
							/>
							{#if picked}
								<CopyButton
									text={formatCoordinates(picked)}
									label={m.copy_coordinates()}
									onfailed={() => coordinatesInput?.select()}
								/>
								<GoogleMapsMenu at={picked} />
								<button
									type="button"
									class="st-iconbtn st-iconbtn--sm"
									aria-label={m.photo_clear()}
									title={m.photo_clear()}
									onclick={clearPicked}
								>
									<Icon name="x" />
								</button>
							{/if}
						</label>
						{#if coordinatesInvalid}
							<p class="st-field__error">{m.photo_coordinates_invalid()}</p>
						{/if}
						{#if picked && pendingDirection}
							<p class="direction-note">
								{m.photo_direction_with_point({ direction: directionText(pendingDirection) })}
							</p>
						{:else if directionDropped}
							<p class="direction-note">
								{m.photo_direction_will_drop({ meters: MOVED_FAR_M })}
							</p>
						{/if}
						<!-- How exact the place is, beside the button: always there, nothing moves. -->
						<div class="save-row">
							<!-- Re-created for every new point, so that it catches the eye each time. -->
							{#key picked}
								<button
									type="button"
									class="save st-btn st-btn--primary st-btn--lg st-btn--block"
									class:ready={picked && ready}
									disabled={!picked || !ready}
									onclick={save}
								>
									<Icon name="map-pin-check" />
									{m.photo_save()}
									<Kbd>Enter</Kbd>
								</button>
							{/key}
							<PlacePrecision bind:mark={pickedMark} inline disabled={!picked} />
						</div>
						<div class="actions">
							{#if asset.review_status === 'new'}
								<button
									type="button"
									class="st-btn st-btn--block"
									disabled={busy || late}
									onclick={() => review('skipped')}
								>
									<Icon name="skip-forward" />
									{m.photo_skip()}
									<Kbd>S</Kbd>
								</button>
								<button
									type="button"
									class="st-btn st-btn--block"
									disabled={busy || late}
									onclick={() => review('not_applicable')}
								>
									<Icon name="ban" />
									{m.photo_not_applicable()}
									<Kbd>N</Kbd>
								</button>
							{:else}
								<button
									type="button"
									class="st-btn st-btn--block"
									disabled={busy || late}
									onclick={() => review('new')}
								>
									<Icon name="undo-2" />
									{m.photo_back_to_todo()}
									<Kbd>U</Kbd>
								</button>
							{/if}
							{#if groups && !groups.no_sign}
								<button
									type="button"
									class="st-btn st-btn--block"
									title={m.photo_no_sign_mark_hint()}
									disabled={busy || late}
									onclick={() => setNoSign(true)}
								>
									<Icon name="eye-off" />
									{m.groups_photos_trash()}
								</button>
							{/if}
						</div>
						{#if pending}
							<div class="st-banner st-banner--warning" role="status">
								<Icon name="clock" />
								<span class="st-banner__body">{m.photo_pending()}</span>
								<span class="st-banner__actions">
									<button
										type="button"
										class="st-btn st-btn--sm"
										onclick={() => saves.cancel(pending.key)}>{m.save_cancel()}</button
									>
								</span>
							</div>
						{/if}
					{/if}
				</div>

				{#if mapConfig?.geocoder_enabled}
					<GeocoderSearch
						near={picked ?? current}
						onselect={(point) => {
							pick(point);
							mapView?.flyTo(point);
						}}
					/>
				{/if}

				<SuggestionList
					assetId={id}
					modules={listed}
					hidden={hiddenModules(suggestions, revealed)}
					onreveal={(module) => (revealed = [...revealed, module])}
					loading={suggestionsLoading}
					onchoose={choose}
					onrun={run}
					oncompareagain={compareAgain}
					{highlight}
					onhighlight={(h) => (highlight = h)}
					{unfolded}
					ontoggle={(module) =>
						(unfolded = unfolded.includes(module)
							? unfolded.filter((m) => m !== module)
							: [...unfolded, module])}
					onlocate={(c) =>
						mapView?.fitTo([{ lat: c.latitude, lon: c.longitude, radius_m: c.radius_m }])}
					onpart={startPart}
					onpartshow={(region, partTurn) => (shownPart = partTurn === turn ? region : null)}
				/>
			</section>

			<aside class="info">
				{#if !looking && !medium.current}{@render preview()}{/if}
				{#if partner !== null}
					<!-- Said at once, so that nobody wonders why nothing here can be changed. -->
					<div class="st-banner st-banner--warning partner-note" role="note">
						<Icon name="users" />
						<div class="st-banner__body">
							<strong>{m.photo_partner_title({ name: partner })}</strong>
							<p>{m.photo_partner_text()}</p>
						</div>
					</div>
				{/if}
				{#if turn}
					<div class="st-banner st-banner--info rotation" role="status">
						<Icon name="rotate-cw" />
						<div class="st-banner__body">
							{m.photo_turned_note()}
							<div class="rotation-actions">
								<button
									type="button"
									class="st-btn st-btn--primary st-btn--sm"
									disabled={busy || late}
									onclick={saveRotation}
								>
									<Icon name="check" size={14} />
									{m.photo_rotation_save()}
								</button>
								<button
									type="button"
									class="st-btn st-btn--ghost st-btn--sm"
									onclick={resetRotation}
								>
									{m.photo_rotation_reset()}
								</button>
							</div>
						</div>
					</div>
				{/if}
				{#if rotationNotice}
					<p class="turned" role="status">{rotationNotice}</p>
				{/if}

				{#if asset}
					<button
						type="button"
						class="facts-toggle st-btn st-btn--block"
						aria-expanded={factsOpen}
						onclick={() => (factsOpen = !factsOpen)}
					>
						{m.photo_details()}
						<Icon name={factsOpen ? 'chevron-up' : 'chevron-down'} />
					</button>
					<div class="facts" class:open={factsOpen}>
						{#if asset.little_background}
							<!-- People or animals cover most of it (D-248): no place to find on it. -->
							<p class="little-background">
								<Icon name="users" size={14} />
								{m.photo_little_background()}
							</p>
						{/if}
						<dl class="details">
							<dt>{m.photo_camera()}</dt>
							<dd>{camera}</dd>
							<dt>{m.photo_albums()}</dt>
							<dd class="albums">
								{#each asset.albums as album (album.id)}
									<span class="st-chip">
										<a
											class="st-chip__text album-link"
											href={resolve(`/${albumGalleryQuery(album.id)}`)}
											title={m.album_show_in_gallery()}>{album.name}</a
										>
										{#if album.can_change_photos}
											<button
												type="button"
												class="st-chip__remove"
												aria-label={m.album_remove({ album: album.name })}
												title={m.album_remove({ album: album.name })}
												onclick={() => {
													leaveError = '';
													leaving = album;
												}}
											>
												<Icon name="x" size={12} />
											</button>
										{/if}
									</span>
								{/each}
								{#if partner === null}
									<Tooltip text={m.album_add()} keys="A">
										<button
											type="button"
											class="st-btn st-btn--ghost st-btn--sm"
											onclick={() => (albumOpen = true)}
										>
											<Icon name="folder-plus" size={14} />
											{m.album_add()}
										</button>
									</Tooltip>
								{:else}
									<span class="muted">—</span>
								{/if}
							</dd>
							{#if groups?.group}
								<dt>{m.photo_group()}</dt>
								<dd>
									<a href={resolve('/groups/[id]', { id: groups.group.id })}>
										{groups.group.name ?? m.groups_unnamed()}
									</a>
								</dd>
							{/if}
							{#if groups?.no_sign}
								<dt>{m.photo_no_sign_label()}</dt>
								<dd>
									{m.photo_no_sign()}
									{#if groups.no_sign_auto}{m.photo_no_sign_auto()}{/if}
									{#if groups.no_sign_self}
										<!-- Its own mark: taken off here. -->
										<button
											type="button"
											class="st-btn st-btn--ghost st-btn--sm unmark"
											disabled={busy || late}
											onclick={() => setNoSign(false)}
										>
											{m.photo_no_sign_unmark()}
										</button>
									{:else if groups.group}
										<!-- Marked with its whole group: changed there. -->
										<a href={resolve('/groups/[id]', { id: groups.group.id })}>
											{m.photo_no_sign_change()}
										</a>
									{/if}
								</dd>
							{/if}
							<dt>{m.photo_location()}</dt>
							<dd>
								{#if current}
									{#if place}{place}<br />{/if}
									<span class="current">
										<span class="st-coords" bind:this={currentCoords}
											>{formatCoordinates(current)}</span
										>
										<CopyButton
											text={formatCoordinates(current)}
											label={m.copy_coordinates()}
											onfailed={() =>
												currentCoords && getSelection()?.selectAllChildren(currentCoords)}
										/>
										<GoogleMapsMenu at={current} />
									</span>
								{:else}
									<span class="muted">{m.photo_no_location()}</span>
								{/if}
								{#if mode.viewing && partner === null}
									<!-- Looking at the library (D-254): the place is set in the window of the
									     place of several photos, with the map and the suggestions. -->
									<button
										type="button"
										class="st-btn st-btn--sm change-place"
										onclick={() => (placeOpen = true)}
									>
										<Icon name="map-pin" size={14} />
										{m.photo_change_place()}
									</button>
								{/if}
							</dd>
							{#if current && partner === null}
								<dt>{m.place_mark_title()}</dt>
								<dd>
									{placeMarkLabel(asset.place_mark ?? null)}
									{#if !mode.viewing}
										<button
											type="button"
											class="st-btn st-btn--ghost st-btn--sm"
											disabled={busy || late}
											onclick={() => {
												placingError = null;
												placing = true;
											}}>{m.place_mark_change()}</button
										>
									{/if}
								</dd>
							{/if}
							{#if asset.direction}
								<dt>{m.photo_direction()}</dt>
								<dd>
									{directionText(asset.direction)}
									<button
										type="button"
										class="st-btn st-btn--ghost st-btn--sm"
										disabled={busy || late}
										onclick={forgetTheDirection}>{m.photo_direction_forget()}</button
									>
								</dd>
							{/if}
							{#if asset.review_status !== 'new'}
								<dt>{m.photo_status()}</dt>
								<dd>
									{asset.review_status === 'skipped'
										? m.photo_status_skipped()
										: m.photo_status_not_applicable()}
								</dd>
							{/if}
						</dl>

						{#if asset.location_history.length}
							<section class="history">
								<h2>{m.photo_history()}</h2>
								<ol>
									{#each asset.location_history as change (change.id)}
										<li class:undone={change.status !== 'applied'}>
											<span class="st-coords coords">
												{formatCoordinates({ lat: change.latitude, lon: change.longitude })}
											</span>
											<span class="muted">
												{changedAt.format(new Date(change.created_at))}
												·
												{change.source === 'manual'
													? m.photo_history_manual()
													: change.source === 'day_way'
														? m.photo_history_day_way()
														: change.source === 'day_track'
															? m.photo_history_day_track()
															: change.source}
												·
												{change.prev_latitude != null && change.prev_longitude != null
													? m.photo_history_was({
															coordinates: formatCoordinates({
																lat: change.prev_latitude,
																lon: change.prev_longitude
															})
														})
													: m.photo_history_was_empty()}
												{#if change.status === 'undone'}· {m.photo_history_undone()}{:else if change.status === 'cleared'}·
													{m.photo_history_cleared()}{/if}
											</span>
										</li>
									{/each}
								</ol>
								{#if asset.can_undo}
									<button
										type="button"
										class="st-btn st-btn--sm"
										disabled={busy || late}
										onclick={undo}
									>
										<Icon name="undo-2" />
										{m.photo_undo()}
									</button>
								{/if}
							</section>
						{/if}
					</div>
				{/if}
			</aside>
		</div>
	{/if}
</div>

{#if partPicker}
	<RegionPicker
		src={thumbnailUrl(id, asset?.type === 'VIDEO' ? 'preview' : 'fullsize', turn, version)}
		alt={asset?.file_name ?? ''}
		initial={partPicker.region}
		onrun={(region) => {
			const module = partPicker?.module ?? PART_KEY_MODULE;
			partPicker = null;
			run(module, region);
		}}
		onclose={() => (partPicker = null)}
	/>
{/if}

{#if placing && ready}
	<PlaceMarkDialog
		mark={ready.place_mark ?? null}
		{busy}
		error={placingError}
		onsave={savePlaceMark}
		onclose={() => (placing = false)}
	/>
{/if}

{#if dating && ready}
	<DateMarkDialog
		mark={ready.date_mark ?? null}
		taken={ready.local_taken_at}
		fixedFrom={ready.date_fixed_from ?? null}
		camera={cameraName(ready.camera_make, ready.camera_model)}
		immichShows={ready.immich_local_at ?? null}
		{busy}
		error={datingError}
		onsave={saveDateMark}
		onclose={() => (dating = false)}
	/>
{/if}

{#if keysOpen}
	<KeysDialog onclose={() => (keysOpen = false)} />
{/if}

{#if leaving && ready}
	{@const album = leaving}
	{@const photo = ready}
	<Dialog title={m.album_remove_short()} icon="triangle-alert" onclose={() => (leaving = null)}>
		<p>{m.album_remove_confirm({ album: album.name })}</p>
		{#if leaveError}<p class="error" role="alert">{leaveError}</p>{/if}
		{#snippet footer()}
			<button type="button" class="st-btn st-btn--secondary" onclick={() => (leaving = null)}>
				{m.groups_reset_cancel()}
			</button>
			<button
				type="button"
				class="st-btn st-btn--danger"
				disabled={leaveBusy}
				onclick={async () => {
					leaveBusy = true;
					try {
						await takeOutOfAlbum(album, [photo.id]);
						leaving = null;
						show(await getAsset(photo.id, filter));
					} catch (e) {
						leaveError = errorMessage(e);
					} finally {
						leaveBusy = false;
					}
				}}
			>
				{m.album_remove_short()}
			</button>
		{/snippet}
	</Dialog>
{/if}

{#if albumOpen && ready}
	<AlbumPicker
		ids={[ready.id]}
		onclose={() => (albumOpen = false)}
		ondone={() => {
			refresh();
		}}
	/>
{/if}

{#if viewerOpen}
	<PhotoViewer
		src={thumbnailUrl(id, asset?.type === 'VIDEO' ? 'preview' : 'fullsize', turn, version)}
		alt={asset?.file_name ?? ''}
		sphere={asSphere ? thumbnailUrl(id, 'preview', 0, version) : undefined}
		onclose={() => (viewerOpen = false)}
	/>
{/if}

{#if placeOpen && ready}
	<SelectionLocation
		items={[asItem(ready)]}
		point={current}
		replace
		onsaved={() => {
			placeOpen = false;
			if (ready) load(ready.id, filter);
		}}
		onclose={() => (placeOpen = false)}
	/>
{/if}

<style>
	/* Still of the photo before: the next one takes long to come. */
	.late .title,
	.late .facts {
		opacity: 0.45;
	}
	.title,
	.facts {
		transition: opacity 0.15s;
	}
	.toolbar {
		display: flex;
		align-items: center;
		gap: var(--space-1);
		margin: calc(var(--space-3) * -1) 0 var(--space-3);
	}
	.title {
		display: flex;
		flex-direction: column;
		min-width: 0;
		margin-inline-start: var(--space-1);
		line-height: var(--leading-snug);
	}
	.title strong {
		overflow: hidden;
		font-weight: var(--weight-semibold);
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.title span {
		font-size: var(--text-xs);
		color: var(--color-text-muted);
	}
	.save-row {
		display: flex;
		gap: var(--space-2);
	}
	.save-row .save {
		flex: 1;
		min-width: 0;
	}
	.written {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
		font-size: var(--text-sm);
		color: var(--color-text-muted);
	}
	.date-mark {
		font-style: normal;
		color: var(--color-warning-text);
	}
	.spacer {
		flex: 1;
	}
	a.st-iconbtn {
		text-decoration: none;
	}
	/* The page fits the window: only the panels scroll, the map stays in view. The pause bar or
	   an error above the card make the card lower, not the page longer. */
	.page {
		display: flex;
		flex-direction: column;
		/* The header is its height plus its bottom border. */
		height: calc(100dvh - var(--header-height) - var(--border-width) - 2 * var(--space-6));
	}
	.card {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 24rem 19rem;
		grid-template-areas: 'map panel info';
		gap: var(--space-4);
		flex: 1;
		min-height: 30rem;
	}
	.direction-note {
		margin: var(--space-1) 0 0;
		font-size: var(--text-sm);
		color: var(--color-text-muted);
	}
	.map-area {
		grid-area: map;
		display: flex;
		flex-direction: column;
		min-width: 0;
		min-height: 0;
	}
	.map {
		flex: 1;
		min-height: 0;
		overflow: hidden;
		border-radius: var(--radius-lg);
		background: var(--color-stage);
	}
	.tabs {
		grid-area: tabs;
		display: none;
	}
	.panel {
		grid-area: panel;
	}
	.info {
		grid-area: info;
	}
	/* Each column is a surface of its own, so that it stands out from the page in both themes. */
	.panel,
	.info {
		display: flex;
		flex-direction: column;
		gap: var(--space-3);
		min-width: 0;
		min-height: 0;
		overflow-y: auto;
		padding: var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-lg);
		background: var(--color-surface);
	}
	/* Looking at the library (D-254): the photo large on the left; the details and a small map of
	   the place on the right; the place panel is of the work. */
	.partner-note p {
		margin: var(--space-1) 0 0;
	}
	.card.view {
		grid-template-columns: minmax(0, 1fr) 22rem;
		grid-template-rows: 18rem minmax(0, 1fr);
		grid-template-areas: 'photo map' 'photo info';
	}
	.card.view .photo {
		grid-area: photo;
		display: flex;
		min-width: 0;
		min-height: 0;
	}
	.card.view .photo .preview {
		flex: 1;
		display: flex;
		align-items: center;
		justify-content: center;
	}
	/* As large as the card lets it be (the card fills the window under the toolbar). */
	.card.view .zoom img,
	.card.view .sphere-stage,
	.card.view .player {
		max-height: calc(100dvh - var(--header-height) - 9rem);
	}
	.card.view .map-area {
		grid-area: map;
	}
	.card.view .info {
		grid-area: info;
	}
	.card.view .panel,
	.card.view .tabs {
		display: none;
	}
	/* Medium screens: one side column, with tabs. */
	@media (max-width: 80rem) {
		.card {
			grid-template-columns: minmax(0, 1fr) 24rem;
			grid-template-rows: auto minmax(0, 1fr);
			grid-template-areas: 'map tabs' 'map side';
		}
		.tabs {
			display: flex;
		}
		.panel,
		.info {
			grid-area: side;
		}
		.card:not(.show-info) .info,
		.card.show-info .panel {
			display: none;
		}
		/* Looking at the library: no tabs, the details always shown. */
		.card.view .info {
			display: flex;
			grid-area: info;
		}
	}
	.facts {
		display: flex;
		flex-direction: column;
		gap: var(--space-3);
	}
	.facts-toggle {
		display: none;
	}
	.change-place {
		margin-top: var(--space-1);
	}
	.little-background {
		display: flex;
		gap: var(--space-2);
		align-items: center;
		margin: 0 0 var(--space-2);
		font-size: var(--text-sm);
		color: var(--color-text-muted);
	}
	/* Small screens: everything stacked, the page scrolls. The photo comes first, right under the
	   buttons to the previous and next one, then the map and the place; the details of the photo
	   are folded at the end. */
	@media (max-width: 50rem) {
		.page {
			height: auto;
		}
		.card {
			display: flex;
			flex-direction: column;
			height: auto;
		}
		.map {
			flex: none;
			height: 55vh;
		}
		.tabs {
			display: none;
		}
		.card.show-info .panel {
			display: flex;
		}
		.panel {
			overflow: visible;
		}
		/* Its parts take their own places in the column. */
		.card:not(.show-info) .info,
		.card.show-info .info {
			display: contents;
		}
		/* The name and the time on a line of their own, the buttons under them. No keyboard. */
		.toolbar {
			flex-wrap: wrap;
			row-gap: var(--space-2);
		}
		.title {
			flex: 1 1 calc(100% - 3rem);
		}
		.spacer,
		.keys {
			display: none;
		}
		.map-area,
		.panel {
			order: 1;
		}
		.facts-toggle,
		.facts {
			order: 2;
		}
		.facts-toggle {
			display: inline-flex;
		}
		.facts:not(.open) {
			display: none;
		}
		.facts {
			padding: var(--space-3);
			border: var(--border-width) solid var(--color-border);
			border-radius: var(--radius-lg);
			background: var(--color-surface);
		}
		.zoom img,
		.sphere-stage,
		.player {
			max-height: 50vh;
		}
	}
	.pinned {
		position: sticky;
		top: calc(var(--space-3) * -1);
		margin-top: calc(var(--space-3) * -1);
		padding-top: var(--space-3);
		z-index: 2;
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		padding-bottom: var(--space-3);
		border-bottom: var(--border-width) solid var(--color-border);
		background: var(--color-surface);
	}
	.point.picked {
		border-color: var(--color-accent);
		background: var(--color-surface-selected);
	}
	.current {
		display: inline-flex;
		align-items: center;
		gap: var(--space-1);
	}
	.point .st-iconbtn {
		margin-inline-end: calc(var(--space-1) * -1);
	}
	/* Long labels (other languages) wrap the buttons onto two lines rather than overflow. */
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.actions .st-btn {
		flex: 1 1 auto;
		width: auto;
	}
	/* A point is picked: saving is the next step, do not forget it. */
	.save.ready {
		animation: attention 1.2s var(--ease-out) 1;
	}
	@keyframes attention {
		0% {
			box-shadow: 0 0 0 0 color-mix(in oklab, var(--color-accent), transparent 40%);
		}
		100% {
			box-shadow: 0 0 0 12px color-mix(in oklab, var(--color-accent), transparent 100%);
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.save.ready {
			animation: none;
		}
	}
	.preview {
		position: relative;
		margin: 0;
		overflow: hidden;
		border-radius: var(--radius-lg);
		background: var(--color-stage);
	}
	.zoom {
		display: block;
		width: 100%;
		padding: 0;
		border: none;
		background: none;
		cursor: zoom-in;
	}
	/* Fits the photo exactly, so that a part can be outlined on it. */
	.framed {
		position: relative;
		display: block;
		width: fit-content;
		margin: 0 auto;
		overflow: hidden;
	}
	.zoom img {
		display: block;
		max-width: 100%;
		max-height: 17rem;
		/* Only opacity: cheap, and the next key can interrupt it. */
		animation: st-fade var(--motion-photo-swap) var(--ease-out);
	}
	/* The photos of its Immich stack, under the photo. */
	.stack {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		margin-top: var(--space-2);
	}
	.stack h3 {
		display: flex;
		align-items: center;
		gap: var(--space-1-5);
		margin: 0;
		font-size: var(--text-sm);
		font-weight: var(--weight-medium);
		color: var(--color-text-muted);
	}
	.frames {
		display: flex;
		gap: var(--space-1-5);
		overflow-x: auto;
		/* Room for the ring of the open photo, which the scrolling would cut off. */
		padding: 4px;
	}
	.frames a {
		position: relative;
		flex: none;
		width: 48px;
		height: 48px;
		border-radius: var(--radius-sm);
		overflow: hidden;
		background: var(--color-skeleton);
	}
	.frames a.current {
		box-shadow:
			0 0 0 2px var(--color-bg),
			0 0 0 4px var(--color-accent);
	}
	.frames img {
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.frames .primary {
		position: absolute;
		top: 2px;
		left: 2px;
		display: grid;
		place-items: center;
		min-width: 14px;
		height: 14px;
		border-radius: var(--radius-full);
		background: oklch(0.2 0 0 / 0.72);
		color: var(--gray-0);
		font-size: 10px;
		font-weight: var(--weight-semibold);
	}
	.frames .located {
		position: absolute;
		right: 2px;
		bottom: 2px;
		display: grid;
		place-items: center;
		width: 16px;
		height: 16px;
		border-radius: var(--radius-full);
		background: oklch(0.2 0 0 / 0.72);
		color: var(--gray-0);
	}
	/* A long label wraps rather than runs out of the column. */
	.stack .st-btn {
		align-self: flex-start;
		max-width: 100%;
		height: auto;
		padding-block: var(--space-1);
		white-space: normal;
		text-align: left;
	}
	/* Looking at the library: a column beside the photo, not a row under it, so that the photo
	   keeps its height. */
	.card.view .photo .stack {
		flex: none;
		width: 6.5rem;
		min-height: 0;
		margin: 0 0 0 var(--space-2);
	}
	.card.view .stack h3 {
		align-items: flex-start;
		padding-inline: 4px;
	}
	.card.view .frames {
		flex-direction: column;
		min-height: 0;
		overflow-x: hidden;
		overflow-y: auto;
	}
	.card.view .frames a {
		width: 100%;
		height: auto;
		aspect-ratio: 1;
	}
	.stack-saved {
		margin: 0;
		font-size: var(--text-sm);
		color: var(--color-text-muted);
	}
	/* The moving part of a Live Photo, over the photo while it plays. */
	.motion {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: contain;
		background: var(--color-stage);
	}
	/* A 360 degree photo: a wide window into the sphere, the flat preview under it until drawn. */
	.sphere-stage {
		position: relative;
		width: 100%;
		aspect-ratio: 16 / 9;
		max-height: 17rem;
		margin: 0 auto;
	}
	.sphere-stage img {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.card.view .sphere-stage {
		height: calc(100dvh - var(--header-height) - 9rem);
		aspect-ratio: auto;
	}
	.player {
		display: block;
		width: 100%;
		max-height: 17rem;
		background: var(--gray-900);
	}
	.part {
		position: absolute;
		outline: 2px dashed var(--gray-0);
		box-shadow: 0 0 0 100vmax oklch(0 0 0 / 0.45);
		pointer-events: none;
	}
	.tools {
		position: absolute;
		inset-inline: var(--space-2);
		bottom: var(--space-2);
		display: flex;
		justify-content: space-between;
		pointer-events: none;
	}
	.tools .group {
		display: flex;
		gap: 2px;
		padding: 2px;
		pointer-events: auto;
	}
	.tools .st-iconbtn {
		color: var(--color-text);
	}
	.rotation-actions {
		display: flex;
		flex-wrap: wrap;
		gap: var(--space-2);
		margin-top: var(--space-2);
	}
	.turned {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-2);
		margin: 0;
		font-size: var(--text-xs);
		color: var(--color-text-muted);
	}
	.album-link {
		color: inherit;
		text-decoration: none;
	}
	.albums {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: var(--space-1) var(--space-2);
	}
	.details {
		display: grid;
		grid-template-columns: max-content minmax(0, 1fr);
		gap: var(--space-1-5) var(--space-4);
		margin: 0;
		font-size: var(--text-sm);
	}
	dt {
		color: var(--color-text-muted);
	}
	dd {
		margin: 0;
		overflow-wrap: anywhere;
	}
	.muted {
		color: var(--color-text-muted);
	}
	.error {
		color: var(--color-danger-text);
	}
	.history {
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: var(--space-2);
		font-size: var(--text-sm);
	}
	.history h2 {
		margin: var(--space-2) 0 0;
		font-size: var(--text-base);
	}
	.history ol {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.history li {
		display: flex;
		flex-direction: column;
		gap: 2px;
	}
	.history .muted {
		font-size: var(--text-xs);
	}
	.history li.undone .coords {
		text-decoration: line-through;
	}
	/* A photo of the closed locked folder: only the way back. */
	.toolbar.bare > :global(:not(:first-child)) {
		display: none;
	}
</style>
