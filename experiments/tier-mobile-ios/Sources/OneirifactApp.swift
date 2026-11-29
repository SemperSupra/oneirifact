// Original native iOS shell; visualizes only unverified raw source metadata.
import SwiftUI
import UniformTypeIdentifiers

@main
struct OneirifactTierProbeApp: App {
    var body: some Scene { WindowGroup { TierProbeView() } }
}

struct RawFileDocument: FileDocument {
    static var readableContentTypes: [UTType] { [.json] }
    var bytes: Data
    init(bytes: Data) { self.bytes = bytes }
    init(configuration: ReadConfiguration) throws {
        guard let contents = configuration.file.regularFileContents else {
            throw PortableError.invalidSource
        }
        self.bytes = contents
    }
    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        FileWrapper(regularFileWithContents: bytes)
    }
}

struct TierProbeView: View {
    @State private var loaded: PortableProject?
    @State private var note = "No source loaded"
    @State private var opening = false
    @State private var exporting = false

    private var storage: URL {
        let root = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        return root.appendingPathComponent("OneirifactSourceProbe", isDirectory: true)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text("Oneirifact Tier Probe").font(.title.bold())
            Text("Source-free iOS portability study; not the actual Foundry editor")
                .foregroundStyle(.secondary)
            Text("Unverified source: no geometry, CAS or backend acceptance")
                .font(.footnote).foregroundStyle(.secondary)
            Text(note).accessibilityIdentifier("project-status")
            if let loaded {
                Text("Bytes: \(loaded.data.count)")
                Text("SHA-256: \(loaded.sha256)")
                    .font(.caption.monospaced()).textSelection(.enabled)
            }
            HStack {
                Button("Open project") { opening = true }
                Button("Export original") { exporting = loaded != nil }
                    .disabled(loaded == nil)
            }
            Spacer()
        }
        .padding(20)
        .onAppear {
            if let project = try? PortableProject.reopen(from: storage) {
                loaded = project
                note = "Original source restored; unverified"
            }
        }
        .fileImporter(isPresented: $opening, allowedContentTypes: [.json]) { outcome in
            do {
                let url = try outcome.get()
                guard url.startAccessingSecurityScopedResource() else {
                    note = "File access not granted"
                    return
                }
                defer { url.stopAccessingSecurityScopedResource() }
                let sizes = try url.resourceValues(forKeys: [.fileSizeKey])
                guard let n = sizes.fileSize, n > 0 && n <= PortableProject.maximumBytes else {
                    throw PortableError.invalidSource
                }
                let project = try PortableProject(data: Data(contentsOf: url))
                try project.save(to: storage)
                loaded = project
                note = "Original bytes imported; geometry not validated"
            } catch {
                note = "Import rejected; previous project preserved"
            }
        }
        .fileExporter(isPresented: $exporting,
                      document: loaded.map { RawFileDocument(bytes: $0.data) },
                      contentType: .json,
                      defaultFilename: "oneirifact-source-probe") { result in
            switch result {
            case .success: note = "Original bytes exported"
            case .failure: note = "Export cancelled or failed"
            }
        }
    }
}
