import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("build_package", ROOT / "scripts/build_package.py")
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)

NATIVE_HELP = ROOT / "Tests/ExportSwiftFormatTreeTests/Fixtures/native-help.json"
SMOKE_CALL = json.loads((ROOT / "Tests/Fixtures/formatter-smoke.json").read_text())["call"]


def encode_fixture_call(command, arguments):
    """Project the documented token forms used by the fixture calls."""
    assert set(arguments) <= {parameter["name"] for parameter in command["parameters"]}
    argv = []
    for token in command["argv"]:
        kind = token["kind"]
        if kind == "literal":
            argv.append(token["value"])
            continue
        if token["parameter"] not in arguments:
            continue
        value = arguments[token["parameter"]]
        values = value if isinstance(value, list) else [value]
        if kind == "flag":
            argv.append(token["flag"] if value else token["inverse"])
        elif kind == "option" and token["style"] == "equals":
            argv.extend(f'{token["flag"]}={item}' for item in values)
        elif kind == "positional":
            argv.extend(values)
        else:
            raise AssertionError(f"Unexpected token for the fixture call: {token}")
    stdin = command.get("stdin")
    return argv, arguments.get(stdin["parameter"], "").encode(stdin["encoding"]) if stdin else b""


class PackageTests(unittest.TestCase):
    def test_archive_declares_the_formatter_runtime_contract(self):
        manifest, tree = self.packaged_binding()
        self.assertEqual(len(manifest["permissions"]), 1)
        permission = manifest["permissions"][0]
        self.assertEqual((permission["id"], permission["access"]), ("project", "write"))
        self.assertTrue(permission["purpose"].strip())
        self.assertEqual(manifest["sandbox"]["network"], "none")
        self.assertTrue(manifest["sandbox"]["purpose"].strip())
        self.assertNotIn("full_access", manifest["sandbox"])
        self.assertNotIn("read_exceptions", manifest["sandbox"])
        self.assertNotIn("mcp", manifest)
        self.assertEqual(tree["coverage"], "partial")
        self.assertEqual(tree["executable_version"], "6.3.1")

        native = json.loads(NATIVE_HELP.read_bytes())["command"]
        children = {node["commandName"]: node for node in native["subcommands"]}
        commands = {node["id"]: node for node in tree["commands"]}
        self.assertCountEqual([node["id"] for node in tree["commands"]],
                              ["root", "format", "lint", "help", "dump_configuration"])
        for name, node in commands.items():
            path = [] if name == "root" else [name.replace("_", "-")]
            self.assertEqual(node["path"], path)
            observed = native["arguments"] + children["format"]["arguments"] if not path else (
                children[path[0]]["arguments"])
            expected = {argument["valueName"].replace("-", "_") for argument in observed}
            parameters = {parameter["name"]: parameter for parameter in node["parameters"]}
            if name in {"root", "format", "lint"}:
                expected.remove("no_color_diagnostics")
                expected.add("source")
                self.assertEqual(node["stdin"], {"parameter": "source", "encoding": "utf8"})
                self.assertNotIn("default", parameters["color_diagnostics"])
            if name == "format":
                self.assertEqual(parameters["offsets"]["schema"],
                                 {"type": "array", "items": {"type": "string"}})
                self.assertEqual(parameters["offsets"]["default"], [])
            self.assertCountEqual([parameter["name"] for parameter in node["parameters"]], expected)
        dump = commands["dump_configuration"]
        parameters = {parameter["name"]: parameter for parameter in dump["parameters"]}
        self.assertEqual(parameters["configuration"]["requires"], ["effective"])
        self.assertNotIn("output_schema", dump)
        self.assertNotIn("dry_run_parameter", dump)

    def test_packaged_binding_dispatches_declared_checks_arguments_and_stdin(self):
        manifest, tree = self.packaged_binding()
        dependency, = manifest["dependencies"]
        self.assertEqual(dependency["id"], "formatter")
        self.assertEqual(dependency["commands"], ["swift-format"])
        contribution, = manifest["cli"]
        self.assertEqual(contribution["id"], SMOKE_CALL["component"])
        self.assertEqual(contribution["executable"], {"dependency": dependency["id"]})
        checks = tree["executable_checks"]
        self.assertEqual(checks, [
            {"args": ["--version"], "stdout": "6.3.1\n"},
            {"args": ["--experimental-dump-help"],
             "stdout_sha256": hashlib.sha256(NATIVE_HELP.read_bytes()).hexdigest()},
        ])

        source = "let café=1\n"
        filename = "-x y;$.swift"
        cases = [
            (SMOKE_CALL["tool"], SMOKE_CALL["arguments"],
             ["format", "--configuration={}", "--no-color-diagnostics", "--", "-"],
             SMOKE_CALL["arguments"]["source"]),
            ("root", {"offsets": ["0:3", "7:9"], "paths": [filename]},
             ["--offsets=0:3", "--offsets=7:9", "--", filename], ""),
            ("lint", {"paths": ["-"], "source": source, "color_diagnostics": True, "strict": True},
             ["lint", "--color-diagnostics", "--strict", "--", "-"], source),
            ("help", {"subcommands": ["format"]}, ["help", "--", "format"], ""),
            ("dump_configuration", {"effective": True, "configuration": "{}"},
             ["dump-configuration", "--effective", "--configuration={}"], ""),
        ]
        with tempfile.TemporaryDirectory() as temp:
            peer = Path(temp, "swift-format")
            peer.write_text(f"""#!{sys.executable}
import json
from pathlib import Path
import sys
argv = sys.argv[1:]
stdin = sys.stdin.buffer.read()
if argv == ["--version"] and not stdin:
    print("6.3.1")
elif argv == ["--experimental-dump-help"] and not stdin:
    sys.stdout.buffer.write(Path({str(NATIVE_HELP)!r}).read_bytes())
else:
    print(json.dumps({{"argv": argv, "stdin": stdin.decode("utf-8")}}))
""", encoding="utf-8")
            peer.chmod(0o700)
            bindings = {dependency["id"]: peer}
            executable = bindings[contribution["executable"]["dependency"]]

            def run(args, stdin=b""):
                result = subprocess.run([executable, *args], input=stdin, env={}, cwd=temp,
                                        capture_output=True, check=True, timeout=5)
                self.assertEqual(result.stderr, b"")
                return result.stdout

            self.assertEqual(run(checks[0]["args"]), checks[0]["stdout"].encode("utf-8"))
            self.assertEqual(hashlib.sha256(run(checks[1]["args"])).hexdigest(),
                             checks[1]["stdout_sha256"])
            commands = {node["id"]: node for node in tree["commands"]}
            for name, arguments, argv, stdin in cases:
                with self.subTest(command=name):
                    encoded_argv, encoded_stdin = encode_fixture_call(commands[name], arguments)
                    observed = json.loads(run(encoded_argv, encoded_stdin))
                    self.assertEqual(observed, {"argv": argv, "stdin": stdin})

    def packaged_binding(self):
        with zipfile.ZipFile(io.BytesIO(BUILDER.package_bytes(ROOT)[0])) as archive:
            manifest = tomllib.loads(archive.read("computer-mcp-plugin.toml").decode())
            self.assertEqual(manifest["id"], "swift-format")
            contribution, = manifest["cli"]
            self.assertEqual(contribution["tree"]["kind"], "file")
            return manifest, json.loads(archive.read(contribution["tree"]["path"]))

    def test_reproducible_declaration_and_notices_without_executables(self):
        first, manifest = BUILDER.package_bytes(ROOT)
        self.assertEqual(first, BUILDER.package_bytes(ROOT)[0])
        self.assertEqual(manifest["id"], "swift-format")
        self.assertIs(type(manifest["plugin_api"]), int)
        self.assertEqual(manifest["plugin_api"], 1)
        with zipfile.ZipFile(io.BytesIO(first)) as archive:
            self.assertEqual(archive.read("computer-mcp-plugin.toml"),
                             (ROOT / "computer-mcp-plugin.toml").read_bytes())
            self.assertIn("cli-tree.json", archive.namelist())
            self.assertIn("ThirdPartyNotices/SwiftFormat-LICENSE.txt", archive.namelist())
            for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "ThirdPartyNotices.txt",
                         "NOTICE.md", "ThirdPartyNotices/SwiftFormat-LICENSE.txt",
                         ".github/assets/logo/logo-light.png", ".github/assets/logo/logo-dark.png"):
                self.assertEqual(archive.read(name), (ROOT / name).read_bytes())
            self.assertEqual(archive.read("cli-tree.json"), (ROOT / "cli-tree.json").read_bytes())
            self.assertEqual(
                {name for name in archive.namelist() if name.startswith(".github/")},
                {".github/assets/logo/logo-light.png", ".github/assets/logo/logo-dark.png"})
            for item in archive.infolist():
                self.assertFalse(item.filename.startswith((".git/", ".build/", "Sources/", "bin/")))
                self.assertEqual(item.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual((item.external_attr >> 16) & 0o777, 0o644)

    def test_rejects_unsafe_inputs(self):
        for kind in ("symlink", "directory-link", "oversize", "fifo", "invalid-json"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp) / "source"
                root.mkdir()
                for name in ("computer-mcp-plugin.toml", "cli-tree.json", "README.md", "CONTRIBUTING.md",
                             "NOTICE.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "ThirdPartyNotices.txt"):
                    shutil.copyfile(ROOT / name, root / name)
                for name in ("ThirdPartyNotices", "Documentation", ".github/assets/logo"):
                    shutil.copytree(ROOT / name, root / name)
                target = root / "Documentation" / "unsafe"
                if kind == "symlink":
                    target.symlink_to(root / "README.md")
                elif kind == "directory-link":
                    (root / "Documentation").rename(root / "docs")
                    (root / "Documentation").symlink_to(root / "docs", target_is_directory=True)
                elif kind == "oversize":
                    target.write_bytes(b"x" * 1_048_577)
                elif kind == "fifo":
                    os.mkfifo(target)
                else:
                    (root / "cli-tree.json").write_text("not json")
                with self.assertRaises(ValueError):
                    BUILDER.package_bytes(root)

    def test_skips_hidden_files_and_python_caches(self):
        expected, _ = BUILDER.package_bytes(ROOT)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "source"
            shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns(".git", ".build", "__pycache__"))
            (root / "Documentation" / ".DS_Store").write_bytes(b"finder")
            (root / "ThirdPartyNotices" / "__pycache__").mkdir()
            (root / "ThirdPartyNotices" / "__pycache__" / "cached.pyc").write_bytes(b"cache")
            (root / "Documentation" / "stale.pyc").write_bytes(b"cache")
            actual, _ = BUILDER.package_bytes(root)
        self.assertEqual(actual, expected)

    def test_requires_license_notices_and_logos(self):
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "ThirdPartyNotices.txt",
                     ".github/assets/logo/logo-light.png", ".github/assets/logo/logo-dark.png"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                root = Path(temp) / "source"
                shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns(".git", ".build", "__pycache__"))
                (root / name).unlink()
                with self.assertRaises(FileNotFoundError):
                    BUILDER.package_bytes(root)

    def test_command_preserves_existing_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            command = [sys.executable, str(ROOT / "scripts/build_package.py"), temp]
            first = subprocess.run(command, capture_output=True, timeout=10)
            second = subprocess.run(command, capture_output=True, timeout=10)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(first.stdout, second.stdout)
            artifact = Path(temp) / "swift-format.zip"
            artifact.write_bytes(b"preserve")
            self.assertNotEqual(subprocess.run(command, capture_output=True, timeout=10).returncode, 0)
            self.assertEqual(artifact.read_bytes(), b"preserve")


if __name__ == "__main__":
    unittest.main()
