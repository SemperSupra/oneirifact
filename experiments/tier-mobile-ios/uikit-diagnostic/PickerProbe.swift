import UIKit
import UniformTypeIdentifiers
import CryptoKit

@main
final class ProbeApp: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    func application(_ application: UIApplication,
        didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        let w = UIWindow(frame: UIScreen.main.bounds)
        w.rootViewController = PickerProbe()
        w.makeKeyAndVisible()
        window = w
        return true
    }
}

final class PickerProbe: UIViewController, UIDocumentPickerDelegate {
    private let status = UILabel()
    private var selected = 0
    private var cancelled = 0
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        status.numberOfLines = 0
        status.accessibilityIdentifier = "delegate-status"
        status.text = "No delegate event"
        let button = UIButton(type: .system)
        button.setTitle("Open JSON with UIKit", for: .normal)
        button.addTarget(self, action: #selector(openPicker), for: .touchUpInside)
        let stack = UIStackView(arrangedSubviews: [button, status])
        stack.axis = .vertical
        stack.spacing = 24
        stack.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor, constant: 24),
            stack.trailingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.trailingAnchor, constant: -24),
            stack.centerYAnchor.constraint(equalTo: view.safeAreaLayoutGuide.centerYAnchor)
        ])
    }
    @objc private func openPicker() {
        let picker = UIDocumentPickerViewController(forOpeningContentTypes: [.json], asCopy: true)
        picker.allowsMultipleSelection = false
        picker.delegate = self
        present(picker, animated: true)
    }
    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
        cancelled += 1
        status.text = "Cancelled \(cancelled); selected \(selected)"
        record("cancelled", digest: nil, bytes: nil)
    }
    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        selected += 1
        guard urls.count == 1, let url = urls.first else {
            status.text = "Unexpected URL count \(urls.count)"
            record("bad-url-count", digest: nil, bytes: nil)
            return
        }
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        do {
            let bytes = try Data(contentsOf: url)
            let hash = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
            status.text = "Selected \(selected); cancelled \(cancelled); SHA256 \(hash)"
            record("selected", digest: hash, bytes: bytes.count)
        } catch {
            status.text = "Delegate delivered URL; read failed"
            record("read-failed", digest: nil, bytes: nil)
        }
    }
    private func record(_ event: String, digest: String?, bytes: Int?) {
        var row: [String: Any] = ["event": event, "selected": selected, "cancelled": cancelled]
        if let digest = digest { row["sha256"] = digest }
        if let bytes = bytes { row["bytes"] = bytes }
        print("UIKIT_DELEGATE \(row)")
        do {
            let cache = try FileManager.default.url(for: .cachesDirectory, in: .userDomainMask,
                appropriateFor: nil, create: true)
            let data = try JSONSerialization.data(withJSONObject: row, options: [.sortedKeys])
            try data.write(to: cache.appendingPathComponent("uikit-delegate.json"), options: .atomic)
        } catch { print("UIKIT_RECEIPT_WRITE_FAILED \(error)") }
    }
}
