<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!--
  Map of the photo card. Grey pin: the location currently stored in Immich. Dark pin with a
  green dot: the point the user picked (click on the map or drag the pin). Module suggestions:
  numbered markers in the module color and shape with an error circle; time neighbors also draw the route of the
  located photos around the photo, with the "before" and "after" photos labelled and the segment
  between them dashed. A click close to that segment snaps onto it. Hovering a photo of the route
  shows its preview; a click pins the preview, which links to the photo (opens a new tab).
-->
<script lang="ts">
	import {
		LngLatBounds,
		Map as MapLibreMap,
		Marker,
		NavigationControl,
		Popup,
		setWorkerUrl,
		type MapGeoJSONFeature,
		type ExpressionSpecification,
		type GeoJSONSource,
		type MapMouseEvent
	} from 'maplibre-gl';
	// MapLibre looks for its worker next to its own module, but the bundler moves that module
	// into a chunk; without an explicit URL vector tiles are never parsed (blank map on zoom).
	import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
	import { untrack } from 'svelte';
	import 'maplibre-gl/dist/maplibre-gl.css';
	import {
		thumbnailUrl,
		type Candidate,
		type MapAuto,
		type MapKeyProblem,
		type MapSourceConfig,
		type ModuleSuggestions,
		type TrackPoint
	} from '#lib/api.js';
	import type { LatLon } from '#lib/coords.js';
	import type {
		MapCell,
		MapDot,
		MapPlace,
		MapRing,
		MapViewState,
		MapWay,
		StreetMark
	} from './markers.js';
	import { m } from '#lib/paraglide/messages.js';
	import {
		formatDelta,
		moduleName,
		neighborMeta,
		numberCandidates
	} from '#lib/suggestions/format.js';
	import { theme } from '#lib/theme.svelte.js';
	import type { Highlight } from '#lib/suggestions/highlight.js';
	import { resolve } from '$app/paths';
	import {
		AFTER_RGB,
		BEFORE_RGB,
		closeness,
		rgba,
		trackColor,
		trackGradient
	} from './trackColors.js';
	import { moduleColor, moduleOnColor, resolvedColor } from './modulePalette.js';
	import { markerElement, pinElement, shapeSvg, wayRuns } from './markers.js';
	import MapSourceSwitcher from './MapSourceSwitcher.svelte';
	import {
		FINE_FROM_ZOOM,
		HEATMAP,
		HEATMAP_FINE,
		heatmapFeatures,
		heatmapPaint,
		loadHeatmap
	} from './heatmap.js';
	import {
		areaMode,
		attributionHtml,
		effectiveSource,
		protocolUrl,
		SCHEME,
		shortAttribution
	} from './sources.js';
	import { onKeyProblem, registerTileProtocol } from './tileProtocol.js';

	let {
		styleUrl,
		styleUrlDark = null,
		sources = [],
		auto = null,
		current,
		picked,
		suggestions = [],
		onpick,
		highlight = null,
		onhighlight = () => {},
		scrollingPage = false,
		dots = [],
		ondots = () => {},
		cells = [],
		oncell = () => {},
		onview = () => {},
		startView = null,
		pictures = false,
		streets = [],
		onstreet = () => {},
		direction = null,
		ways = [],
		rings = [],
		onring = () => {},
		pickBesideDots = false,
		ondragpin = null,
		ondropasset = null,
		pickedPicture = null,
		area = null,
		places = []
	}: {
		styleUrl: string;
		/** The map style for the dark theme; null: `styleUrl`, dimmed. */
		styleUrlDark?: string | null;
		/** Satellite imagery sources of the account (D-140). */
		sources?: MapSourceConfig[];
		/** Their automatic switching by zoom; null: none. */
		auto?: MapAuto | null;
		current: LatLon | null;
		picked: LatLon | null;
		suggestions?: ModuleSuggestions[];
		onpick: (point: LatLon) => void;
		/** The suggestion hovered in the list or on the map (FR-32). */
		highlight?: Highlight | null;
		onhighlight?: (highlight: Highlight | null) => void;
		/** The map is part of a page that scrolls (the photo card on a phone): there one finger
		 * scrolls the page and two move the map, on touch screens only. */
		scrollingPage?: boolean;
		/** Photos as points, gathered into numbered circles where they lie close (a group). */
		dots?: MapDot[];
		/** A click on a point or a numbered circle: the photos it stands for. */
		ondots?: (ids: string[]) => void;
		/** Photos gathered on the server, a circle with their number each (the page "Map"). */
		cells?: MapCell[];
		/** A click on a cell. */
		oncell?: (cell: MapCell) => void;
		/** The map moved or zoomed (and once it is shown): what it shows now. */
		onview?: (view: MapViewState) => void;
		/** Where the map opens, when neither `picked` nor `current` is set. */
		startView?: { lat: number; lon: number; zoom: number } | null;
		/** The cells as pictures of their newest photo (with their number) instead of circles. */
		pictures?: boolean;
		/** Street-level images near the point (D-244): where each was taken and which way it looks. */
		streets?: StreetMark[];
		/** A click on a street-level image. */
		onstreet?: (key: string) => void;
		/** Which way the camera looked from the point (D-245): a cone as wide as it may be off. */
		/** `faded`: shown, but it goes when the point is saved. */
		direction?: {
			lat: number;
			lon: number;
			heading: number;
			accuracy: number;
			faded?: boolean;
		} | null;
		/** Lines through points, under the dots (the ways of the cameras of a day). */
		ways?: MapWay[];
		/** Rings over the dots (points offered for photos without a location), and a click on one. */
		rings?: MapRing[];
		onring?: (id: string) => void;
		/** With dots, a click beside them picks a point too (not only a click on one). */
		pickBesideDots?: boolean;
		/** The picked pin dragged elsewhere; null: as a click there (`onpick`). */
		ondragpin?: ((point: LatLon) => void) | null;
		/** A photo dragged from a list (its `data-asset` as "text/x-steward-asset") and dropped on
		 * the map, where. */
		ondropasset?: ((id: string, point: LatLon) => void) | null;
		/** The photo the picked pin is for, in its head (its thumbnail); null: the plain pin. */
		pickedPicture?: string | null;
		/** A circle around a point, in its color: how far the place may be off (the Day: the
		 * chosen photo, its place right only to a level, or the point offered for it). */
		area?: { lat: number; lon: number; radius_m: number; color: string } | null;
		/** Places told apart by a letter (the checks). */
		places?: MapPlace[];
	} = $props();

	setWorkerUrl(workerUrl);
	registerTileProtocol();

	// GeoJSON types as MapLibre takes them (the geojson typings are its dependency, not ours).
	type FeatureCollection = Extract<
		Parameters<GeoJSONSource['setData']>[0],
		{ type: 'FeatureCollection' }
	>;
	type Feature = FeatureCollection['features'][number];

	const WORLD: [number, number] = [15, 45];
	const CLOSE_ZOOM = 14;
	// A click this close (px) to the before–after segment lands on it.
	const SNAP_PX = 10;
	const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] };
	const DOTS = 'steward-dots';
	const DOT_CIRCLES = 'steward-dot-circles';
	const DOT_COUNTS = 'steward-dot-counts';
	const CELLS = 'steward-cells';
	const CELL_CIRCLES = 'steward-cell-circles';
	const CELL_COUNTS = 'steward-cell-counts';
	const STREETS = 'steward-streets';
	const STREET_VIEWS = 'steward-street-views';
	const STREET_POINTS = 'steward-street-points';
	const DIRECTION = 'steward-direction';
	const DIRECTION_COLOR = '#0969da';
	// The cone of the photo: this long on screen, at any zoom.
	const DIRECTION_PX = 90;
	const STREET_COLOR = '#1a7f37';
	const STREET_ACTIVE_COLOR = '#bc4c00';
	// Images that show the scene of the photo (the marks of the strip: ✓, maybe).
	const STREET_SURE_COLOR = '#8250df';
	const STREET_MAYBE_COLOR = '#9a6700';
	// The sector of a street-level image on the map: its width and length.
	const VIEW_DEGREES = 60;
	const VIEW_M = 14;
	const DOT_COLOR = '#0969da';
	const DOT_CHOSEN_COLOR = '#bc4c00';
	const DOT_APART_COLOR = '#8250df';
	// A location set by hand or by a suggestion (the Day), not by the camera: a dark ring.
	const DOT_PLACED_RING = '#1f2328';

	let container: HTMLDivElement;
	/** What a photo dragged from a list carries: its id. */
	const ASSET_TYPE = 'text/x-steward-asset';

	let map = $state.raw<MapLibreMap>();
	let ready = $state(false);
	// The style follows the theme; switching it keeps the view (no new map).
	const style = $derived(theme.resolved === 'dark' && styleUrlDark ? styleUrlDark : styleUrl);

	// Satellite imagery: what was picked over the map is remembered in this browser.
	const SOURCE_KEY = 'steward-map-source';
	const AUTO_KEY = 'steward-map-auto';
	const LABELS_KEY = 'steward-map-labels';
	const AREAS_KEY = 'steward-map-areas';
	const HEATMAP_KEY = 'steward-map-heatmap';
	const IMAGERY = 'steward-imagery';
	let choice = $state(stored(SOURCE_KEY, SCHEME));
	// The plain map until something else is picked; auto switching only when turned on.
	let autoOn = $state(stored(AUTO_KEY, 'off') === 'on');
	let labels = $state(stored(LABELS_KEY, 'on') === 'on');
	// The fill of the areas may hide the imagery: it can be left out, or the areas altogether.
	let areas = $state(areaMode(stored(AREAS_KEY, 'fill')));
	// Where the library already has photos (D-155): off until turned on, then remembered.
	let heatmap = $state(stored(HEATMAP_KEY, 'off') === 'on');
	let heatmapCells = $state.raw<number[] | null>(null);
	let heatmapFineCells = $state.raw<number[] | null>(null);
	// The latest EOX year unless another is picked in this page (D-146).
	let eoxYear = $state<string | null>(null);
	let zoom = $state(3);
	// Key problems the tiles told in this page: such a source is skipped at once.
	let problems = $state<Record<string, MapKeyProblem>>({});
	// Copyright texts the providers gave (Esri), by source.
	let copyrights = $state<Record<string, string>>({});
	// "Auto" does nothing until the settings name a far or a near source.
	const autoActive = $derived(autoOn && auto !== null && (auto.far !== null || auto.near !== null));
	const active = $derived(
		effectiveSource(sources, choice, autoActive ? auto : null, zoom, new Set(Object.keys(problems)))
	);
	const activeSource = $derived(sources.find((s) => s.id === active) ?? null);
	const year = $derived(eoxYear ?? sources.find((s) => s.id === 'eox')?.variants[0]?.id ?? '');
	// Without a dark style of its own, the light map is dimmed in the dark theme (detailed, and
	// no glaring white); markers and pins are HTML above it and keep their colors. Imagery is not.
	const dimmed = $derived(theme.resolved === 'dark' && !styleUrlDark && active === SCHEME);
	let appliedImagery = '';
	// Layers the style itself hides; showing them again after the imagery must not show these.
	let hiddenByStyle = new Set<string>();
	let appliedStyle = '';
	let currentMarker: Marker | undefined;
	let pickedMarker: Marker | undefined;
	let overlayMarkers: Marker[] = [];
	// Bumped when the markers are recreated, so that the highlight is applied to the new ones.
	let overlayVersion = $state(0);
	// Preview of a photo of the route: follows the pointer, or stays after a click (pinned).
	let popup: Popup | undefined;
	let popupPinned = false;

	const route = $derived(suggestions.find((s) => s.track.length) ?? null);
	const hasAreas = $derived(
		Boolean(area?.radius_m) || suggestions.some((s) => s.candidates.some((c) => c.radius_m))
	);
	const hasSources = $derived(sources.some((s) => s.enabled));
	// Modules with suggestions on the map, in the order of the list.
	const legend = $derived(
		suggestions
			.filter((s) => s.candidates.length)
			.map((s) => ({
				key: s.key,
				shape: s.shape,
				color: moduleColor(s.module, s.color),
				name: s.region
					? m.module_part_title({ module: moduleName(s.module) })
					: moduleName(s.module),
				count: s.candidates.length
			}))
	);
	// Legend: faded long before → bright at the photo → faded long after.
	const legendRamp = `linear-gradient(to right, ${rgba(BEFORE_RGB, 0.12)}, ${rgba(BEFORE_RGB, 1)} 50%, ${rgba(AFTER_RGB, 1)} 50%, ${rgba(AFTER_RGB, 0.12)})`;
	const segment = $derived.by(() => {
		const before = route?.track.find((p) => p.role === 'before');
		const after = route?.track.find((p) => p.role === 'after');
		return before && after ? { before, after } : null;
	});

	/** The size of the map changed with the layout around it (a card switched between View and
	 * Work): the canvas is fitted to it again, and the view centered on the point, if given. */
	export function relayout(point: LatLon | null = null) {
		if (!map) return;
		map.resize();
		if (point) map.jumpTo({ center: [point.lon, point.lat] });
	}

	/** Moves the view to a point, e.g. a geocoder result. */
	export function flyTo(point: LatLon, zoom = CLOSE_ZOOM) {
		map?.flyTo({ center: [point.lon, point.lat], zoom });
	}

	/** Shows all the points, e.g. the suggestions of a photo without a location. */
	/** Moves smoothly to the point at the zoom. */
	export function easeTo(point: LatLon, zoom: number) {
		map?.easeTo({ center: [point.lon, point.lat], zoom, duration: 500 });
	}

	/** Brings the point into view at the zoom the user chose: moved to only when it is off the
	 * map. */
	export function reveal(point: LatLon) {
		if (!map || map.getBounds().contains([point.lon, point.lat])) return;
		map.easeTo({ center: [point.lon, point.lat], duration: 500 });
	}

	/** Longitude within -180…180. */
	const wrapped = (lon: number) => ((((lon + 180) % 360) + 360) % 360) - 180;

	function emitView(instance: MapLibreMap) {
		const bounds = instance.getBounds();
		const center = instance.getCenter();
		const whole = bounds.getEast() - bounds.getWest() >= 360;
		onview({
			south: Math.max(bounds.getSouth(), -90),
			north: Math.min(bounds.getNorth(), 90),
			west: whole ? -180 : wrapped(bounds.getWest()),
			east: whole ? 180 : wrapped(bounds.getEast()),
			zoom: instance.getZoom(),
			lat: center.lat,
			lon: wrapped(center.lng)
		});
	}

	export function fitTo(points: (LatLon & { radius_m?: number | null })[]) {
		if (!map || !points.length) return;
		const bounds = new LngLatBounds();
		for (const p of points) {
			// Areas with an error radius are shown whole, not just their center.
			const dLat = (p.radius_m ?? 0) / 111_320;
			const dLon = dLat / Math.max(Math.cos((p.lat * Math.PI) / 180), 0.01);
			bounds.extend([p.lon - dLon, p.lat - dLat]);
			bounds.extend([p.lon + dLon, p.lat + dLat]);
		}
		map.fitBounds(bounds, { padding: 60, maxZoom: 16, duration: 600 });
	}

	$effect(() => {
		// Only the initial view depends on the points; later changes just move the markers.
		const start = untrack(() => picked ?? current);
		appliedStyle = untrack(() => style);
		const instance = new MapLibreMap({
			container,
			style: appliedStyle,
			center: start ? [start.lon, start.lat] : startView ? [startView.lon, startView.lat] : WORLD,
			zoom: start ? CLOSE_ZOOM : (startView?.zoom ?? 3),
			attributionControl: { compact: true },
			cooperativeGestures:
				scrollingPage && matchMedia('(pointer: coarse) and (max-width: 50rem)').matches,
			locale: {
				'CooperativeGesturesHandler.MobileHelpText': m.map_two_fingers(),
				'NavigationControl.ResetBearing': m.map_reset_north(),
				'NavigationControl.ZoomIn': m.map_zoom_in(),
				'NavigationControl.ZoomOut': m.map_zoom_out()
			}
		});
		// The full attribution opens with (i); the short one (CSS) is always visible.
		instance.once('idle', () =>
			container
				.querySelector('.maplibregl-ctrl-attrib')
				?.classList.remove('maplibregl-compact-show')
		);
		// The compass shows which way the map is turned; a click turns it back to north, flat.
		instance.addControl(new NavigationControl({ visualizePitch: true }), 'top-right');
		instance.on('click', (event: MapMouseEvent) => onclick(instance, event));
		instance.on('moveend', () => emitView(instance));
		instance.once('load', () => emitView(instance));
		instance.on('mouseenter', CELL_CIRCLES, () => {
			instance.getCanvas().style.cursor = 'pointer';
		});
		instance.on('mouseleave', CELL_CIRCLES, () => {
			instance.getCanvas().style.cursor = '';
		});
		instance.on('mouseenter', STREET_POINTS, () => {
			instance.getCanvas().style.cursor = 'pointer';
		});
		instance.on('mouseleave', STREET_POINTS, () => {
			instance.getCanvas().style.cursor = '';
		});
		instance.on('mouseenter', DOT_CIRCLES, () => {
			instance.getCanvas().style.cursor = 'pointer';
		});
		instance.on('mouseleave', DOT_CIRCLES, () => {
			instance.getCanvas().style.cursor = '';
		});
		zoom = instance.getZoom();
		instance.on('zoomend', () => (zoom = instance.getZoom()));
		instance.on('mousemove', 'steward-track-points', (event) => {
			instance.getCanvas().style.cursor = 'pointer';
			if (!popupPinned && event.features?.length)
				showFeaturePreview(instance, event.features[0], false);
		});
		instance.on('mouseleave', 'steward-track-points', () => {
			instance.getCanvas().style.cursor = '';
			if (!popupPinned) closePreview();
		});
		// Also after a change of the style (theme): it drops the layers of the app.
		instance.on('style.load', () => {
			addLayers(instance);
			const { labels: named, over } = styleLayers(instance);
			hiddenByStyle = new Set(
				[...named, ...over].filter((id) => instance.getLayoutProperty(id, 'visibility') === 'none')
			);
			appliedImagery = '';
			ready = true;
		});
		currentMarker = pickedMarker = undefined;
		map = instance;
		// The page may change the size of the map without a resize of the window (a strip shown
		// under it): the canvas follows, else the map is drawn stretched.
		const resized = new ResizeObserver(() => instance.resize());
		resized.observe(container);
		return () => {
			resized.disconnect();
			ready = false;
			instance.remove();
			map = undefined;
		};
	});

	$effect(() => {
		const url = style;
		if (!map || url === appliedStyle) return;
		appliedStyle = url;
		ready = false;
		closePreview();
		map.setStyle(url, { diff: false });
	});

	function stored(key: string, fallback: string): string {
		try {
			return localStorage.getItem(key) ?? fallback;
		} catch {
			return fallback;
		}
	}

	function store(key: string, value: string) {
		try {
			localStorage.setItem(key, value);
		} catch {
			// Private mode or blocked storage: the choice lasts for this page only.
		}
	}

	$effect(() =>
		onKeyProblem((sourceId, problem) => {
			if (problems[sourceId] !== problem) problems = { ...problems, [sourceId]: problem };
		})
	);

	// The provider's copyright text, read once per page where it changes (Esri).
	$effect(() => {
		const source = activeSource;
		if (!source?.copyright_url || source.id in untrack(() => copyrights)) return;
		const { id, copyright } = source;
		// Our built-in text when the provider gives none.
		fetch(source.copyright_url)
			.then((response) => response.json())
			.then((body: { copyrightText?: unknown }) =>
				typeof body.copyrightText === 'string' && body.copyrightText
					? body.copyrightText
					: (copyright ?? '')
			)
			.catch(() => copyright ?? '')
			.then((text) => (copyrights = { ...copyrights, [id]: text }));
	});

	// The imagery under the labels of the style and our layers (D-143); again after a new style.
	$effect(() => {
		if (!map || !ready) return;
		const instance = map;
		const source = activeSource;
		const variant = source
			? (source.variants.find((v) => v.id === (source.id === 'eox' ? year : 'default')) ??
				source.variants[0])
			: null;
		// The tiles wait for the copyright text, so that they are not loaded twice.
		if (source?.copyright_url && !(source.id in copyrights)) return;
		const copyright = source ? (copyrights[source.id] ?? source.copyright) : null;
		const key = variant?.tiles ? `${source?.id}|${variant.id}|${copyright}` : '';
		if (key !== appliedImagery) {
			if (instance.getLayer(IMAGERY)) instance.removeLayer(IMAGERY);
			if (instance.getSource(IMAGERY)) instance.removeSource(IMAGERY);
			if (source && variant?.tiles) {
				instance.addSource(IMAGERY, {
					type: 'raster',
					tiles: [protocolUrl(source.id, variant.tiles)],
					tileSize: source.tile_size,
					maxzoom: source.max_zoom,
					attribution: attributionHtml(variant.attribution, copyright)
				});
				const under = instance.getLayer(HEATMAP) ? HEATMAP : styleLayers(instance).firstLabel;
				instance.addLayer({ id: IMAGERY, type: 'raster', source: IMAGERY }, under);
			}
			appliedImagery = key;
		}
		const { labels: named, over } = styleLayers(instance);
		const show = (id: string, visible: boolean) => {
			if (!hiddenByStyle.has(id))
				instance.setLayoutProperty(id, 'visibility', visible ? 'visible' : 'none');
		};
		for (const id of named) show(id, !key || labels);
		for (const id of over) show(id, !key);
	});

	/**
	 * Layers of the style (not ours) as the imagery sees them: `labels` are the names of places,
	 * roads and water, kept over the imagery when wanted; `over` would cover the imagery and go
	 * while it is shown: what the style draws above its first label (bridges, buildings, their 3D
	 * shapes, borders) and the icons of places of interest.
	 */
	function styleLayers(instance: MapLibreMap): {
		labels: string[];
		over: string[];
		firstLabel: string | undefined;
	} {
		const layers = instance.getStyle().layers.filter((l) => !l.id.startsWith('steward-'));
		const first = layers.findIndex((l) => l.type === 'symbol');
		const poi = (l: (typeof layers)[number]) => 'source-layer' in l && l['source-layer'] === 'poi';
		const labels = layers.filter((l) => l.type === 'symbol' && !poi(l)).map((l) => l.id);
		const over = layers
			.filter(
				(l, i) =>
					(l.type !== 'symbol' && first >= 0 && i > first) || (l.type === 'symbol' && poi(l))
			)
			.map((l) => l.id);
		return { labels, over, firstLabel: first >= 0 ? layers[first].id : undefined };
	}

	function addLayers(instance: MapLibreMap) {
		// Under the names of places and our layers, over the imagery (which goes under it).
		const firstLabel = styleLayers(instance).firstLabel;
		instance.addSource(HEATMAP, { type: 'geojson', data: EMPTY });
		instance.addLayer(
			{
				id: HEATMAP,
				type: 'heatmap',
				source: HEATMAP,
				layout: { visibility: 'none' },
				paint: heatmapPaint
			},
			firstLabel
		);
		instance.addSource(HEATMAP_FINE, { type: 'geojson', data: EMPTY });
		instance.addLayer(
			{
				id: HEATMAP_FINE,
				type: 'heatmap',
				source: HEATMAP_FINE,
				minzoom: FINE_FROM_ZOOM,
				layout: { visibility: 'none' },
				paint: heatmapPaint
			},
			firstLabel
		);
		for (const id of ['steward-radius', 'steward-track', 'steward-segment']) {
			// Line metrics let the route be colored along its length (line-gradient).
			instance.addSource(id, {
				type: 'geojson',
				data: EMPTY,
				lineMetrics: id === 'steward-track'
			});
		}
		instance.addLayer({
			id: 'steward-radius-fill',
			type: 'fill',
			source: 'steward-radius',
			paint: { 'fill-color': ['get', 'color'], 'fill-opacity': radiusOpacity(null) }
		});
		instance.addLayer({
			id: 'steward-radius-line',
			type: 'line',
			source: 'steward-radius',
			paint: { 'line-color': ['get', 'color'], 'line-opacity': 0.85, 'line-width': 2 }
		});
		instance.addLayer({
			id: 'steward-track-line',
			type: 'line',
			source: 'steward-track',
			filter: ['==', ['geometry-type'], 'LineString'],
			layout: { 'line-cap': 'round', 'line-join': 'round' },
			paint: { 'line-color': '#57606a', 'line-width': 6 }
		});
		instance.addLayer({
			id: 'steward-track-points',
			type: 'circle',
			source: 'steward-track',
			filter: ['==', ['geometry-type'], 'Point'],
			paint: {
				// Photos of another camera are smaller: their clocks are less reliable.
				'circle-radius': ['case', ['get', 'same_camera'], 5, 3.5],
				'circle-color': ['get', 'color'],
				'circle-stroke-color': '#fff',
				'circle-stroke-width': 1,
				'circle-stroke-opacity': ['get', 'alpha']
			}
		});
		instance.addLayer({
			id: 'steward-segment-line',
			type: 'line',
			source: 'steward-segment',
			// Thin white dashes over the colored route: marks the segment, keeps its colors visible.
			paint: { 'line-color': '#ffffff', 'line-width': 2, 'line-dasharray': [2, 2] }
		});
		addWayLayers(instance);
		addDotLayers(instance);
		addRingLayers(instance);
		addStreetLayers(instance);
	}

	const WAYS = 'steward-ways';
	const WAYS_DRAFT = 'steward-ways-draft';
	const RINGS = 'steward-rings';

	function addWayLayers(instance: MapLibreMap) {
		instance.addSource(WAYS, { type: 'geojson', data: EMPTY });
		instance.addLayer({
			id: WAYS,
			type: 'line',
			source: WAYS,
			layout: { 'line-cap': 'round', 'line-join': 'round' },
			filter: ['!=', ['get', 'draft'], true],
			paint: {
				'line-color': ['get', 'color'],
				// A GPS track (D-329): thinner than the ways of the photos; the way of cameras
				// together (D-337): wide and pale, under them.
				'line-width': ['case', ['get', 'shared'], 9, ['get', 'track'], 2, 3],
				// To and from a photo of another day: pale, where the day starts and ends shows.
				'line-opacity': [
					'case',
					['get', 'shared'],
					['case', ['get', 'overlap'], 0.12, 0.3],
					['get', 'overlap'],
					0.3,
					['get', 'track'],
					0.7,
					0.8
				]
			}
		});
		// The parts through places not confirmed yet: dashed.
		instance.addLayer({
			id: WAYS_DRAFT,
			type: 'line',
			source: WAYS,
			layout: { 'line-cap': 'butt', 'line-join': 'round' },
			filter: ['==', ['get', 'draft'], true],
			paint: {
				'line-color': ['get', 'color'],
				'line-width': 3,
				'line-opacity': ['case', ['get', 'overlap'], 0.35, 0.9],
				'line-dasharray': [1.5, 1.5]
			}
		});
	}

	function addRingLayers(instance: MapLibreMap) {
		instance.addSource(RINGS, { type: 'geojson', data: EMPTY });
		instance.addLayer({
			id: RINGS,
			type: 'circle',
			source: RINGS,
			paint: {
				'circle-radius': ['case', ['get', 'chosen'], 9, 6],
				'circle-color': '#ffffff',
				'circle-opacity': ['case', ['get', 'chosen'], 0.6, 0.25],
				'circle-stroke-color': ['get', 'color'],
				'circle-stroke-width': ['case', ['get', 'chosen'], 3.5, 2.5]
			}
		});
	}

	$effect(() => {
		const features: Feature[] = ways.flatMap((way) =>
			wayRuns(way.points).map((run): Feature => ({
				type: 'Feature',
				geometry: {
					type: 'LineString',
					coordinates: run.points.map((point) => [point.lon, point.lat])
				},
				properties: {
					id: way.id,
					color: way.color,
					draft: run.draft,
					overlap: run.overlap,
					track: way.track ?? false,
					shared: way.shared ?? false
				}
			}))
		);
		if (!map || !ready) return;
		(map.getSource(WAYS) as GeoJSONSource | undefined)?.setData({
			type: 'FeatureCollection',
			features
		});
	});

	$effect(() => {
		const features: Feature[] = rings.map((ring) => ({
			type: 'Feature',
			geometry: { type: 'Point', coordinates: [ring.lon, ring.lat] },
			properties: { id: ring.id, color: ring.color, chosen: ring.chosen }
		}));
		if (!map || !ready) return;
		(map.getSource(RINGS) as GeoJSONSource | undefined)?.setData({
			type: 'FeatureCollection',
			features
		});
	});

	function addStreetLayers(instance: MapLibreMap) {
		instance.addSource(STREETS, { type: 'geojson', data: EMPTY });
		const active: ExpressionSpecification = ['==', ['get', 'active'], 1];
		const faded: ExpressionSpecification = ['==', ['get', 'faded'], 1];
		const color: ExpressionSpecification = [
			'case',
			active,
			STREET_ACTIVE_COLOR,
			['==', ['get', 'match'], 2],
			STREET_SURE_COLOR,
			['==', ['get', 'match'], 1],
			STREET_MAYBE_COLOR,
			STREET_COLOR
		];
		instance.addLayer({
			id: STREET_VIEWS,
			type: 'fill',
			source: STREETS,
			filter: ['==', ['geometry-type'], 'Polygon'],
			paint: {
				'fill-color': color,
				'fill-opacity': ['case', active, 0.45, ['>', ['get', 'match'], 0], 0.35, faded, 0.08, 0.22]
			}
		});
		instance.addLayer({
			id: STREET_POINTS,
			type: 'circle',
			source: STREETS,
			filter: ['==', ['geometry-type'], 'Point'],
			paint: {
				'circle-color': color,
				'circle-opacity': ['case', faded, 0.45, 1],
				'circle-stroke-opacity': ['case', faded, 0.45, 1],
				'circle-radius': ['case', active, 6, ['>', ['get', 'match'], 0], 5.5, 4],
				'circle-stroke-color': '#ffffff',
				'circle-stroke-width': ['case', ['==', ['get', 'pano'], 1], 3, 1.5]
			}
		});
		// Over the images: among their sectors the cone of the photo stays in sight.
		instance.addSource(DIRECTION, { type: 'geojson', data: EMPTY });
		instance.addLayer({
			id: DIRECTION,
			type: 'fill',
			source: DIRECTION,
			paint: {
				'fill-color': DIRECTION_COLOR,
				'fill-opacity': ['case', ['==', ['get', 'faded'], 1], 0.08, 0.3]
			}
		});
		instance.addLayer({
			id: `${DIRECTION}-edge`,
			type: 'line',
			source: DIRECTION,
			paint: {
				'line-color': DIRECTION_COLOR,
				'line-width': 2,
				'line-opacity': ['case', ['==', ['get', 'faded'], 1], 0.4, 0.9],
				'line-dasharray': [
					'case',
					['==', ['get', 'faded'], 1],
					['literal', [2, 2]],
					['literal', [1, 0]]
				]
			}
		});
	}

	/** The sector a street-level image looks into, as a polygon around its point. */
	function viewSector(mark: StreetMark): Feature | null {
		if (mark.heading === null || mark.pano) return null;
		const metersLat = 111_320;
		const metersLon = metersLat * Math.cos((mark.lat * Math.PI) / 180);
		const ring: [number, number][] = [[mark.lon, mark.lat]];
		for (let step = 0; step <= 6; step++) {
			const angle = ((mark.heading - VIEW_DEGREES / 2 + (VIEW_DEGREES * step) / 6) * Math.PI) / 180;
			ring.push([
				mark.lon + (Math.sin(angle) * VIEW_M) / metersLon,
				mark.lat + (Math.cos(angle) * VIEW_M) / metersLat
			]);
		}
		ring.push([mark.lon, mark.lat]);
		return {
			type: 'Feature',
			geometry: { type: 'Polygon', coordinates: [ring] },
			properties: streetProperties(mark)
		};
	}

	const streetProperties = (mark: StreetMark) => ({
		key: mark.key,
		active: mark.active ? 1 : 0,
		pano: mark.pano ? 1 : 0,
		match: mark.match ?? 0,
		faded: mark.faded ? 1 : 0
	});

	/** A sector around `heading`, `half` degrees each way, `length` metres long. */
	function sector(lat: number, lon: number, heading: number, half: number, length: number) {
		const metersLat = 111_320;
		const metersLon = metersLat * Math.cos((lat * Math.PI) / 180);
		const ring: [number, number][] = [[lon, lat]];
		const steps = 12;
		for (let step = 0; step <= steps; step++) {
			const angle = ((heading - half + (2 * half * step) / steps) * Math.PI) / 180;
			ring.push([
				lon + (Math.sin(angle) * length) / metersLon,
				lat + (Math.cos(angle) * length) / metersLat
			]);
		}
		ring.push([lon, lat]);
		return ring;
	}

	$effect(() => {
		const d = direction;
		const atZoom = zoom;
		if (!map || !ready) return;
		const features: Feature[] = [];
		if (d) {
			// As long on screen at any zoom: metres per pixel at the point.
			const perPixel = (156_543.03392 * Math.cos((d.lat * Math.PI) / 180)) / 2 ** atZoom;
			const half = Math.min(Math.max(d.accuracy, 12), 75);
			features.push({
				type: 'Feature',
				geometry: {
					type: 'Polygon',
					coordinates: [sector(d.lat, d.lon, d.heading, half, DIRECTION_PX * perPixel)]
				},
				properties: { faded: d.faded ? 1 : 0 }
			});
		}
		(map.getSource(DIRECTION) as GeoJSONSource | undefined)?.setData({
			type: 'FeatureCollection',
			features
		});
	});

	$effect(() => {
		// The matched ones last: drawn over the rest.
		const marks = [...streets].sort((a, b) => (a.match ?? 0) - (b.match ?? 0));
		const features: Feature[] = [
			...marks.flatMap((mark) => {
				const sector = viewSector(mark);
				return sector ? [sector] : [];
			}),
			...marks.map((mark): Feature => ({
				type: 'Feature',
				geometry: { type: 'Point', coordinates: [mark.lon, mark.lat] },
				properties: streetProperties(mark)
			}))
		];
		if (!map || !ready) return;
		(map.getSource(STREETS) as GeoJSONSource | undefined)?.setData({
			type: 'FeatureCollection',
			features
		});
	});

	function addDotLayers(instance: MapLibreMap) {
		instance.addSource(DOTS, {
			type: 'geojson',
			data: EMPTY,
			cluster: true,
			clusterRadius: 32,
			clusterMaxZoom: 17,
			clusterProperties: {
				chosen: ['+', ['get', 'chosen']],
				apart: ['+', ['get', 'apart']],
				// How many of the day itself: a circle of photos of other days only is pale.
				inday: ['+', ['-', 1, ['get', 'faded']]]
			}
		});
		const chosen: ExpressionSpecification = ['>', ['get', 'chosen'], 0];
		const apart: ExpressionSpecification = ['>', ['get', 'apart'], 0];
		// Of another day (the Day): small and pale, unless chosen.
		const faded: ExpressionSpecification = [
			'all',
			['!', chosen],
			['case', ['has', 'point_count'], ['==', ['get', 'inday'], 0], ['==', ['get', 'faded'], 1]]
		];
		instance.addLayer({
			id: DOT_CIRCLES,
			type: 'circle',
			source: DOTS,
			paint: {
				'circle-color': [
					'case',
					chosen,
					DOT_CHOSEN_COLOR,
					apart,
					DOT_APART_COLOR,
					// Not confirmed yet: hollow, in its color.
					['==', ['get', 'draft'], 1],
					'#ffffff',
					['coalesce', ['get', 'color'], DOT_COLOR]
				],
				'circle-radius': [
					'case',
					['all', faded, ['!', ['has', 'point_count']]],
					4,
					['step', ['coalesce', ['get', 'point_count'], 1], 6, 2, 13, 50, 17]
				],
				'circle-opacity': ['case', faded, 0.45, 1],
				'circle-stroke-opacity': ['case', faded, 0.45, 1],
				'circle-stroke-color': [
					'case',
					['==', ['get', 'draft'], 1],
					['coalesce', ['get', 'color'], DOT_COLOR],
					['==', ['get', 'placed'], 1],
					DOT_PLACED_RING,
					'#ffffff'
				],
				'circle-stroke-width': [
					'case',
					['==', ['get', 'draft'], 1],
					3.5,
					faded,
					1.5,
					['==', ['get', 'placed'], 1],
					3,
					2
				]
			}
		});
		// The numbers take a font of the style itself: a style has only the fonts it names.
		const font = instance
			.getStyle()
			.layers.flatMap((layer) =>
				layer.type === 'symbol' && Array.isArray(layer.layout?.['text-font'])
					? [layer.layout['text-font'] as string[]]
					: []
			)[0];
		// Cells of the server: no gathering here, each is drawn with its number.
		instance.addSource(CELLS, { type: 'geojson', data: EMPTY });
		instance.addLayer({
			id: CELL_CIRCLES,
			type: 'circle',
			source: CELLS,
			paint: {
				'circle-color': DOT_COLOR,
				'circle-radius': ['step', ['get', 'photos'], 6, 2, 13, 50, 17, 1000, 21],
				'circle-stroke-color': '#ffffff',
				'circle-stroke-width': 2
			}
		});
		if (!font) return;
		instance.addLayer({
			id: CELL_COUNTS,
			type: 'symbol',
			source: CELLS,
			filter: ['>', ['get', 'photos'], 1],
			layout: {
				'text-field': ['get', 'label'],
				'text-font': font,
				'text-size': 12,
				'text-allow-overlap': true
			},
			paint: { 'text-color': '#ffffff' }
		});
		instance.addLayer({
			id: DOT_COUNTS,
			type: 'symbol',
			source: DOTS,
			filter: ['has', 'point_count'],
			layout: {
				'text-field': ['get', 'point_count_abbreviated'],
				'text-font': font,
				'text-size': 12,
				'text-allow-overlap': true
			},
			paint: { 'text-color': '#ffffff' }
		});
	}

	$effect(() => {
		const features: Feature[] = dots.map((dot) => ({
			type: 'Feature',
			geometry: { type: 'Point', coordinates: [dot.lon, dot.lat] },
			properties: {
				id: dot.id,
				chosen: dot.chosen ? 1 : 0,
				apart: dot.apart ? 1 : 0,
				color: dot.color ?? null,
				placed: dot.placed ? 1 : 0,
				draft: dot.draft ? 1 : 0,
				faded: dot.faded ? 1 : 0
			}
		}));
		if (!map || !ready) return;
		(map.getSource(DOTS) as GeoJSONSource).setData({ type: 'FeatureCollection', features });
	});

	$effect(() => {
		const features: Feature[] = cells.map((cell, index) => ({
			type: 'Feature',
			geometry: { type: 'Point', coordinates: [cell.lon, cell.lat] },
			properties: {
				index,
				photos: cell.photos,
				label: cell.photos >= 1000 ? `${Math.round(cell.photos / 100) / 10}k` : String(cell.photos)
			}
		}));
		if (!map || !ready) return;
		(map.getSource(CELLS) as GeoJSONSource).setData({ type: 'FeatureCollection', features });
	});

	// Close up, the cells are pictures: markers of the page, a few hundred at most (the page asks
	// for them only then), over the circles, which are hidden meanwhile.
	let pictureMarkers: Marker[] = [];
	$effect(() => {
		const shown = pictures;
		const list = cells;
		if (!map || !ready) return;
		for (const marker of pictureMarkers) marker.remove();
		pictureMarkers = [];
		for (const layer of [CELL_CIRCLES, CELL_COUNTS]) {
			if (map.getLayer(layer))
				map.setLayoutProperty(layer, 'visibility', shown ? 'none' : 'visible');
		}
		if (!shown) return;
		for (const cell of list) {
			const element = document.createElement('button');
			element.type = 'button';
			element.className = 'steward-picture';
			const image = document.createElement('img');
			image.src = thumbnailUrl(cell.cover_id, 'thumbnail', 0, cell.cover_version);
			image.alt = '';
			image.loading = 'lazy';
			element.append(image);
			if (cell.photos > 1) {
				const number = document.createElement('span');
				number.textContent = String(cell.photos);
				element.append(number);
			}
			element.addEventListener('click', (event) => {
				event.stopPropagation();
				oncell(cell);
			});
			// At the place of the photo shown, not on the average of the cell: with the photos of the
			// cell spread, the average may be tens of metres from where this one was taken. The tip of
			// the tail under the picture is that place (the tail is 7 px tall).
			pictureMarkers.push(
				new Marker({ element, anchor: 'bottom', offset: [0, -7] })
					.setLngLat([cell.cover_lon, cell.cover_lat])
					.addTo(map)
			);
		}
	});

	/** The photos behind what the click hit, if it hit a point or a numbered circle. */
	async function clickedDots(instance: MapLibreMap, event: MapMouseEvent): Promise<void> {
		const [feature] = instance.queryRenderedFeatures(event.point, { layers: [DOT_CIRCLES] });
		if (!feature) return;
		const cluster = feature.properties.cluster_id as number | undefined;
		if (cluster === undefined) {
			ondots([feature.properties.id as string]);
			return;
		}
		const source = instance.getSource(DOTS) as GeoJSONSource;
		const leaves = await source.getClusterLeaves(cluster, Infinity, 0);
		ondots(leaves.map((leaf) => leaf.properties?.id as string));
	}

	$effect(() => {
		if (!map) return;
		currentMarker?.remove();
		currentMarker = current
			? new Marker({ element: pinElement('current', m.map_current()), anchor: 'bottom' })
					.setLngLat([current.lon, current.lat])
					.addTo(map)
			: undefined;
	});

	// The picture in the head of the pin: another pin for another one.
	let pinPicture: string | null = null;
	$effect(() => {
		if (!map) return;
		if (pickedMarker && pinPicture !== pickedPicture) {
			pickedMarker.remove();
			pickedMarker = undefined;
		}
		if (!picked) {
			pickedMarker?.remove();
			pickedMarker = undefined;
			return;
		}
		if (!pickedMarker) {
			pinPicture = pickedPicture;
			pickedMarker = new Marker({
				element: pinElement('picked', m.map_picked(), pickedPicture),
				anchor: 'bottom',
				draggable: true
			})
				.setLngLat([picked.lon, picked.lat])
				.addTo(map);
			pickedMarker.on('dragend', () => {
				const at = pickedMarker?.getLngLat();
				if (!at) return;
				const point = { lat: at.lat, lon: at.lng };
				if (ondragpin) ondragpin(point);
				else onpick(point);
			});
		} else {
			pickedMarker.setLngLat([picked.lon, picked.lat]);
		}
	});

	// What the map draws of the suggestions. The rest (the state of a run, its place in the queue)
	// changes while the page looks for results every few seconds, and must not redraw the map.
	const drawn = $derived(
		JSON.stringify(
			suggestions.map((s) => [
				s.key,
				s.module,
				s.color,
				s.shape,
				Boolean(s.region),
				s.candidates,
				s.track
			])
		)
	);

	// Suggestions, route and their HTML markers.
	$effect(() => {
		if (!map || !ready) return;
		// Layer colors are computed from the theme: redraw when it changes.
		void theme.resolved;
		void drawn;
		const circled = area;
		const instance = map;
		untrack(() => {
			for (const marker of overlayMarkers) marker.remove();
			overlayMarkers = [];
			closePreview();

			source(instance, 'steward-radius').setData({
				type: 'FeatureCollection',
				features: [
					...suggestions.flatMap((module) =>
						module.candidates
							.filter((c) => c.radius_m)
							.map((c) =>
								circle(
									c.latitude,
									c.longitude,
									c.radius_m ?? 0,
									resolvedColor(moduleColor(module.module, module.color)),
									`${module.key}:${c.rank}`
								)
							)
					),
					...(circled?.radius_m
						? [circle(circled.lat, circled.lon, circled.radius_m, circled.color, 'area')]
						: [])
				]
			});
			const track = route?.track ?? [];
			source(instance, 'steward-track').setData({
				type: 'FeatureCollection',
				features: [
					...(track.length > 1 ? [line(track)] : []),
					...track.map((p) =>
						point(p.longitude, p.latitude, {
							asset_id: p.asset_id,
							file_name: p.file_name,
							delta_s: p.delta_s,
							camera: p.camera,
							estimated: p.estimated,
							same_camera: p.same_camera,
							version: p.version ?? null,
							locked: p.locked ?? false,
							color: trackColor(p.delta_s),
							alpha: closeness(p.delta_s)
						})
					)
				]
			});
			const gradient = trackGradient(track);
			if (gradient) instance.setPaintProperty('steward-track-line', 'line-gradient', gradient);
			source(instance, 'steward-segment').setData(
				segment && route
					? {
							type: 'FeatureCollection',
							features: [
								{ ...line([segment.before, segment.after]), properties: { color: route.color } }
							]
						}
					: EMPTY
			);

			for (const p of track.filter((p) => p.role)) {
				const tag = document.createElement('div');
				tag.className = 'steward-tag';
				tag.textContent = `${p.role === 'before' ? m.map_before() : m.map_after()} · ${formatDelta(p.delta_s)}`;
				tag.title = p.locked ? m.locked_photo() : `${p.file_name} — ${m.photo_open_new_tab()}`;
				tag.addEventListener('click', () =>
					showPreview(instance, { lat: p.latitude, lon: p.longitude }, [p], true)
				);
				overlayMarkers.push(
					new Marker({ element: tag, anchor: 'top', offset: [0, 14] })
						.setLngLat([p.longitude, p.latitude])
						.addTo(instance)
				);
			}
			// The same numbers as in the list, through all the modules.
			const numbers = new Map(numberCandidates(suggestions).map((i) => [i.candidate, i.number]));
			for (const module of suggestions) {
				// Lowest rank on top.
				for (const c of [...module.candidates].reverse()) {
					// Shape tells modules apart without relying on color (FR-31); a guess from a part of
					// the photo has a dashed rim.
					const pin = markerElement({
						shape: module.shape,
						number: numbers.get(c) ?? c.rank,
						color: moduleColor(module.module, module.color),
						on: moduleOnColor(module.module),
						part: Boolean(module.region),
						weak: c.tier === 'weak',
						label: `${moduleName(module.module)} ${numbers.get(c) ?? c.rank}`
					});
					pin.dataset.lat = String(c.latitude);
					pin.dataset.lon = String(c.longitude);
					pin.dataset.candidate = `${module.key}:${c.rank}`;
					// Hover shows the photos the suggestion comes from; a click still picks it.
					const photos = candidatePhotos(c, module.track);
					pin.addEventListener('mouseenter', () => {
						onhighlight({ module: module.key, rank: c.rank, from: 'map' });
						if (!popupPinned && photos.length) {
							showPreview(instance, { lat: c.latitude, lon: c.longitude }, photos, false);
						}
					});
					pin.addEventListener('mouseleave', () => {
						onhighlight(null);
						if (!popupPinned) closePreview();
					});
					overlayMarkers.push(
						new Marker({ element: pin }).setLngLat([c.longitude, c.latitude]).addTo(instance)
					);
				}
			}
			overlayVersion++;
		});
	});

	$effect(() => {
		const instance = map;
		if (!instance) return;
		const markers = places.map((place) =>
			new Marker({
				element: markerElement({
					shape: 'circle',
					number: place.letter,
					color: place.color,
					on: place.on,
					part: false,
					weak: false,
					label: place.label
				})
			})
				.setLngLat([place.lon, place.lat])
				.addTo(instance)
		);
		return () => {
			for (const marker of markers) marker.remove();
		};
	});

	// The cells are loaded once per page, when the heat map is first turned on.
	$effect(() => {
		if (!heatmap || heatmapCells) return;
		loadHeatmap('coarse')
			.then((cells) => (heatmapCells = cells))
			.catch(() => {});
	});

	// The fine cells once the map comes close, a step before they are drawn.
	$effect(() => {
		if (!heatmap || heatmapFineCells || zoom < FINE_FROM_ZOOM - 1) return;
		loadHeatmap('fine')
			.then((cells) => (heatmapFineCells = cells))
			.catch(() => {});
	});

	// Also after a change of the style, which adds the layers again.
	$effect(() => {
		if (!map || !ready) return;
		const coarse = heatmap && heatmapCells !== null;
		const fine = heatmap && heatmapFineCells !== null;
		if (coarse)
			(map.getSource(HEATMAP) as GeoJSONSource).setData(heatmapFeatures(heatmapCells ?? []));
		if (fine)
			(map.getSource(HEATMAP_FINE) as GeoJSONSource).setData(
				heatmapFeatures(heatmapFineCells ?? [])
			);
		// Close up the fine cells take over; until they are loaded, the coarse ones stay.
		map.setLayerZoomRange(HEATMAP, 0, fine ? FINE_FROM_ZOOM : 24);
		map.setLayoutProperty(HEATMAP, 'visibility', coarse ? 'visible' : 'none');
		map.setLayoutProperty(HEATMAP_FINE, 'visibility', fine ? 'visible' : 'none');
	});

	// Also after a change of the style, which adds the layers again.
	$effect(() => {
		if (!map || !ready) return;
		map.setLayoutProperty(
			'steward-radius-fill',
			'visibility',
			areas === 'fill' ? 'visible' : 'none'
		);
		map.setLayoutProperty(
			'steward-radius-line',
			'visibility',
			areas === 'none' ? 'none' : 'visible'
		);
	});

	// Outline the highlighted marker; the markers themselves are not recreated.
	$effect(() => {
		void overlayVersion;
		const key = highlight ? `${highlight.module}:${highlight.rank}` : null;
		if (map && ready)
			map.setPaintProperty('steward-radius-fill', 'fill-opacity', radiusOpacity(key));
		for (const marker of overlayMarkers) {
			const element = marker.getElement();
			const shape = element.querySelector<HTMLElement>('.st-marker');
			if (element.dataset.candidate && shape) {
				const highlighted = element.dataset.candidate === key;
				if (highlighted) shape.dataset.state = 'highlight';
				else if (shape.dataset.weak) shape.dataset.state = 'weak';
				else delete shape.dataset.state;
				// Above the other markers while highlighted.
				element.style.zIndex = highlighted ? '2' : '';
			}
		}
	});

	/**
	 * Fill of the error circles: clearly visible for areas up to a city, paler for very wide ones
	 * (which would tint the whole map), strong for the highlighted suggestion.
	 */
	function radiusOpacity(highlightKey: string | null): ExpressionSpecification {
		const byRadius: ExpressionSpecification = [
			'interpolate',
			['linear'],
			['get', 'radius'],
			1000,
			0.2,
			10_000,
			0.12,
			50_000,
			0.05
		];
		return highlightKey ? ['case', ['==', ['get', 'key'], highlightKey], 0.3, byRadius] : byRadius;
	}

	function source(instance: MapLibreMap, id: string): GeoJSONSource {
		return instance.getSource(id) as GeoJSONSource;
	}

	function onclick(instance: MapLibreMap, event: MapMouseEvent) {
		if (streets.length) {
			const [street] = instance.queryRenderedFeatures(event.point, { layers: [STREET_POINTS] });
			if (street) {
				onstreet(street.properties.key as string);
				return;
			}
		}
		if (cells.length) {
			const [feature] = instance.queryRenderedFeatures(event.point, { layers: [CELL_CIRCLES] });
			const cell = feature ? cells[feature.properties.index as number] : undefined;
			if (cell) oncell(cell);
			return;
		}
		if (rings.length) {
			const [ring] = instance.queryRenderedFeatures(event.point, { layers: [RINGS] });
			if (ring) {
				onring(ring.properties.id as string);
				return;
			}
		}
		if (dots.length) {
			const onDot = instance.queryRenderedFeatures(event.point, { layers: [DOT_CIRCLES] });
			if (onDot.length || !pickBesideDots) {
				clickedDots(instance, event);
				return;
			}
		}
		// A click on a "before"/"after" label pins its photo (handled by the label itself).
		if ((event.originalEvent.target as HTMLElement | null)?.closest?.('.steward-tag')) return;
		// The first click after a pinned preview only closes it.
		if (popupPinned) {
			closePreview();
			return;
		}
		const onCandidate = (event.originalEvent.target as HTMLElement | null)?.closest?.(
			'.steward-candidate'
		);
		const { x, y } = event.point;
		const photo = onCandidate
			? []
			: instance.queryRenderedFeatures(
					[
						[x - 6, y - 6],
						[x + 6, y + 6]
					],
					{ layers: ['steward-track-points'] }
				);
		if (photo.length) showFeaturePreview(instance, photo[0], true);
		else onpick(snap(instance, event));
	}

	interface PreviewPhoto {
		asset_id: string;
		file_name: string;
		delta_s: number;
		camera: string;
		estimated: boolean;
		similarity?: number;
		local_taken_at?: string;
		version?: string | null;
		locked?: boolean;
		/** A partner's photo: whose (D-269). */
		partner?: string | null;
	}

	function showFeaturePreview(instance: MapLibreMap, feature: MapGeoJSONFeature, pinned: boolean) {
		const props = { ...(feature.properties as PreviewPhoto) };
		// Map features may carry a missing value as the text "null".
		if (!props.partner || props.partner === 'null') props.partner = null;
		const [lon, lat] = (feature.geometry as { coordinates: [number, number] }).coordinates;
		showPreview(instance, { lat, lon }, [props], pinned);
	}

	function showPreview(instance: MapLibreMap, at: LatLon, photos: PreviewPhoto[], pinned: boolean) {
		closePreview();
		popup = new Popup({
			closeButton: pinned,
			closeOnClick: false,
			focusAfterOpen: false,
			offset: 16,
			maxWidth: '15rem'
		})
			.setLngLat([at.lon, at.lat])
			.setDOMContent(previewContent(photos, pinned))
			.addTo(instance);
		popupPinned = pinned;
		popup.on('close', () => (popupPinned = false));
	}

	function closePreview() {
		popup?.remove();
		popup = undefined;
		popupPinned = false;
	}

	/** Photos a suggestion is based on, with their camera taken from the route. */
	function candidatePhotos(candidate: Candidate, track: TrackPoint[]): PreviewPhoto[] {
		return (candidate.evidence.neighbors ?? []).map((n) => ({
			...n,
			camera: track.find((p) => p.asset_id === n.asset_id)?.camera ?? ''
		}));
	}

	// Built with textContent: file names come from the library and must not be parsed as HTML.
	function previewContent(photos: PreviewPhoto[], pinned: boolean): HTMLElement {
		const box = document.createElement('div');
		box.className = 'steward-preview';
		for (const photo of photos) {
			const item = document.createElement('div');
			item.className = 'item';
			const name = document.createElement('div');
			name.className = 'name';
			const meta = document.createElement('div');
			// Map features carry their properties as strings.
			meta.textContent = neighborMeta({ ...photo, delta_s: Number(photo.delta_s) }, photo.camera);
			// A photo of the closed locked folder: neither its preview nor its name.
			const hidden = photo.locked === true || String(photo.locked) === 'true';
			if (hidden) {
				name.textContent = m.locked_photo();
				item.append(name, meta);
				box.append(item);
				continue;
			}
			const image = document.createElement('img');
			image.src = thumbnailUrl(photo.asset_id, 'thumbnail', 0, photo.version ?? null);
			image.alt = photo.file_name;
			name.textContent = photo.file_name;
			item.append(image, name, meta);
			// A partner's photo opens too, only to look at (D-269).
			if (pinned) {
				const link = document.createElement('a');
				link.href = resolve('/photo/[id]', { id: photo.asset_id });
				link.target = '_blank';
				link.rel = 'noopener';
				link.textContent = m.photo_open_new_tab();
				item.append(link);
			}
			box.append(item);
		}
		return box;
	}

	/** The clicked point, moved onto the before–after segment when the click is close to it. */
	function snap(instance: MapLibreMap, event: MapMouseEvent): LatLon {
		// A click on a suggestion marker picks exactly that suggestion.
		const pin = (event.originalEvent.target as HTMLElement | null)?.closest?.('.steward-candidate');
		if (pin instanceof HTMLElement && pin.dataset.lat && pin.dataset.lon) {
			return { lat: Number(pin.dataset.lat), lon: Number(pin.dataset.lon) };
		}
		const clicked = { lat: event.lngLat.lat, lon: event.lngLat.lng };
		if (!segment) return clicked;
		const { x, y } = event.point;
		const hit = instance.queryRenderedFeatures(
			[
				[x - SNAP_PX, y - SNAP_PX],
				[x + SNAP_PX, y + SNAP_PX]
			],
			{ layers: ['steward-segment-line'] }
		);
		if (!hit.length) return clicked;
		const a = segment.before;
		const b = segment.after;
		// Planar projection is fine at the scale of a segment.
		const k = Math.cos((a.latitude * Math.PI) / 180);
		const dx = (b.longitude - a.longitude) * k;
		const dy = b.latitude - a.latitude;
		const length = dx * dx + dy * dy;
		if (!length) return clicked;
		const t = ((clicked.lon - a.longitude) * k * dx + (clicked.lat - a.latitude) * dy) / length;
		const share = Math.min(1, Math.max(0, t));
		return { lat: a.latitude + dy * share, lon: a.longitude + (b.longitude - a.longitude) * share };
	}

	function point(lon: number, lat: number, properties = {}): Feature {
		return { type: 'Feature', properties, geometry: { type: 'Point', coordinates: [lon, lat] } };
	}

	function line(points: Pick<TrackPoint, 'latitude' | 'longitude'>[]): Feature {
		return {
			type: 'Feature',
			properties: {},
			geometry: { type: 'LineString', coordinates: points.map((p) => [p.longitude, p.latitude]) }
		};
	}

	function circle(lat: number, lon: number, radius: number, color: string, key: string): Feature {
		const steps = 64;
		const dLat = radius / 111_320;
		const dLon = radius / (111_320 * Math.cos((lat * Math.PI) / 180));
		const ring = Array.from({ length: steps + 1 }, (_, i) => {
			const angle = (i / steps) * 2 * Math.PI;
			return [lon + dLon * Math.cos(angle), lat + dLat * Math.sin(angle)];
		});
		return {
			type: 'Feature',
			properties: { color, radius, key },
			geometry: { type: 'Polygon', coordinates: [ring] }
		};
	}
</script>

<div class="frame">
	<!-- Always: the heat map can be turned on over any map. -->
	<MapSourceSwitcher
		sources={hasSources ? sources : []}
		{areas}
		{hasAreas}
		{auto}
		autoOn={autoActive}
		{labels}
		{heatmap}
		{year}
		{active}
		{zoom}
		{problems}
		onchoice={(id) => {
			choice = id;
			store(SOURCE_KEY, id);
		}}
		onauto={(on) => {
			autoOn = on;
			store(AUTO_KEY, on ? 'on' : 'off');
		}}
		onlabels={(on) => {
			labels = on;
			store(LABELS_KEY, on ? 'on' : 'off');
		}}
		onareas={(mode) => {
			areas = mode;
			store(AREAS_KEY, mode);
		}}
		onheatmap={(on) => {
			heatmap = on;
			store(HEATMAP_KEY, on ? 'on' : 'off');
		}}
		onyear={(picked) => (eoxYear = picked)}
	/>
	<div
		class="wrap"
		class:dimmed
		class:with-logo={activeSource?.logo_url}
		style:--_attrib-short={`'${shortAttribution(active)}'`}
	>
		<!-- svelte-ignore a11y_no_static_element_interactions -->
		<div
			class="map"
			bind:this={container}
			ondragover={(event) => {
				if (ondropasset && event.dataTransfer?.types.includes(ASSET_TYPE)) {
					event.preventDefault();
					event.dataTransfer.dropEffect = 'move';
				}
			}}
			ondrop={(event) => {
				const id = event.dataTransfer?.getData(ASSET_TYPE);
				if (!ondropasset || !id || !map) return;
				event.preventDefault();
				const box = container.getBoundingClientRect();
				const at = map.unproject([event.clientX - box.left, event.clientY - box.top]);
				ondropasset(id, { lat: at.lat, lon: at.lng });
			}}
		></div>
		{#if activeSource?.logo_url}
			<!-- Required on the map by the free plan of MapTiler; loaded from MapTiler with its tiles. -->
			<a class="logo" href="https://www.maptiler.com/" target="_blank" rel="noopener">
				<img src={activeSource.logo_url} alt={activeSource.name} width="67" height="20" />
			</a>
		{/if}
		{#if legend.length || route}
			<div class="legend st-glass st-legend" aria-hidden="true">
				{#each legend as row (row.key)}
					<div class="st-legend__row">
						<span
							class="st-marker st-marker--sm st-marker--{row.shape}"
							style:--_c={row.color}
							style:--_on="var(--gray-0)"
						>
							<!-- eslint-disable-next-line svelte/no-at-html-tags -- fixed markup from markers.ts -->
							{@html shapeSvg(row.shape)}
						</span>
						<span class="st-legend__name">{row.name}</span>
						<span class="st-legend__count">{row.count}</span>
					</div>
				{/each}
				{#if route}
					<div class="st-legend__route" class:first={!legend.length}>
						<span>{m.map_before()}</span>
						<span class="ramp" style:background={legendRamp}></span>
						<span>{m.map_after()}</span>
					</div>
					<div class="st-legend__note">{m.map_legend_closer()}</div>
				{/if}
			</div>
		{/if}
	</div>
</div>

<style>
	/* The bar above the map fits itself to the width of the map (a container query). */
	.frame {
		display: flex;
		flex-direction: column;
		width: 100%;
		height: 100%;
		container-type: inline-size;
	}
	.wrap {
		position: relative;
		flex: 1;
		min-height: 0;
		width: 100%;
	}
	.legend {
		position: absolute;
		left: var(--space-2);
		bottom: var(--space-2);
		z-index: var(--z-map-ui);
	}
	.with-logo .legend {
		bottom: calc(var(--space-2) * 2 + 20px);
	}
	.logo {
		position: absolute;
		left: var(--space-2);
		bottom: var(--space-2);
		z-index: var(--z-map-ui);
		display: block;
		line-height: 0;
	}
	.st-legend__route.first {
		padding-top: 0;
		border-top: 0;
	}
	.ramp {
		flex: 1;
		min-width: 3rem;
		height: 0.375rem;
		border-radius: var(--radius-full);
	}
	.map {
		width: 100%;
		height: 100%;
		min-height: 20rem;
	}
	.dimmed .map :global(.maplibregl-canvas) {
		filter: brightness(0.7) contrast(1.05) saturate(0.85);
	}
	/* Markers and popups are created outside the component markup, so their styles are global. */
	.map :global(.steward-candidate) {
		cursor: pointer;
	}
	.map :global(.st-pin) {
		cursor: grab;
	}
	.map :global(.st-pin--current) {
		cursor: default;
	}
	.map :global(.maplibregl-popup-content) {
		padding: var(--space-2);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface-raised);
		color: var(--color-text);
		box-shadow: var(--shadow-md);
	}
	.map :global(.maplibregl-popup-tip) {
		border-top-color: var(--color-surface-raised);
		border-bottom-color: var(--color-surface-raised);
	}
	.map :global(.maplibregl-popup-close-button) {
		color: var(--color-text-muted);
	}
	.map :global(.steward-preview) {
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
		font: var(--text-xs) / var(--leading-snug) var(--font-sans);
	}
	.map :global(.steward-preview .item) {
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
	}
	.map :global(.steward-preview .item + .item) {
		margin-top: var(--space-1-5);
		padding-top: var(--space-1-5);
		border-top: var(--border-width) solid var(--color-border);
	}
	.map :global(.steward-preview img) {
		width: 100%;
		max-height: 9rem;
		object-fit: cover;
		border-radius: var(--radius-xs);
	}
	.map :global(.steward-preview .name) {
		font-weight: var(--weight-semibold);
		word-break: break-all;
	}
	.map :global(.steward-preview a) {
		color: var(--color-accent-text);
	}
	/* A place close up: the picture of its newest photo, its number in a corner. */
	/* No `position` of its own: MapLibre places a marker with `position: absolute` and a
	   transform. A relative one stays in the flow, and every picture moved down by the ones
	   before it (the pictures stood off their places, the more the more of them). The number in
	   the corner is placed against the marker, positioned by MapLibre. */
	.map :global(.steward-picture) {
		width: 48px;
		height: 48px;
		padding: 0;
		border: 2px solid var(--gray-0);
		border-radius: var(--radius-sm);
		background: var(--color-surface-sunken);
		box-shadow: var(--shadow-md);
		cursor: pointer;
	}
	.map :global(.steward-picture:hover) {
		z-index: 1;
		border-color: var(--color-accent);
	}
	/* The tail: its tip is the place of the photo. */
	.map :global(.steward-picture::after) {
		content: '';
		position: absolute;
		left: 50%;
		bottom: -9px;
		translate: -50% 0;
		border: 6px solid transparent;
		border-top: 7px solid var(--gray-0);
		border-bottom: 0;
		filter: drop-shadow(0 1px 1px oklch(0 0 0 / 0.3));
	}
	.map :global(.steward-picture:hover::after) {
		border-top-color: var(--color-accent);
	}
	.map :global(.steward-picture img) {
		display: block;
		width: 100%;
		height: 100%;
		border-radius: calc(var(--radius-sm) - 2px);
		object-fit: cover;
	}
	.map :global(.steward-picture span) {
		position: absolute;
		top: -8px;
		right: -8px;
		min-width: 20px;
		padding: 0 5px;
		border: 2px solid var(--gray-0);
		border-radius: var(--radius-full);
		background: #0969da;
		color: var(--gray-0);
		font: var(--weight-semibold) 11px / 16px var(--font-sans);
		text-align: center;
	}
	/* "Before" / "after" labels of the route. */
	.map :global(.steward-tag) {
		padding: 0.1rem var(--space-1-5);
		border-radius: var(--radius-xs);
		background: oklch(0.2 0 0 / 0.86);
		color: var(--gray-0);
		font: var(--weight-medium) var(--text-xs) / 1.4 var(--font-sans);
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
		cursor: pointer;
		box-shadow: var(--shadow-sm);
	}
	/* Map controls and attribution on glass, as the other panels over the map. */
	.map :global(.maplibregl-ctrl-group) {
		overflow: hidden;
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-glass);
		backdrop-filter: var(--blur-glass);
		box-shadow: var(--shadow-sm);
	}
	.map :global(.maplibregl-ctrl-group button + button) {
		border-top: var(--border-width) solid var(--color-border);
	}
	.map :global(.maplibregl-ctrl-attrib) {
		margin: 0 var(--space-2) var(--space-2) 0;
		border-radius: var(--radius-xs);
		background: var(--color-glass);
		backdrop-filter: var(--blur-glass);
		color: var(--color-text-muted);
		/* 12 px: the least Esri allows for its attribution. */
		font: 0.75rem / 1.25rem var(--font-sans);
	}
	.map :global(.maplibregl-ctrl-attrib a) {
		color: inherit;
	}
	/* Collapsed: the short attribution stays visible next to (i). */
	.map :global(.maplibregl-ctrl-attrib.maplibregl-compact:not(.maplibregl-compact-show)) {
		display: flex;
		align-items: center;
		padding: 0 1.5rem 0 var(--space-1-5);
		min-height: 1.25rem;
	}
	.map :global(.maplibregl-ctrl-attrib.maplibregl-compact:not(.maplibregl-compact-show))::before {
		content: var(--_attrib-short);
		white-space: nowrap;
	}
	/* MapLibre draws its control icons dark: light ones on the dark glass. */
	:global([data-theme='dark']) .map :global(.maplibregl-ctrl-icon),
	:global([data-theme='dark']) .map :global(.maplibregl-ctrl-attrib-button) {
		filter: invert(1);
	}
	.map :global(.maplibregl-ctrl-attrib-button) {
		top: 0;
		right: 0;
		width: 1.25rem;
		height: 1.25rem;
		background-size: 1rem;
	}
</style>
