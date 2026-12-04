import SwiftUI
import Foundation
import UniformTypeIdentifiers
import CryptoKit

// Test-only independent Files provider. Never touches the target app container.
@main
struct R291FixtureFiles: App {
    var body: some Scene {
        WindowGroup {
            Text("R291 original fixture provider — no network")
                .task { writeNativeControlAndMetadata() }
        }
    }

    private func writeNativeControlAndMetadata() {
        let fm = FileManager.default
        do {
            let docs = try fm.url(for: .documentDirectory, in: .userDomainMask,
                                  appropriateFor: nil, create: true)
            let caches = try fm.url(for: .cachesDirectory, in: .userDomainMask,
                                    appropriateFor: nil, create: true)
            let control = Data("{\"control\":\"native-ios-write\"}\n".utf8)
            try control.write(to: docs.appendingPathComponent("R305-native-control.json"), options: .atomic)
            try Data("negative text fixture\n".utf8).write(
                to: docs.appendingPathComponent("R305-text-negative.txt"), options: .atomic)
            let names = ["R291-valid.json", "R291-invalid.json",
                         "R305-native-control.json", "R305-text-negative.txt"]
            var rows: [[String: Any]] = []
            for name in names {
                let url = docs.appendingPathComponent(name)
                let v = try url.resourceValues(forKeys: [.contentTypeKey, .isRegularFileKey, .fileSizeKey])
                let data = try Data(contentsOf: url)
                let ext = UTType(filenameExtension: url.pathExtension)
                rows.append([
                    "name": name, "bytes": data.count,
                    "sha256": SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined(),
                    "regular": v.isRegularFile ?? false,
                    "resource_type": v.contentType?.identifier ?? "<nil>",
                    "resource_conforms_json": v.contentType?.conforms(to: .json) ?? false,
                    "extension_type": ext?.identifier ?? "<nil>",
                    "extension_conforms_json": ext?.conforms(to: .json) ?? false
                ])
            }
            let report: [String: Any] = ["scope": "NATIVE_PROVIDER_URL_METADATA_NOT_PICKER_ACCEPTANCE",
                                         "allowed_type": UTType.json.identifier, "files": rows]
            let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
            try data.write(to: caches.appendingPathComponent("r305-fixture-types.json"), options: .atomic)
        } catch {
            print("R305_PROVIDER_METADATA_ERROR: \(error)")
        }
    }
}
