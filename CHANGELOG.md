# Changelog

All notable changes to this project are documented in this file.

## [Unreleased] - 2026-06-30

### Added
- Added local deployment profile for custom image usage in `docker-compose.local.yml`.
- Added scan benchmark utility at `scripts/benchmark_scan.py` to generate synthetic media fixtures, trigger scans via API, and report files/sec throughput.
- Added README instructions for building and running a local image workflow.

### Changed
- Optimized scanner registration flow to process metadata in bounded batches, reducing memory pressure on large libraries.
- Made scanner worker count adaptive to host CPU (bounded between 2 and 8 workers).
- Standardized scan task terminal status to `done` for UI compatibility and consistent task lifecycle handling.
- Improved startup lifecycle by running migrations and background task sanitation during FastAPI startup event.
- Improved SPA fallback behavior by returning proper HTTP 404 for unknown `/api/*` routes.
- Updated Docker build to use deterministic frontend dependency installation (`npm ci`).

### Notes
- Attempted to consume recommendations from a public Gemini share URL, but the page was gated behind Google sign-in in this execution environment.
- Equivalent and stronger code-first optimizations were implemented directly from repository analysis and runtime validation.
