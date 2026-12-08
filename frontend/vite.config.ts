// SPDX-License-Identifier: AGPL-3.0-or-later
import { defineConfig } from 'vitest/config';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';
import { paraglideVitePlugin } from '@inlang/paraglide-js';

// Core API address for the dev server proxy (`pnpm dev`).
const coreUrl = process.env.STEWARD_CORE_URL ?? 'http://127.0.0.1:8080';

export default defineConfig({
	plugins: [
		paraglideVitePlugin({
			project: './project.inlang',
			outdir: './src/lib/paraglide',
			// Static SPA: no locale in URLs; remember the user's choice in the browser.
			strategy: ['localStorage', 'preferredLanguage', 'baseLocale']
		}),
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			// SPA: every unknown path is served index.html by the core.
			adapter: adapter({ fallback: 'index.html' })
		})
	],
	// Readable names in the profiles of the benchmarks (`bench/scroll.bench.ts`).
	build: { minify: process.env.BENCH_NO_MINIFY ? false : undefined },
	server: {
		proxy: { '/api': coreUrl }
	},
	test: {
		expect: { requireAssertions: true },
		projects: [
			{
				extends: './vite.config.ts',
				test: {
					name: 'server',
					environment: 'node',
					include: ['src/**/*.{test,spec}.{js,ts}'],
					exclude: ['src/**/*.svelte.{test,spec}.{js,ts}']
				}
			},
			{
				// Runes (state, effects) as in the browser, without one: Svelte's client build.
				extends: './vite.config.ts',
				resolve: { conditions: ['browser'] },
				test: {
					name: 'runes',
					environment: './scripts/vitest-runes-environment.ts',
					include: ['src/**/*.svelte.{test,spec}.{js,ts}']
				}
			}
		]
	}
});
