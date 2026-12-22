# Tasks

## 1. Correct the test fixture path

- [x] 1.1 Resolve the guide from the test file's checkout root in `tests/test_posture_acceptance_tools.py`; verify the existing guide and comparison assertions pass.
- [x] 1.2 Exercise the focused test from the repository and from a temporary directory with missing and misleading guide files; verify identical success and preserve the installed package import checks.

## 2. Verify CI parity

- [x] 2.1 Run the host and installed character suites with the freshly installed wheel from outside the checkout as in CI; verify the exit status and wheel identity.
- [x] 2.2 Record independent review evidence and the nonvisual gate applicability in the change hand-off, including the tested revision and results.
