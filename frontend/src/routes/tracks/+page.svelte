<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->
<!-- The GPS tracks of the account (D-329): files of loggers, watches, phones and Google
     Timeline, read on the server (nothing leaves it), by the devices that recorded them. A file
     seldom names its device: the user names it, joins two into one, and joins the cameras that
     went with it (any number, and back). A device keeps one point a second: the same file twice,
     or a newer export of the same history, adds only what is new. -->
<script lang="ts">
	import {
		changeTrackDevice,
		deleteTrackDevice,
		deleteTrackFile,
		getTracks,
		joinTrackDevice,
		linkTrackCamera,
		loadTrack,
		moveTrackFile,
		unlinkTrackCamera,
		type TrackCamera,
		type TrackDevice,
		type TrackLoaded
	} from '#lib/api.js';
	import { errorMessage } from '#lib/errors.js';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Dialog from '#lib/ui/Dialog.svelte';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import Icon from '#lib/ui/Icon.svelte';

	let devices = $state<TrackDevice[] | null>(null);
	let cameras = $state<TrackCamera[]>([]);
	let error = $state<string | null>(null);
	let busy = $state(false);

	// Where the next files go: the device the file says, one chosen, or a new one named.
	let into = $state<string>('auto');
	let newName = $state('');
	// What the last files did, one line each.
	let results = $state<{ key: string; text: string; failed: boolean }[]>([]);
	let reading = $state<string | null>(null);
	let dragging = $state(false);
	let picker = $state<HTMLInputElement>();

	// Asked before it is done: join, delete a device or a file.
	let asking = $state<{ text: string; action: () => Promise<void> } | null>(null);
	let renaming = $state<{ id: string; name: string } | null>(null);

	const day = new Intl.DateTimeFormat(getLocale(), { dateStyle: 'medium' });
	const count = new Intl.NumberFormat(getLocale());

	async function refresh() {
		try {
			const found = await getTracks();
			devices = found.devices;
			cameras = found.cameras;
			error = null;
		} catch (e) {
			error = errorMessage(e);
		}
	}

	$effect(() => {
		refresh();
	});

	function period(from: string | null, to: string | null): string {
		if (!from || !to) return '';
		const a = day.format(new Date(from));
		const b = day.format(new Date(to));
		return a === b ? a : m.tracks_period({ from: a, to: b });
	}

	function cameraName(value: string): string {
		const found = cameras.find((c) => c.value === value);
		const [make, model] = found ? [found.make, found.model] : value.split('\u001f');
		const name = model && make && !model.startsWith(make) ? `${make} ${model}` : model || make;
		return name || m.device_unknown();
	}

	function said(one: TrackLoaded): string {
		if (one.status === 'same_file')
			return m.tracks_loaded_same({ name: one.name, same: one.same_as ?? '' });
		if (one.status === 'nothing_new')
			return m.tracks_loaded_nothing({ name: one.name, points: count.format(one.points) });
		return m.tracks_loaded_added({
			name: one.name,
			added: count.format(one.added),
			points: count.format(one.points),
			device: one.device_name ?? ''
		});
	}

	async function load(files: FileList | File[]) {
		const list = [...files];
		if (!list.length || busy) return;
		busy = true;
		results = [];
		const target =
			into === 'auto'
				? {}
				: into === 'new'
					? { device_name: newName.trim() || undefined }
					: { device_id: into };
		for (const file of list) {
			reading = file.name;
			try {
				const { files: done } = await loadTrack(file, target);
				results = [
					...results,
					...done.map((one, i) => ({
						key: `${file.name}-${i}`,
						text: said(one),
						failed: false
					}))
				];
				// The files after the first of a new device go to it too.
				const made = done.find((one) => one.device_new && one.device_id);
				if (into === 'new' && made?.device_id) into = made.device_id;
			} catch (e) {
				results = [
					...results,
					{
						key: file.name,
						text: m.tracks_failed({ name: file.name, error: errorMessage(e) }),
						failed: true
					}
				];
			}
		}
		reading = null;
		busy = false;
		if (picker) picker.value = '';
		await refresh();
	}

	async function act(action: () => Promise<unknown>) {
		busy = true;
		try {
			await action();
			error = null;
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
		await refresh();
	}

	function ask(text: string, action: () => Promise<unknown>) {
		asking = {
			text,
			action: async () => {
				asking = null;
				await act(action);
			}
		};
	}

	function drop(event: DragEvent) {
		event.preventDefault();
		dragging = false;
		if (event.dataTransfer?.files.length) load(event.dataTransfer.files);
	}

	async function rename() {
		if (!renaming) return;
		const { id, name } = renaming;
		renaming = null;
		if (name.trim()) await act(() => changeTrackDevice(id, { name: name.trim() }));
	}
</script>

<div class="page">
	<section class="intro">
		<h1>{m.tracks_heading()}</h1>
		<p class="hint">{m.tracks_hint()}</p>
	</section>

	<div
		class="drop"
		role="region"
		aria-label={m.tracks_add()}
		class:dragging
		aria-busy={busy}
		ondragover={(e) => {
			e.preventDefault();
			dragging = true;
		}}
		ondragleave={() => (dragging = false)}
		ondrop={drop}
	>
		<div class="drop__row">
			<button
				type="button"
				class="st-btn st-btn--primary"
				disabled={busy}
				onclick={() => picker?.click()}
			>
				<Icon name="cloud-upload" size={16} />
				{m.tracks_add()}
			</button>
			<label class="into">
				<span>{m.tracks_into()}</span>
				<span class="st-input st-input--sm st-input--select">
					<select bind:value={into} disabled={busy}>
						<option value="auto">{m.tracks_into_auto()}</option>
						{#each devices ?? [] as device (device.id)}
							<option value={device.id}>{device.name}</option>
						{/each}
						<option value="new">{m.tracks_into_new()}</option>
					</select>
					<span class="st-select__chev"><Icon name="chevron-down" size={14} /></span>
				</span>
			</label>
			{#if into === 'new'}
				<span class="st-input st-input--sm">
					<input
						type="text"
						maxlength="128"
						placeholder={m.tracks_new_name()}
						aria-label={m.tracks_new_name()}
						bind:value={newName}
					/>
				</span>
			{/if}
		</div>
		<p class="hint">{m.tracks_drop()}</p>
		<input
			bind:this={picker}
			class="picker"
			type="file"
			multiple
			accept=".gpx,.tcx,.kml,.geojson,.json,.zip"
			onchange={(e) => {
				const files = e.currentTarget.files;
				if (files) load(files);
			}}
		/>
		{#if reading}
			<p class="reading"><span class="st-spin"></span> {m.tracks_loading({ name: reading })}</p>
		{/if}
		{#if results.length}
			<ul class="results">
				{#each results as result (result.key)}
					<li class:failed={result.failed}>
						<Icon name={result.failed ? 'circle-alert' : 'circle-check'} size={14} />
						{result.text}
					</li>
				{/each}
			</ul>
		{/if}
	</div>

	{#if error}
		<p class="error" role="alert">{error}</p>
	{/if}

	{#if devices && !devices.length}
		<EmptyState icon="route" title={m.tracks_none()} text={m.tracks_none_text()} />
	{/if}

	{#each devices ?? [] as device (device.id)}
		{@const others = (devices ?? []).filter((d) => d.id !== device.id)}
		{@const free = cameras.filter((c) => !device.cameras.includes(c.value))}
		<article class="device" aria-busy={busy} aria-label={device.name}>
			<header>
				<Icon name="route" size={18} />
				<h2>{device.name}</h2>
				{#if !device.confirmed}
					<span class="st-badge st-badge--warning">{m.tracks_new_device()}</span>
				{/if}
				<span class="meta">
					{period(device.start_at, device.end_at)} · {m.tracks_points({
						count: count.format(device.points)
					})}
				</span>
				<span class="actions">
					<button
						type="button"
						class="st-btn st-btn--ghost st-btn--sm"
						disabled={busy}
						onclick={() => (renaming = { id: device.id, name: device.name })}
					>
						<Icon name="pencil" size={14} />
						{m.tracks_rename()}
					</button>
					{#if others.length}
						<span class="st-input st-input--sm st-input--select">
							<select
								aria-label={m.tracks_join()}
								disabled={busy}
								value=""
								onchange={(e) => {
									const target = others.find((d) => d.id === e.currentTarget.value);
									e.currentTarget.value = '';
									if (target)
										ask(m.tracks_join_confirm({ name: device.name, into: target.name }), () =>
											joinTrackDevice(device.id, target.id)
										);
								}}
							>
								<option value="" disabled>{m.tracks_join()}</option>
								{#each others as other (other.id)}
									<option value={other.id}>{other.name}</option>
								{/each}
							</select>
							<span class="st-select__chev"><Icon name="chevron-down" size={14} /></span>
						</span>
					{/if}
					<button
						type="button"
						class="st-iconbtn st-iconbtn--sm"
						title={m.tracks_delete_device()}
						aria-label={m.tracks_delete_device()}
						disabled={busy}
						onclick={() =>
							ask(m.tracks_delete_device_confirm({ name: device.name }), () =>
								deleteTrackDevice(device.id)
							)}
					>
						<Icon name="trash-2" size={16} />
					</button>
				</span>
			</header>

			<label class="st-check st-check--sm">
				<input
					type="checkbox"
					checked={device.mine}
					disabled={busy}
					onchange={(e) => {
						const mine = e.currentTarget.checked;
						act(() => changeTrackDevice(device.id, { mine }));
					}}
				/>
				<span>
					{m.tracks_mine()}
					<span class="hint">{m.tracks_mine_hint()}</span>
				</span>
			</label>

			<div class="cameras">
				<span class="label">
					{m.tracks_cameras()}
					<span class="hint">{m.tracks_cameras_hint()}</span>
				</span>
				<div class="chips">
					{#each device.cameras as camera (camera)}
						<span class="st-chip">
							<Icon name="camera" size={14} />
							{cameraName(camera)}
							<button
								type="button"
								class="st-iconbtn st-iconbtn--sm"
								title={m.tracks_camera_remove({ camera: cameraName(camera) })}
								aria-label={m.tracks_camera_remove({ camera: cameraName(camera) })}
								disabled={busy}
								onclick={() => act(() => unlinkTrackCamera(device.id, camera))}
							>
								<Icon name="x" size={12} />
							</button>
						</span>
					{/each}
					{#if free.length}
						<span class="st-input st-input--sm st-input--select">
							<select
								aria-label={m.tracks_camera_add()}
								disabled={busy}
								value=""
								onchange={(e) => {
									const camera = e.currentTarget.value;
									e.currentTarget.value = '';
									if (camera) act(() => linkTrackCamera(device.id, camera));
								}}
							>
								<option value="" disabled>{m.tracks_camera_add()}</option>
								{#each free as camera (camera.value)}
									<option value={camera.value}>{cameraName(camera.value)} ({camera.count})</option>
								{/each}
							</select>
							<span class="st-select__chev"><Icon name="chevron-down" size={14} /></span>
						</span>
					{/if}
				</div>
			</div>

			<table class="files">
				<caption>{m.tracks_files()}</caption>
				<tbody>
					{#each device.files as file (file.id)}
						<tr>
							<td class="name" title={file.name}>{file.name}</td>
							<td>{period(file.start_at, file.end_at)}</td>
							<td class="count">
								{m.tracks_file_points({
									points: count.format(file.points),
									added: count.format(file.added)
								})}
							</td>
							<td class="file-actions">
								{#if others.length}
									<span class="st-input st-input--sm st-input--select">
										<select
											aria-label={m.tracks_file_move()}
											disabled={busy}
											value=""
											onchange={(e) => {
												const target = e.currentTarget.value;
												e.currentTarget.value = '';
												if (target) act(() => moveTrackFile(file.id, { device_id: target }));
											}}
										>
											<option value="" disabled>{m.tracks_file_move()}</option>
											{#each others as other (other.id)}
												<option value={other.id}>{other.name}</option>
											{/each}
										</select>
										<span class="st-select__chev"><Icon name="chevron-down" size={14} /></span>
									</span>
								{/if}
								<button
									type="button"
									class="st-iconbtn st-iconbtn--sm"
									title={m.tracks_file_delete()}
									aria-label={m.tracks_file_delete()}
									disabled={busy}
									onclick={() =>
										ask(m.tracks_file_delete_confirm({ name: file.name }), () =>
											deleteTrackFile(file.id)
										)}
								>
									<Icon name="trash-2" size={14} />
								</button>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</article>
	{/each}
</div>

{#if asking}
	<Dialog title={m.tracks_heading()} onclose={() => (asking = null)}>
		<p>{asking.text}</p>
		{#snippet footer()}
			<button type="button" class="st-btn st-btn--secondary" onclick={() => (asking = null)}
				>{m.tracks_cancel()}</button
			>
			<button type="button" class="st-btn st-btn--danger" onclick={() => asking?.action()}
				>{m.tracks_go_on()}</button
			>
		{/snippet}
	</Dialog>
{/if}

{#if renaming}
	<Dialog title={m.tracks_rename()} onclose={() => (renaming = null)}>
		<form
			id="rename-track-device"
			onsubmit={(e) => {
				e.preventDefault();
				rename();
			}}
		>
			<span class="st-input">
				<!-- svelte-ignore a11y_autofocus -->
				<input
					type="text"
					maxlength="128"
					aria-label={m.tracks_rename()}
					bind:value={renaming.name}
					autofocus
				/>
			</span>
		</form>
		{#snippet footer()}
			<button type="button" class="st-btn st-btn--secondary" onclick={() => (renaming = null)}
				>{m.tracks_cancel()}</button
			>
			<button type="submit" class="st-btn st-btn--primary" form="rename-track-device"
				>{m.tracks_save()}</button
			>
		{/snippet}
	</Dialog>
{/if}

<style>
	.page {
		display: flex;
		flex-direction: column;
		gap: var(--space-4);
		max-width: 56rem;
		padding: var(--space-4);
		margin-bottom: var(--space-10);
	}
	h1,
	h2,
	p {
		margin: 0;
	}
	h1 {
		font-size: var(--text-xl);
	}
	h2 {
		font-size: var(--text-base);
	}
	.intro {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
	}
	.hint,
	.meta {
		font-size: var(--text-sm);
		color: var(--color-text-muted);
	}
	.drop {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
		padding: var(--space-4);
		border: var(--border-width) dashed var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface);
	}
	.drop.dragging {
		border-color: var(--color-accent);
	}
	.drop__row,
	.into,
	header,
	.actions,
	.chips,
	.file-actions {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--space-2);
	}
	.into {
		font-size: var(--text-sm);
	}
	.picker {
		display: none;
	}
	.reading {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		font-size: var(--text-sm);
	}
	.results {
		margin: 0;
		padding: 0;
		list-style: none;
		font-size: var(--text-sm);
	}
	.results li {
		display: flex;
		align-items: center;
		gap: var(--space-1);
		color: var(--color-success-text);
	}
	.results li.failed,
	.error {
		color: var(--color-danger-text);
	}
	.device {
		display: flex;
		flex-direction: column;
		gap: var(--space-3);
		padding: var(--space-3);
		border: var(--border-width) solid var(--color-border);
		border-radius: var(--radius-md);
		background: var(--color-surface);
	}
	.device[aria-busy='true'] {
		opacity: 0.8;
	}
	.actions {
		margin-left: auto;
	}
	.cameras {
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
		font-size: var(--text-sm);
	}
	.label {
		display: flex;
		flex-direction: column;
	}
	.files {
		width: 100%;
		border-collapse: collapse;
		font-size: var(--text-sm);
	}
	.files caption {
		text-align: left;
		font-weight: 600;
		padding-bottom: var(--space-1);
	}
	.files td {
		padding: var(--space-1) var(--space-2) var(--space-1) 0;
		border-top: var(--border-width) solid var(--color-border);
		vertical-align: middle;
	}
	.files .name {
		max-width: 18rem;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.files .count {
		color: var(--color-text-muted);
		white-space: nowrap;
	}
	.file-actions {
		justify-content: flex-end;
	}
</style>
