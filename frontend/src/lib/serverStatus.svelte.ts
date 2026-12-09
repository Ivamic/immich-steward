// SPDX-License-Identifier: AGPL-3.0-or-later
// The state of the server (core, Immich, database), shared by the Status page and the mark of
// its menu item: an error (something does not work) or a warning (works, but a setting of the
// server should change).
import { ApiError, getHealth, type Health } from '#lib/api.js';

export type ServerProblem = 'error' | 'warning';

/** What the state of the server asks of the admin; null: nothing. */
export function serverProblem(health: Health | null, coreReachable: boolean): ServerProblem | null {
	if (!coreReachable) return 'error';
	if (!health) return null;
	const { database: db, immich } = health;
	if (!db.ok || !db.pgvector_version) return 'error';
	if (!immich.configured || !immich.reachable || immich.supported === false) return 'error';
	if ((db.shared_memory_errors ?? 0) > 0 || db.collation_changed) return 'warning';
	return null;
}

class ServerStatus {
	health = $state<Health | null>(null);
	coreReachable = $state(true);
	loading = $state(false);

	get problem(): ServerProblem | null {
		return serverProblem(this.health, this.coreReachable);
	}

	async refresh() {
		this.loading = true;
		try {
			this.health = await getHealth();
			this.coreReachable = true;
		} catch (error) {
			// Only a core that does not answer at all is its error; another answer (an old core
			// without the page) says nothing about the server.
			if (error instanceof ApiError && error.status === 0) {
				this.health = null;
				this.coreReachable = false;
			}
		} finally {
			this.loading = false;
		}
	}
}

export const serverStatus = new ServerStatus();
