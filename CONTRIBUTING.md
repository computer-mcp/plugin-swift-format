# Contributing

Changes belong to the artifact that owns their behavior. Describe the observable
change and include focused regression evidence. Preserve user configuration,
external dependencies and credentials.

## Validation

On macOS, point `COMPUTER_MCP_TEST_HOST` at the shared prebuilt Host
fixture for the revision in
[.github/computer-mcp-host.sha](.github/computer-mcp-host.sha). Set
`FORMATTER_EXECUTABLE` to an absolute path to the supported `swift-format`.
Run the standard suite from the plugin checkout:

```sh
/usr/bin/time -p bash scripts/test.sh
```

The suite checks the Swift lockfile, lints Swift, builds and tests the exporter,
runs the portable package checks, and builds the archive and receipt. The
shared Host fixture installs that archive, binds `formatter`, and invokes the
advertised CLI command with the
[formatter smoke input](Tests/Fixtures/formatter-smoke.json). CI provisions
the fixture and formatter before running the same command with `dist` as its
output directory. To verify an explicit prebuilt Host candidate, pass
`--host-revision FULL_SHA` before the optional output directory.

Run the portable suite with Python 3.11 or newer:

```sh
bash scripts/test-package.sh
```

Both commands accept an output directory and default to `.build/plugin-test`.
Use a fresh ignored output directory after changing a packaged file because the
builder preserves a different existing archive.

## Host verification

Full interoperability runs against the public commit in
[.github/computer-mcp-host.sha](.github/computer-mcp-host.sha) and the formatter
baseline declared by the CLI tree. CI runs it for changes to plugin contracts,
implementation, tests, and their workflows, for every default-branch push, and
on manual dispatch. Release also runs it against the exact release candidate.

To run the same full interop locally, use clean, separate plugin and Host
checkouts at their reviewed revisions and supply an existing formatter by
absolute path:

```sh
python3 -B scripts/check_host.py \
  --host-source "$HOST_TEST_SOURCE" --host-sha "$(cat .github/computer-mcp-host.sha)" \
  --plugin-source "$PWD" --plugin-sha "$(git rev-parse HEAD)" \
  --formatter "$FORMATTER_EXECUTABLE"
```

The driver builds and opens the candidate package, temporarily adds the
consumer fixture to the Host test target, and runs the Host's native SwiftPM
build. The native cases exercise format, lint, help, configuration and
outside-worktree behavior in a Host-created project. They also verify that
the caller and provider each need Project write, the caller needs Plugin use,
and provider approval is required before dispatch. A formatter probe checks
that version and native-export mismatches stop dispatch and that revocation
reaps an in-flight call before a fresh approval can admit another. A receipt
records the candidate SHAs, archive digest, completed cases and successful cleanup under
`.build/host-check/native/`. Missing cases, changed inputs, process failures
and timeouts fail the check. If a timeout interrupts cleanup, preserve the
fixture root named in the log for Host execution recovery.

## Documentation

The [documentation index](Documentation/README.md) links current architecture
and reference material. Agent work routes live in AGENTS.md; public usage lives
in the root README. GitHub collaboration files belong in .github/ and contributor
policy belongs in root governance files.

Contributions are licensed under this repository's [LICENSE](LICENSE),
FSL-1.1-ALv2.
