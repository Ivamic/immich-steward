// SPDX-License-Identifier: AGPL-3.0-or-later
import { describe, expect, it } from 'vitest';
import { fieldValue, sentAt, withTyped } from './dateMark.js';

describe('a date set right', () => {
	const at = '2024-05-14T10:30:15';

	it('is shown as exactly as it is known', () => {
		expect(fieldValue(at, 'exact')).toBe('2024-05-14T10:30:15');
		expect(fieldValue(at, 'hour')).toBe('2024-05-14T10:30');
		expect(fieldValue(at, 'day')).toBe('2024-05-14');
		expect(fieldValue(at, 'month')).toBe('2024-05');
		expect(fieldValue(at, 'year')).toBe('2024');
	});

	it('keeps what was not typed', () => {
		expect(withTyped(at, '2023')).toBe('2023-05-14T10:30:15');
		expect(withTyped(at, '2023-03')).toBe('2023-03-14T10:30:15');
		expect(withTyped(at, '2023-03-20T09:05')).toBe('2023-03-20T09:05:00');
		expect(withTyped(at, '2023-03-20T09:05:07')).toBe('2023-03-20T09:05:07');
		expect(withTyped(at, '')).toBeNull();
		expect(withTyped(at, '23')).toBeNull();
	});

	it('is sent to the hour without its minutes', () => {
		expect(sentAt(at, 'hour')).toBe('2024-05-14T10:00:00');
		expect(sentAt(at, 'exact')).toBe(at);
	});
});
