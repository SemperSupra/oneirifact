import Foundation
@main
struct PortableProjectTests {
    static func main() throws {
        let source = Data("{ \"schema\":\"unknown/v9\", \"graph\":{\"future\":\"ไทย\"}, \"a\":1, \"a\":2 }\n".utf8)
        let project = try PortableProject(data: source)
        assert(project.data == source, "raw duplicate-key evidence lost")
        assert(project.sha256.count == 64)
        let temporary = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: temporary) }
        try project.save(to: temporary)
        let restored = try PortableProject.reopen(from: temporary)
        assert(restored.data == source && restored.sha256 == project.sha256, "source roundtrip mismatch")
        for invalid in [Data(), Data([0xff]), Data(repeating: 65, count: PortableProject.maximumBytes + 1)] {
            do { _ = try PortableProject(data: invalid); fatalError("invalid source admitted") }
            catch PortableError.invalidSource { }
        }
        let old = restored.data
        try Data([0xff]).write(to: temporary.appendingPathComponent("original-source.bin"), options: .atomic)
        do { _ = try PortableProject.reopen(from: temporary); fatalError("invalid persisted data admitted") }
        catch PortableError.invalidSource { }
        assert(old == source, "previous project evidence changed")
        print("R267_NATIVE_SWIFT_SOURCE_CUSTODY_PASS 7 controls")
    }
}
