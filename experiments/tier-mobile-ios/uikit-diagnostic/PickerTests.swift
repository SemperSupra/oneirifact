import XCTest
import CryptoKit

final class PickerTests: XCTestCase {
    let filename = "R305-native-control.json"
    let folder = "R291 Fixture Files"
    private func snapshot(_ app: XCUIApplication, _ name: String) {
        let a = XCTAttachment(string: app.debugDescription)
        a.name = name + "-hierarchy"; a.lifetime = .keepAlways; add(a)
        let b = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        b.name = name + "-screen"; b.lifetime = .keepAlways; add(b)
        print("UIKIT_DIAGNOSTIC \(name): \(app.debugDescription)")
    }
    private func exact(_ app: XCUIApplication, _ name: String) -> XCUIElement? {
        let q = app.descendants(matching: .any).matching(NSPredicate(format: "label == %@", name))
        return q.allElementsBoundByIndex.first { $0.isHittable && $0.isEnabled }
    }
    private func locate(_ app: XCUIApplication) -> XCUIElement? {
        let end = Date().addingTimeInterval(75)
        while Date() < end {
            let cells = app.cells.matching(NSPredicate(format:
                "identifier == %@ OR label == %@ OR label == %@", filename + ", json", filename + ", json", filename))
            if cells.count == 1 {
                let labels = cells.firstMatch.staticTexts.matching(NSPredicate(format: "label == %@", filename))
                if labels.count == 1, labels.firstMatch.isHittable, labels.firstMatch.isEnabled {
                    return labels.firstMatch
                }
            }
            if let label = exact(app, filename) { return label }
            let folderCells = app.cells.matching(NSPredicate(format:
                "identifier == %@ OR identifier == %@ OR label == %@",
                folder + ", Container", folder + ", Folder", folder))
            let titled = app.cells.containing(.staticText, identifier: folder)
            if folderCells.count == 1, folderCells.firstMatch.isHittable {
                folderCells.firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.33)).tap()
            } else if titled.count == 1, titled.firstMatch.isHittable {
                titled.firstMatch.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.33)).tap()
            } else if let loc = app.buttons.matching(NSPredicate(format: "label == %@", "On My iPhone")).allElementsBoundByIndex.first(where: {$0.isHittable}) {
                loc.tap()
            } else if let browse = app.buttons.matching(NSPredicate(format: "label == %@ OR label == %@", "Browse", "Locations")).allElementsBoundByIndex.first(where: {$0.isHittable}) {
                browse.tap()
            }
            else { Thread.sleep(forTimeInterval: 0.8) }
        }
        return nil
    }
    func testANativeDelegateCancelThenSelect() throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        let status = app.staticTexts["delegate-status"]
        XCTAssertTrue(status.waitForExistence(timeout: 20))
        XCTAssertEqual(status.label, "No delegate event")
        app.buttons["Open JSON with UIKit"].tap()
        let cancel = app.buttons["Cancel"].firstMatch
        XCTAssertTrue(cancel.waitForExistence(timeout: 15))
        cancel.tap()
        let cancelled = XCTNSPredicateExpectation(predicate: NSPredicate(format:"label == %@", "Cancelled 1; selected 0"), object: status)
        XCTAssertEqual(XCTWaiter.wait(for: [cancelled], timeout: 15), .completed)
        snapshot(app, "cancel-negative")
        app.buttons["Open JSON with UIKit"].tap()
        let target = locate(app)
        snapshot(app, "native-before-selection")
        guard let target = target else { XCTFail("Native fixture not found"); return }
        target.tap()
        let bytes = Data("{\"control\":\"native-ios-write\"}\n".utf8)
        let hash = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
        let received = XCTNSPredicateExpectation(predicate: NSPredicate(format:"label == %@", "Selected 1; cancelled 1; SHA256 " + hash), object: status)
        let result = XCTWaiter.wait(for: [received], timeout: 20)
        snapshot(app, "native-after-selection")
        XCTAssertEqual(result, .completed, "Native delegate did not return exact fixture bytes")
    }
    func testBIndependentFilesPreview() throws {
        continueAfterFailure = false
        let files = XCUIApplication(bundleIdentifier: "com.apple.DocumentsApp")
        files.launch()
        let target = locate(files)
        snapshot(files, "files-before-selection")
        guard let target = target else { XCTFail("Files fixture not found"); return }
        target.tap()
        let preview = files.navigationBars.matching(NSPredicate(format:"identifier == %@ OR label == %@ OR identifier == %@", filename, filename, "R305-native-control")).firstMatch
        let done = files.buttons["Done"].firstMatch
        let end = Date().addingTimeInterval(15)
        while Date() < end && !preview.exists && !(done.exists && files.staticTexts[filename].exists) { Thread.sleep(forTimeInterval: 0.5) }
        snapshot(files, "files-after-selection")
        // A visible preview navigation title or Done is only a Files UI control, not a byte receipt.
        XCTAssertTrue(preview.exists || (done.exists && files.staticTexts[filename].exists), "Files preview not independently observed")
    }
}
