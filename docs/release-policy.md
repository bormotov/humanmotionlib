# Posture source compatibility and rollback

Version 0.4.0 introduces the additive `hml-consumer-motion/v2` posture source. Existing v1 sources and diagnostic requests retain their contracts. A v2 source requires a 0.4.0 installation and cannot be passed to 0.3.4. Prepared inputs are bound to their producing package identity. Keep the producing environment available when replay is required.

To roll back, restore the pinned 0.3.4 environment and use v1 sources and prepared inputs produced by that version. Retain v2 source documents and regenerate them in a compatible environment when needed. A v2 geometric target has no automatic v1 conversion.

The existing main-branch version-increase release workflow governs publication. The version change alone does not publish a release during development. Publication remains subject to the project's verification and visual approval gates.
