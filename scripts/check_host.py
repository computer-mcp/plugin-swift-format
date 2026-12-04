"""Run the Swift Format consumer contract in an explicit, isolated host checkout."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import zipfile

FIXTURE = "SwiftFormatHostIntegrationTests.swift"
NATIVE_HELP = "Tests/ExportSwiftFormatTreeTests/Fixtures/native-help.json"
CASES = {
    "format", "lint", "help", "configuration", "outside", "cleanup",
    "caller-write", "provider-write", "plugin-use", "provider-approval",
    "binding-version", "binding-export", "provider-revocation",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def absolute(value):
    path = Path(value)
    if not path.is_absolute():
        raise argparse.ArgumentTypeError("Use an absolute path")
    try:
        return path.resolve(strict=True)
    except OSError as error:
        raise argparse.ArgumentTypeError("Input path must exist") from error


def revision(value):
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise argparse.ArgumentTypeError("Use a full lowercase 40-character commit SHA")
    return value


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True,
                                   stderr=subprocess.PIPE, timeout=15).strip()


def verify_source(root, sha):
    if git(root, "rev-parse", "--show-toplevel") != str(root):
        raise ValueError("Source must be the repository root")
    if git(root, "rev-parse", "HEAD") != sha:
        raise ValueError("Source HEAD differs from the supplied commit")
    if git(root, "status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Source checkout must be clean")


def run_process(command, cwd, environment, log, timeout):
    """Own the complete child process group, including timeout and failure paths."""
    with log.open("wb") as output:
        child = subprocess.Popen(command, cwd=cwd, env=environment, stdout=output,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            result = child.wait(timeout=timeout)
        except BaseException:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
            raise
        finally:
            # A command that returns while leaving descendants is not a completed run.
            try:
                os.killpg(child.pid, 0)
            except ProcessLookupError:
                pass
            else:
                os.killpg(child.pid, signal.SIGKILL)
                raise RuntimeError("Test command left a live process group; cleanup was forced")
    if result:
        raise RuntimeError(f"Swift consumer test failed with exit status {result}; inspect {log}")


def unpack_candidate(plugin, directory):
    subprocess.run([sys.executable, "-B", str(plugin / "scripts/build_package.py"), str(directory)],
                   check=True, timeout=30)
    archive = directory / "swift-format.zip"
    package = directory / "package"
    with zipfile.ZipFile(archive) as source:
        source.extractall(package)
    return package, digest(archive)


def run(args):
    verify_source(args.host_source, args.host_sha)
    verify_source(args.plugin_source, args.plugin_sha)
    if args.host_source == args.plugin_source:
        raise ValueError("Host and plugin sources must be separate checkouts")
    source = args.plugin_source / "Tests/Fixtures" / (FIXTURE + ".txt")
    target = args.host_source / "Tests/ComputerMCPMacOSTests" / FIXTURE
    if not target.parent.is_dir() or target.exists() or target.is_symlink():
        raise ValueError("Host test directory is missing or the consumer fixture already exists")
    if not args.formatter.is_file() or not os.access(args.formatter, os.X_OK):
        raise ValueError("Native verification requires an executable --formatter input")
    native_help = args.plugin_source / NATIVE_HELP
    inputs = [source, args.plugin_source / "computer-mcp-plugin.toml",
              args.plugin_source / "cli-tree.json", native_help, args.formatter]
    before = {str(path): digest(path) for path in inputs}
    output = args.plugin_source / ".build/host-check" / "native"
    if not git(args.plugin_source, "check-ignore", str(output / "receipt.json")):
        raise ValueError("Host-check output must be ignored by the plugin repository")
    output.mkdir(parents=True, exist_ok=True)
    evidence = output / "cases.json"
    receipt = output / "receipt.json"
    evidence.unlink(missing_ok=True)
    receipt.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as directory:
        package, archive_digest = unpack_candidate(args.plugin_source, Path(directory))
        environment = dict(os.environ, **{
            "COMPUTER_MCP_FORMATTER_PLUGIN": str(package),
            "COMPUTER_MCP_FORMATTER_EVIDENCE": str(evidence),
            "COMPUTER_MCP_FORMATTER_EXECUTABLE": str(args.formatter),
            "COMPUTER_MCP_FORMATTER_NATIVE_HELP": str(native_help),
        })
        created = False
        try:
            with target.open("xb") as destination:
                created = True
                destination.write(source.read_bytes())
            # The pinned Host discovers its process launcher beside the test products.
            run_process(["/usr/bin/swift", "build", "--build-system", "swiftbuild",
                         "--product", "computer-mcp-execution-bootstrap"], args.host_source,
                        environment, output / "bootstrap-build.log", args.timeout)
            run_process(["/usr/bin/swift", "test", "--build-system", "swiftbuild",
                         "--test-product", "ComputerMCPMacOSTests", "--no-parallel",
                         "--filter", "SwiftFormatHostIntegrationTests"], args.host_source,
                        environment, output / "swift-test.log", args.timeout)
            observed = json.loads(evidence.read_text())
            if set(observed.get("cases", [])) != CASES:
                raise ValueError("Native consumer case evidence is incomplete")
            if {str(path): digest(path) for path in inputs} != before:
                raise ValueError("Consumer verification changed a source or executable input")
        finally:
            if created:
                if target.is_symlink() or digest(target) != before[str(source)]:
                    raise RuntimeError("Copied fixture changed; preserve it for investigation")
                target.unlink()
    verify_source(args.host_source, args.host_sha)
    verify_source(args.plugin_source, args.plugin_sha)
    result = {"host_sha": args.host_sha, "plugin_sha": args.plugin_sha,
              "inputs_sha256": before, "archive_sha256": archive_digest,
              "cases": sorted(observed["cases"]), "cleanup": "confirmed"}
    receipt.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"receipt": str(receipt), "status": "passed"}))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host-source", type=absolute, required=True)
    parser.add_argument("--host-sha", type=revision, required=True)
    parser.add_argument("--plugin-source", type=absolute, required=True)
    parser.add_argument("--plugin-sha", type=revision, required=True)
    parser.add_argument("--formatter", type=absolute, required=True)
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args(argv)
    if not 1 <= args.timeout <= 1800:
        parser.error("--timeout must be between 1 and 1800 seconds")
    try:
        run(args)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Host verification failed: {error}\n")


if __name__ == "__main__":
    main()
