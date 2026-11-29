// Original source-free portable byte custody. Not accepted Oneirifact graph/CAS.
import Foundation
import CryptoKit

struct PortableProject {
    static let maximumBytes = 128 * 1024
    let data: Data
    let sha256: String

    init(data: Data) throws {
        guard !data.isEmpty && data.count <= Self.maximumBytes,
              String(data: data, encoding: .utf8) != nil else {
            throw PortableError.invalidSource
        }
        self.data = data
        self.sha256 = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    func save(to directory: URL) throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let path = directory.appendingPathComponent("original-source.bin", isDirectory: false)
        try data.write(to: path, options: .atomic)
    }

    static func reopen(from directory: URL) throws -> PortableProject {
        let path = directory.appendingPathComponent("original-source.bin", isDirectory: false)
        let values = try path.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey])
        guard values.isRegularFile == true, let size = values.fileSize,
              size > 0 && size <= maximumBytes else { throw PortableError.invalidSource }
        return try PortableProject(data: Data(contentsOf: path))
    }
}

enum PortableError: Error { case invalidSource }
