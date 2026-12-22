# Proposal

## Why

The installed-wheel CI suite runs outside the checkout, but a posture guide test resolves its input relative to the caller directory. This prevents a valid wheel from passing verification.

## What Changes

- Resolve the test's usage guide from the checkout containing the test.
- Verify the test from the repository and a temporary working directory.
- Preserve installed-wheel isolation and existing assertions.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `python-distribution`: Require host guide tests to locate their canonical input independently of the working directory.

## Impact

Affects the posture acceptance tool test and its CI verification contract. No runtime code, release version, workflow or publication changes.
