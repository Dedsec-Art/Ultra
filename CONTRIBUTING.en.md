# Contributing

**Language:** [Deutsch](CONTRIBUTING.md) · English

Thank you for helping us improve Ultra. We welcome bug reports, ideas,
documentation, tests, and code—including your first open-source contribution.

## Where to Go

- **Questions and early-stage ideas:** [GitHub Discussions](https://github.com/Dedsec-Art/Ultra/discussions)
- **Reproducible bugs:** [Open a bug report](https://github.com/Dedsec-Art/Ultra/issues/new/choose)
- **Specific improvements:** Link the relevant issue or discussion, then open a
  pull request
- **Security vulnerabilities:** Use only the confidential reporting channel
  described in [SECURITY.en.md](SECURITY.en.md)

Please discuss larger features first. This allows us to agree on the goal,
security requirements, and user experience before substantial work begins.

## Submitting a Contribution

1. Fork the repository and create a focused branch, for example
   `feature/better-order-detection` or `fix/scan-cancel`.
2. Install the dependencies with `Ultra setup.bat`.
3. Implement one cohesive change. Bug fixes require a regression test; visible
   features also require appropriate documentation.
4. Run the privacy scanner and the complete test suite.
5. Open a pull request describing the problem, solution, impact, and test
   results. Use `Fixes #123` when the pull request should close an issue.

## Technical Guardrails

1. Keep changes small and easy to review.
2. Do not commit real API keys, disc names, user paths, logs, or media files.
3. Never guess uncertain episode-order results: `None` is better than an
   incorrect assignment.
4. Always write JSON and INI state atomically.
5. Never modify audio or video streams in the 1:1 workflow.
6. Core functions must uphold the “never raises” contract: catch errors and
   return `None` or a safe default instead of propagating an uncertain state.
7. Collect credentials only through the user interface and store them with
   Windows DPAPI; never put plaintext keys in code, examples, or tests.

## Testing

```powershell
python tools\check_public_tree.py
python -m unittest discover -s ripper_py\tests
python -m ripper_py.tests.run_all
```

Every bug fix must include a regression test in the same change. Tests must use
synthetic names, paths, and key placeholders.

## Review and Release

Pull requests are reviewed for correctness, readability, security, privacy, and
performance. All GitHub CI checks must pass. Questions and change requests are
part of collaborative development and will be communicated clearly and
respectfully.

Accepted contributions are merged into `main`. User-facing changes appear in
the changelog and in a subsequent GitHub release; no specific release date can
be guaranteed. When creating a release, GitHub can generate an overview grouped
by labels for new features, bug fixes, documentation, and dependencies, and can
credit the contributors involved.

## Commit Privacy

Before your first commit, configure your preferred public display name and the
GitHub-provided `noreply` address locally for this repository. Otherwise, a
private email address may remain permanently visible in the Git history.

## Pull Requests

The description should state the problem, solution, security impact, and tests
performed. Do not include personal or confidential information in the pull
request, screenshots, attachments, or CI logs.

By submitting a contribution, you confirm that you have the necessary rights to
it and that it may be published under the project's [MIT License](LICENSE).
Collaboration is governed by the
[Code of Conduct](CODE_OF_CONDUCT.en.md).
