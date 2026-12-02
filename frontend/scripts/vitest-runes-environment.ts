// SPDX-License-Identifier: AGPL-3.0-or-later
// Node, with the modules built as for the browser: Svelte's runes (state, effects) work as in
// the app, without a DOM library.
import type { Environment } from 'vitest/environments';

export default <Environment>{
	name: 'runes',
	viteEnvironment: 'client',
	setup() {
		return { teardown() {} };
	}
};
