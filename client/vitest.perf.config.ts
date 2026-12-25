/**
 * Vitest config for the player performance profiles (T043, US4) — run via
 * `npm run test:perf`. Kept separate from the unit lane because these specs
 * build 10,000-piece payloads and time hot paths; they are slower and their
 * budgets are hardware-dependent (device profiles below scale the thresholds).
 */
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    include: ["tests/perf_10k.spec.ts"],
    testTimeout: 120_000,
    hookTimeout: 120_000,
  },
});
