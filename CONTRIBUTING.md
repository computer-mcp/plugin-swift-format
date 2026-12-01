# Contributing

Changes belong to the artifact that owns their behavior. Describe the observable
change and include focused regression evidence. Preserve user configuration,
external dependencies and credentials.

## Validation

Run the standard suite from a plugin checkout:

```sh
/usr/bin/time -p bash scripts/test.sh
```

CI runs the same command with `dist` as its output directory. It checks the
Swift lockfile, lints Swift, builds the release exporter, tests its executable
with recorded native input, validates the packaged declaration against a fake
formatter, and builds the archive and receipt. CI repeats the Python checks
and package build on Python 3.11. Use a fresh ignored output directory after
changing a packaged file because the builder preserves a different existing
archive.

## Host verification

The shared Host package smoke is a required CI gate.
[The formatter smoke input](Tests/Fixtures/formatter-smoke.json) specifies one
stdin format call and its exact result. Bind `formatter` to an absolute path
to the supported executable and enable the `format` contribution. Use a clean
project with caller Plugin use and Project write, and approve Project write for
the provider. Discover the tool by the configured CLI registration and command
`format`, then pass the fixture arguments with the selected project ID.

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
outside-worktree behavior in a Host-created project. A receipt records the
candidate SHAs, archive digest, completed cases and successful cleanup under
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
