# Testing and releasing the community kit

The CI workflow runs for pull requests, merge groups, and pushes to `main`. The `required` job succeeds only after the Linux and Windows test matrix and the media jobs have passed on Linux and Windows. Configure branch protection to require that exact check from GitHub Actions. Each matrix job validates the contract and registry, runs unittest discovery, builds the distribution from the Git index and exercises the extracted kit outside the checkout. The Linux job independently validates the JSON Schema and wire messages from the connector template with the distribution’s python3-jsonschema package. The camera job tests discovery, RTSP decoding and MJPEG relay with synthetic media. Record physical-device results separately in the compatibility registry.

## Local reproduction

Use Python 3.11 or later. CI exercises 3.11 and 3.13 on x86-64 Windows and Linux. Run the following from a fresh clone in a virtual environment.

```console
python -m pip install --only-binary=:all: --require-hashes -r tools/requirements-ci.txt
python -m ruff format --check .
python -m ruff check .
python tools/check_dependencies.py --online
python -m matrix_connectors check
python -m unittest discover -s tests -v
python tools/public_files.py --history
python tools/package.py
python tools/test_distribution.py
```

`tools/check_dependencies.py` checks the public runtime import boundary and the formatter lock. Its online mode checks PyPI's per-release advisory records and the hashes of non-yanked wheels. CI installs the formatter with hash verification. When updating Ruff, obtain hashes for the supported wheels, run the online check and test both platforms. Dependabot opens updates for the pinned GitHub Actions. The Linux job also verifies the actionlint release archive against its pinned SHA-256 before checking workflow syntax.

The Linux media tests use distribution-provided GStreamer, PyGObject, FFmpeg and the GStreamer RTSP server bindings. The optional MJPEG relay is the only runtime component that uses GI. System packages stay outside the release archive. See the camera job in `.github/workflows/ci.yml` for the packages. Run `/usr/bin/python3 tools/check_contract.py` and `/usr/bin/python3 tools/simulate.py --smoke` when those packages are present.

## Public-content review

Stage the intended distribution in the independent repository. Review every file and staged change, commit authors and messages, licenses, synthetic data, third-party notices and remotes. Run `python tools/public_files.py --history` before initial publication and before creating releases. The checker reviews the index, reachable commit trees, commit messages and annotated tag metadata, rejects unexpected paths, links, binary data and selected credential signatures, and prints file names alone on failure. Manual origin and confidentiality review is essential. Use synthetic values and scrub device logs before committing them.

`python tools/package.py` reads the Git index and writes a portable UTF-8 source kit in `dist/` with SHA-256 checksums. Stage changes before building a local preview. On CI the index is the reviewed checkout. The source kit requires a local supported Python interpreter. Runtime, connector code, documentation and validation tools are portable between the supported platforms.

## Stable releases

1. Merge the reviewed changes into protected `main`. Verify that the push CI run for its commit has succeeded.
2. As the repository maintainer, manually dispatch **Prepare stable release** from `main` with a new stable tag such as `v1.0.0`. Use major versions for incompatible changes, minor versions for backward-compatible additions, and patch versions for fixes. The public connector protocol has its own version. Leave **Create a GitHub draft release** unchecked for a validation run. This default uploads the tested archive as a temporary Actions artifact. Select it to create a draft.
3. The read-only build job validates the requested tag, checks that the tag matches the package version, checks the exact commit's successful push CI result, reviews reachable history, builds and tests the kit. When a draft was requested, a separate write-enabled job verifies the checksum, branch head and tag availability before creating a GitHub draft release.
4. Review the draft notes, archive, target commit and `SHA256SUMS`. Publish the draft manually through GitHub when ready. A renamed maintainer or transferred repository requires a reviewed update to the release workflow and CODEOWNERS.

No credentials for other repositories or publishing services are needed for this workflow. The maintainer publishes the kit as a GitHub release asset.


## Repository protections

The default branch requires a pull request, a successful `required` check from the GitHub Actions app, a current base branch and resolved review threads. These checks also apply to administrators. The separate review rule asks for one code-owner approval. A sole repository administrator can complete their own reviewed change through the pull-request-only exception on that review rule. That exception does not bypass the independent test requirement. Force pushes and deletion of the default branch are disabled.


Use the account's GitHub-provided noreply address for maintainer commits and squash merges. GitHub can otherwise use the account's default email in the generated merge commit. For a squash merge, the CLI option `--author-email` requires an address GitHub accepts for the account. Verify the noreply address in GitHub's email settings and test in private. If GitHub rejects it, stop the merge and resolve the account setting before opening a public maintainer PR. Check the generated author and committer on the remote and audit the full history before publication. The history audit rejects other author or committer addresses for the maintainer login.

GitHub also creates a temporary merge commit as soon as a pull request is opened. A later squash author override only governs the final commit. Before opening a public pull request under an account that needs email privacy, verify its GitHub web email privacy preference in a private rehearsal. An account preference can affect more than this repository. A published commit can remain accessible by SHA after its branch is removed. [GitHub email privacy](https://docs.github.com/en/account-and-profile/concepts/email-addresses) · [GitHub guidance on removing sensitive data](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)


The CI matrix builds installable camera packages and tests a translator from its copied file set on Linux and Windows. The media jobs exercise the managed MJPEG stdin/status path and standalone diagnostic path. The archive contains the public SDK, package builder, template and contract, so contributors can create packages after extracting it. A public CI run cannot establish installed Matric or hardware compatibility. Record those observations separately in the desktop acceptance record.
