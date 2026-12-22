# Design

## Context

The CI host suite runs from RUNNER_TEMP after installing the wheel. The guide test passes a relative path to the staging helper.

## Goals / Non-Goals

Make the test independent of the invocation directory. Runtime resource lookup, CI isolation and release policy remain unchanged.

## Decisions

Resolve the checkout root using `Path(__file__).resolve().parents[1]` in the test and pass its `docs/usage.md` path to the helper. This follows nearby tests and keeps the helper's explicit input contract intact.

Run the focused test from a temporary directory with no guide and with a misleading guide. Use the same installed environment and test discovery approach as CI for the external run.

## Risks / Trade-offs

The test requires the checkout's guide as a test fixture. Keep that dependency in the test only and retain installed-package import checks.

## Migration Plan

Apply the test change and verify both working directories. Reverting the test change restores the previous behavior. No data migration is needed.
