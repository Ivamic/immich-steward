// SPDX-License-Identifier: AGPL-3.0-or-later
// The line about a worker's cache on the Processing page (D-264): how full it is, how often it
// had what was asked, and why its disk part is smaller than set.
import type { WorkerCache } from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';

/** "120 MB", "3.1 GB". */
export function formatMegabytes(mb: number): string {
	if (mb < 1024) return m.size_mb({ n: String(Math.round(mb)) });
	const gb = mb / 1024;
	return m.size_gb({ n: gb < 10 ? gb.toFixed(1) : String(Math.round(gb)) });
}

const share = (found: number, asked: number) => `${Math.round((found / asked) * 100)}%`;

/** The parts of the line, in order; and a warning about the disk, when there is one. */
export function cacheLine(cache: WorkerCache): { parts: string[]; warning: string | null } {
	const parts = [
		m.workers_cache_memory({
			used: formatMegabytes(cache.memory_mb),
			limit: formatMegabytes(cache.memory_limit_mb)
		}),
		cache.disk_limit_mb > 0
			? m.workers_cache_disk({
					used: formatMegabytes(cache.disk_mb),
					limit: formatMegabytes(cache.disk_limit_mb)
				})
			: m.workers_cache_disk_off()
	];
	if (cache.asked_hour > 0) {
		parts.push(
			m.workers_cache_found_hour({
				hour: share(cache.found_hour, cache.asked_hour),
				total: share(cache.found, cache.asked)
			})
		);
	} else if (cache.asked > 0) {
		parts.push(m.workers_cache_found_total({ total: share(cache.found, cache.asked) }));
	}
	const warning = cache.disk_full
		? m.workers_cache_disk_full()
		: cache.disk_asked_mb > 0 && cache.disk_limit_mb < cache.disk_asked_mb
			? m.workers_cache_disk_limited({ asked: formatMegabytes(cache.disk_asked_mb) })
			: null;
	return { parts, warning };
}
