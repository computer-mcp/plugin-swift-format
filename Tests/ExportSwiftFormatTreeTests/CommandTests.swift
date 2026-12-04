import Foundation
import Testing

struct CommandTests {
  private final class BundleAnchor {}

  @Test(arguments: [
    ["--output", "tree with spaces.json", "--executable-version", "6.3.1"],
    ["--executable-version=6.3.1", "--output=tree with spaces.json"],
  ])
  func regeneratesTheShippedTree(arguments: [String]) throws {
    let output = try run(arguments: arguments)
    #expect(output.status == 0)
    #expect(output.stdout.isEmpty && output.stderr.isEmpty)
    let tree = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
      .deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent(
        "cli-tree.json")
    #expect(output.tree == (try Data(contentsOf: tree)))
  }

  @Test func helpDescribesInputAndOutput() throws {
    let output = try run(arguments: ["--help"])
    #expect(output.status == 0)
    #expect(output.stderr.isEmpty)
    #expect(output.tree == Data("existing".utf8))
    for text in ["stdin", "--executable-version", "--output"] {
      #expect(output.stdout.contains(text))
    }
  }

  @Test(arguments: [
    [], ["--output", "tree.json"], ["--executable-version", "6.3.1"], ["--unknown"],
    ["--executable-version", "6.3.1", "--output", ""],
    ["--executable-version=", "--output", "tree with spaces.json"],
  ])
  func invalidArgumentsReportStructuredErrors(arguments: [String]) throws {
    try requireFailure(
      run(arguments: arguments),
      message: "Use --executable-version VERSION --output PATH with native JSON on stdin.")
  }

  @Test(arguments: ["6.3", "6.3.2", "6.4.0", "credential-must-not-echo"])
  func unknownVersionsPreserveTheDestination(version: String) throws {
    try requireFailure(
      run(version: version),
      message: "Unsupported executable version; verify and update the plugin baseline.")
  }

  @Test(arguments: ["empty", "truncated", "modified", "oversized"])
  func changedNativeExportsPreserveTheDestination(kind: String) throws {
    let native = try fixture()
    let input: Data
    switch kind {
    case "empty": input = Data()
    case "truncated": input = native.dropLast()
    case "modified": input = native + Data(" ".utf8)
    default: input = Data(repeating: 32, count: 4_194_305)
    }
    try requireFailure(
      run(input: input),
      message: "Native interface differs from the verified baseline; no tree was produced.")
  }

  private func requireFailure(_ output: Result, message: String) throws {
    #expect(output.status == 1)
    #expect(output.stdout.isEmpty)
    #expect(output.tree == Data("existing".utf8))
    let error = try #require(
      JSONSerialization.jsonObject(with: Data(output.stderr.utf8)) as? [String: Any])
    #expect(error["ok"] as? Bool == false)
    #expect(error["error"] as? [String: String] == ["message": message])
  }

  private struct Result {
    var status: Int32
    var stdout: String
    var stderr: String
    var tree: Data
  }

  private func fixture() throws -> Data {
    let url = try #require(
      Bundle.module.url(forResource: "native-help", withExtension: "json", subdirectory: "Fixtures")
    )
    return try Data(contentsOf: url)
  }

  private func run(
    arguments: [String]? = nil, version: String = "6.3.1", input: Data? = nil
  ) throws -> Result {
    let cwd = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    try FileManager.default.createDirectory(at: cwd, withIntermediateDirectories: false)
    defer { try? FileManager.default.removeItem(at: cwd) }
    let source = cwd.appendingPathComponent("native.json")
    let target = cwd.appendingPathComponent("tree with spaces.json")
    try (input ?? fixture()).write(to: source)
    try Data("existing".utf8).write(to: target)
    let stdin = try FileHandle(forReadingFrom: source)
    defer { try? stdin.close() }

    let process = Process()
    process.executableURL = Bundle(for: BundleAnchor.self).bundleURL.deletingLastPathComponent()
      .appendingPathComponent("export-swift-format-tree")
    process.currentDirectoryURL = cwd
    process.arguments =
      arguments ?? [
        "--output", target.lastPathComponent, "--executable-version=\(version)",
      ]
    process.environment = [:]
    let stdout = Pipe()
    let stderr = Pipe()
    process.standardInput = stdin
    process.standardOutput = stdout
    process.standardError = stderr
    try process.run()
    process.waitUntilExit()
    return Result(
      status: process.terminationStatus,
      stdout: String(decoding: stdout.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self),
      stderr: String(decoding: stderr.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self),
      tree: try Data(contentsOf: target))
  }
}
