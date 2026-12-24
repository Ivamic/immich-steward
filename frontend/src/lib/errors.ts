// SPDX-License-Identifier: AGPL-3.0-or-later
// Turns API error codes into messages in the current language.
import { ApiError } from '#lib/api.js';
import { m } from '#lib/paraglide/messages.js';

export function errorMessage(error: unknown): string {
	if (!(error instanceof ApiError)) return m.error_unexpected();
	const p = error.params;
	switch (error.code) {
		case 'core_unreachable':
			return m.error_core_unreachable();
		case 'core_timeout':
			return m.error_core_timeout();
		case 'database_shared_memory':
			return m.error_database_shared_memory();
		case 'too_many_photos':
			return m.error_too_many_photos({ max: String(p.max ?? '') });
		case 'invalid_request':
		case 'date_fixed_needs_precision':
		case 'date_fixed_needs_date':
		case 'day_way_own':
			return m.error_invalid_request();
		case 'track_file_unknown':
			return m.error_track_file_unknown();
		case 'track_file_broken':
			return m.error_track_file_broken();
		case 'track_file_empty':
			return m.error_track_file_empty();
		case 'track_file_too_big':
			return m.error_track_file_too_big({ most: String(p.most_mb ?? '') });
		case 'track_device_not_found':
		case 'track_file_not_found':
			return m.error_track_gone();
		case 'track_shift_too_far':
			return m.error_track_shift_too_far();
		case 'track_device_same':
			return m.error_track_device_same();
		case 'server_not_configured':
			return m.error_server_not_configured();
		case 'not_authenticated':
			return m.error_not_authenticated();
		case 'immich_unreachable':
			return m.error_immich_unreachable();
		case 'immich_invalid_api_key':
			return m.error_immich_invalid_api_key();
		case 'immich_missing_permissions': {
			const list = Array.isArray(p.permissions) ? p.permissions.join(', ') : '';
			return list
				? m.error_immich_missing_permissions({ permissions: list })
				: m.error_immich_permission_denied();
		}
		case 'immich_unsupported_version':
			return m.error_immich_unsupported_version({ version: String(p.version ?? '?') });
		case 'immich_invalid_credentials':
			return m.error_immich_invalid_credentials();
		case 'immich_password_login_failed':
			return m.error_immich_password_login_failed();
		case 'locked_password_login_failed':
			return m.error_locked_password_login_failed();
		case 'locked_wrong_pin':
			return m.error_locked_wrong_pin({ left: String(p.left ?? '') });
		case 'locked_pin_paused': {
			const until = typeof p.until === 'string' ? new Date(p.until) : null;
			const time = until ? until.toLocaleTimeString([], { timeStyle: 'short' }) : '';
			return m.error_locked_pin_paused({ time });
		}
		case 'locked_no_pin':
			return m.locked_no_pin();
		case 'locked_closed':
			return m.error_locked_closed();
		case 'locked_session_lost':
			return m.error_locked_session_lost();
		case 'locked_not_connected':
			return m.error_locked_not_connected();
		case 'locked_wrong_password':
			return m.error_locked_wrong_password();
		case 'locked_other_user':
			return m.error_locked_other_user();
		case 'map_source_needs_key':
			return m.error_map_source_needs_key();
		case 'map_source_not_enabled':
			return m.error_map_source_not_enabled();
		case 'immich_smart_search_off':
			return m.error_immich_smart_search_off();
		case 'immich_error':
			return m.error_immich_error();
		case 'group_not_found':
			return m.error_group_not_found();
		case 'check_not_found':
			return m.error_check_not_found();
		case 'groups_busy':
			return m.error_groups_busy();
		case 'location_null_island':
			return m.error_location_null_island();
		case 'location_clear_failed':
			return m.error_location_clear_failed();
		case 'location_changed_in_immich':
			return m.error_location_changed_in_immich();
		case 'location_nothing_to_undo':
			return m.error_location_nothing_to_undo();
		case 'rotate_not_supported':
			return m.error_rotate_not_supported();
		case 'street_unavailable':
			return m.street_problem_unavailable();
		case 'rotate_in_progress':
			return m.error_rotate_in_progress();
		case 'album_read_only':
			return m.error_album_read_only();
		case 'album_not_owned':
			return m.error_album_not_owned();
		case 'album_not_found':
			return m.error_album_not_found();
		default:
			return m.error_unexpected();
	}
}
