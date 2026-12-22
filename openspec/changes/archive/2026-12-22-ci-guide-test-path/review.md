# Independent review

**Verdict: PASS WITH NOTES.** All in-scope verification passed. The host suite retains its documented exclusions and environment-dependent skips.

## Candidate

- Base commit: `b78d1c9ec7d71b7de9e7f46943b54e4b7b962ccd`.
- Test file SHA-256: `8d004fed9395db169e4ada1c8679bc4dbed5e5d43c49e1cc9a819abbcc0da0f1`.
- Guide SHA-256: `fa95110109b643c3a86d75653ccba5d6f68dc7b0daa0bbf2b83ac24568b7b81f`.
- Freshly built reviewer wheel: `humanmotionlib-0.4.0-py3-none-any.whl`, SHA-256 `92c9784befc73f00da43dfc8fb6df09acd729e84d5dff85962debe4b6e2f7d23`.
- Installed runtime manifest SHA-256: `fd679b37617066ac40c436fc088847c7934c95c8fb8c7e344c766f2346664014` in both independent environments.
- Source diff: one call in `tests/test_posture_acceptance_tools.py` now resolves `docs/usage.md` from the checked-out test file. The disposable source copies were taken from the working tree's tracked files and retained the exact test hash.

## Scenario checklist

| Scenario | Automatable check | Result |
| --- | --- | --- |
| Start verification after the candidate is available | Inspect unchanged workflow dependencies | Static inspection passed; GitHub build/upload execution outside local scope |
| Check the actual wheel in CI | Fresh wheel installation and host suite execution | PASS, both installed environments preflight and corrected host suite |
| Prove the installed artifact has no checkout dependency | Installed character acceptance with decoy cwd and import checks | PASS, 7 tests |
| Allocate acceptance within the selected external workspace | Installed character acceptance in disposable workspace | PASS, 7 tests including explicit workspace use |
| Check the exact source revision selected by a reusable caller | Inspect unchanged workflow revision and wheel hash wiring | Static inspection passed; live downstream retry outside local scope |
| Locate host test guide outside the checkout | Execute from root, empty cwd, and cwd containing unrelated guide | PASS, 1 test in each directory, plus full host suite |

`openspec validate ci-guide-test-path --strict` and `git diff --check` passed. The path expression anchors the checkout root independently of the caller directory, and the existing staging helper and guide assertions are unchanged. The installed-wheel workflow clears PYTHONPATH and PYTHONHOME, installs the received wheel, verifies its SHA-256 and sets the source root explicitly.

## Independent execution

- The reviewer build used CPython 3.14.6, uv 0.14.0, `uv build --wheel`, `uv venv` and `uv pip install` of the actual wheel with constraints derived from the lock. Preflight in both environments recorded interpreter, prefixes, sys.path, distribution versions and import origins, absence of .pth entries, runtime manifest, cache location and successful `uv pip check` (8 packages).
- Installed dependencies: PyYAML 6.0.3, jsonschema 4.26.0, Pillow 12.3.0, referencing 0.37.0, attrs 26.1.0, jsonschema-specifications 2025.9.1 and rpds-py 2026.9.1. Their import origins and the HML origin were within each owned environment.
- Focused `PostureAcceptanceToolTests.test_guide_and_native_comparison`: checkout cwd (1/1, 0.012 s), empty external cwd (1/1, 0.011 s), external cwd with `docs/usage.md` containing unrelated text (1/1, 0.010 s). The test imported HML from the installation, retained existing guide assertions and succeeded in all three cases.
- Independent character installation: the decoy cwd also contained `characters/poison.yaml` and a source-shaped pyproject; selected workspace and acceptance root were disjoint from that cwd and the installation. All 7 tests passed in 86.232 s (exit 0).
- Corrected independent host run imported the installed `humanmotionlib.check_host`, used the disposable source checkout with a CI-created `build/`, set `HUMANMOTIONLIB_SOURCE_ROOT`, cleared PYTHONPATH, PYTHONHOME and HML_ACCEPTANCE_* and ran the same discovery and runner as `.github/workflows/package.yml`. Result: 623 selected, 612 passed, 11 skipped, exit 0, 5873.885 s. `test_guide_and_native_comparison` and `test_full_verifier_reports_delivered_fault_context_with_coherent_receipts` both passed.
- Host discovery excluded 6 real Blender backend and 2 real Blender pipeline fault tests. Eleven skips comprised 7 character-installation tests (run separately and passed), 1 real-process cleanup inspection test (requires process-inspection access), 1 controlled publication integration (requires HML_CONTROLLED_WHEEL), and 2 real PyGithub release dependency tests (release dependency group absent). Host/character evidence does not establish real Blender or publication acceptance.

## Attempt history and finding disposition

| ID | Severity | Scenario | Evidence and resolution |
| --- | --- | --- | --- |
| R1 | resolved environment blocker | Check the actual wheel in CI | Initial independent `uv build --offline --wheel` failed to resolve `setuptools==83.0.0` in the owned cache and its escalated retry was interrupted. A new review root successfully rebuilt and installed the wheel with network access. |
| R2 | resolved reviewer harness error | Check the actual wheel in CI | The first host run selected 623 tests, returned exit 1 with one error and 11 skips in 6146.667 s. Its source-only checkout lacked `build/`, which the CI install step creates. The traceback for the delivered-fault-context test was `FileNotFoundError` in `tests/run_roots.py` when enumerating that missing directory. A fresh source checkout and environment with the correct CI setup ran the full 623-test suite successfully. Focused and character evidence from the first successful installation retain their own identity. |

No open product findings.

## Evidence identities (before role cleanup)

| Reviewer run | Evidence | SHA-256 |
| --- | --- | --- |
| try-2_review | preflight.log | bf4d5a8f3b4f273dda41933082892f84aeab329396bb482a054e040c3a942964 |
| try-2_review | focused-checkout.log | df4d7051f3ef9ab37ff9aa925bfd922a17aee734361060e6437d9c2e2bc9b2ac |
| try-2_review | focused-empty-cwd.log | 30c21f46ba5e02dd895e2fc3500fafe47642db2085d5b21f2a00ceca13289f03 |
| try-2_review | focused-decoy-cwd.log | e3bdc3126178a509000e185475132f35120bf81a9daf2337d74a16675cd4350a |
| try-2_review | character.log | 311ec28200ef8988d169b5e0642719cd314acf66a293495bcb1a8660911d6060 |
| try-2_review | host.log (invalid setup) | faa6d58d668139fe2f059756bacff5044e7b82bd73df03bf3c6af9f871d0c242 |
| try-3_host-check | preflight.log | ec5cfa3a6967d01aa15d89d8c928da1df6faab5859d252ec29a444ebd0ab47a0 |
| try-3_host-check | host.log (corrected) | 88ed5e033753c40dcdc0f7a22aa8dfdf7d4152f3d07b83c8dceccf285569226f |

## Scope, visual gates and cleanup

The implementation changes a checkout-owned test input lookup. No runtime code, dependency declaration, source data, visual artifact or release workflow change was observed. No new external source material was introduced. Early and final visual gates are not applicable to this test-only change. Real Blender render acceptance and numerical generation gates are outside this change. Existing licensing, provenance and resource files are unchanged.

Reviewer cleanup completed after both host attempts and the character suite exited. Escalated process and open-file inspection (ps and lsof) confirmed absence of activity in the selected owned roots, and resolved-path checks confirmed containment. Directory traversal did not follow symlinks. The three removed reviewer roots and logical file bytes were:

| Path | Removed bytes |
| --- | ---: |
| `build/ci-guide-test-path_r1_reviewer_try-1_review/` | 36,164,506 |
| `build/ci-guide-test-path_r1_reviewer_try-2_review/` | 4,687,928,372 |
| `build/ci-guide-test-path_r1_reviewer_try-3_host-check/` | 4,630,201,486 |
| Total | 9,354,294,364 |

All three paths were confirmed absent. Pending cleanup failures: none. The durable review retains attempt history, separate evidence identities, test results and limitations.
