// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import type { WorkerCache } from '#lib/api.js';
import { cacheLine, formatMegabytes } from './workerCache.js';

const cache = (change: Partial<WorkerCache> = {}): WorkerCache => ({
	memory_mb: 120,
	memory_limit_mb: 512,
	disk_mb: 3000,
	disk_limit_mb: 8192,
	disk_asked_mb: 8192,
	disk_full: false,
	asked_hour: 400,
	found_hour: 300,
	asked: 1000,
	found: 700,
	from_disk: 500,
	...change
});

describe('cacheLine', () => {
	it('tells the sizes and how often the cache had it', () => {
		const { parts, warning } = cacheLine(cache());
		expect(parts).toHaveLength(3);
		expect(parts[0]).toContain('120 MB');
		expect(parts[1]).toContain('8.0 GB');
		expect(parts[2]).toContain('75%');
		expect(parts[2]).toContain('70%');
		expect(warning).toBeNull();
	});

	it('says why the disk is smaller than set, or off', () => {
		expect(cacheLine(cache({ disk_limit_mb: 2048 })).warning).toContain('8.0 GB');
		const full = cacheLine(cache({ disk_limit_mb: 0, disk_full: true }));
		expect(full.warning).not.toBeNull();
		expect(full.parts[1]).not.toContain('GB');
	});

	it('leaves out the share before anything was asked', () => {
		expect(
			cacheLine(cache({ asked_hour: 0, found_hour: 0, asked: 0, found: 0 })).parts
		).toHaveLength(2);
	});
});

describe('formatMegabytes', () => {
	it('goes to GB from 1024 MB', () => {
		expect(formatMegabytes(512)).toContain('512');
		expect(formatMegabytes(20480)).toContain('20');
	});
});
