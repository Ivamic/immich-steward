// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import type { Health } from './api.js';
import { serverProblem } from './serverStatus.svelte.js';

function health(change: (h: Health) => void = () => {}): Health {
	const h: Health = {
		status: 'ok',
		version: '0.18.0',
		database: { ok: true, server_version: '17', pgvector_version: '0.8', error: null },
		immich: { configured: true, reachable: true, version: '2.6.0', supported: true }
	};
	change(h);
	return h;
}

describe('serverProblem', () => {
	it('is nothing on a healthy server, also of an older core without the memory count', () => {
		expect(serverProblem(health(), true)).toBeNull();
		expect(
			serverProblem(
				health((h) => (h.database.shared_memory_errors = 0)),
				true
			)
		).toBeNull();
	});

	it('is nothing while the state is not known yet', () => {
		expect(serverProblem(null, true)).toBeNull();
	});

	it('is an error when something does not work', () => {
		expect(serverProblem(null, false)).toBe('error');
		expect(
			serverProblem(
				health((h) => (h.database.ok = false)),
				true
			)
		).toBe('error');
		expect(
			serverProblem(
				health((h) => (h.database.pgvector_version = null)),
				true
			)
		).toBe('error');
		expect(
			serverProblem(
				health((h) => (h.immich.reachable = false)),
				true
			)
		).toBe('error');
		expect(
			serverProblem(
				health((h) => (h.immich.configured = false)),
				true
			)
		).toBe('error');
		expect(
			serverProblem(
				health((h) => (h.immich.supported = false)),
				true
			)
		).toBe('error');
	});

	it('is a warning when the database ran out of shared memory', () => {
		expect(
			serverProblem(
				health((h) => (h.database.shared_memory_errors = 2)),
				true
			)
		).toBe('warning');
	});

	it('is a warning when the indexes wait for the new rules of sorting text', () => {
		expect(
			serverProblem(
				health((h) => (h.database.collation_changed = true)),
				true
			)
		).toBe('warning');
	});

	it('puts an error before the warning', () => {
		const both = health((h) => {
			h.database.shared_memory_errors = 2;
			h.immich.reachable = false;
		});
		expect(serverProblem(both, true)).toBe('error');
	});
});
