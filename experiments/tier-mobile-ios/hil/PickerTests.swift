import XCTest
import CryptoKit

// Actual system document picker interaction; the fixture provider is a different app.
// No seed or mutation of the target app's sandbox by this test.
final class PickerTests: XCTestCase {
    private let fixtureFolder = "R291 Fixture Files"
    private let valid = "R291-valid"
    private let invalid = "R291-invalid"

    private func capture(_ name: String) {
        let a = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        a.name = name
        a.lifetime = .keepAlways
        add(a)
    }

    private func element(_ app: XCUIApplication, _ labels: [String]) -> XCUIElement? {
        for label in labels {
            let e = app.descendants(matching: .any).matching(
                NSPredicate(format: "label == %@", label)).firstMatch
            if e.exists && e.isHittable { return e }
        }
        return nil
    }

    private func fixtureFolderCell(_ app: XCUIApplication) -> XCUIElement? {
        let exact = app.cells.matching(NSPredicate(
            format: "identifier == %@ OR label == %@ OR label == %@",
            fixtureFolder, fixtureFolder, fixtureFolder + ", Folder"))
        let exactCount = exact.count
        if exactCount == 1 {
            let cell = exact.element(boundBy: 0)
            return cell.isHittable ? cell : nil
        }
        if exactCount > 1 { return nil }
        let titled = app.cells.containing(.staticText, identifier: fixtureFolder)
        guard titled.count == 1 else { return nil }
        let cell = titled.element(boundBy: 0)
        return cell.isHittable ? cell : nil
    }

    private func locateFixture(_ app: XCUIApplication) -> Bool {
        let end = Date().addingTimeInterval(75)
        while Date() < end {
            if app.navigationBars[fixtureFolder].exists ||
                element(app, [valid, valid + ".json"]) != nil { return true }
            if let folder = fixtureFolderCell(app) {
                capture("fixture-folder-cell")
                folder.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.33)).tap()
                if app.navigationBars[fixtureFolder].waitForExistence(timeout: 10) { return true }
            } else if let location = element(app, ["On My iPhone"]) {
                location.tap()
            } else if let browse = element(app, ["Browse", "Locations"]) {
                browse.tap()
            } else {
                Thread.sleep(forTimeInterval: 0.8)
            }
        }
        capture("fixture-folder-unavailable")
        let diagnostic = XCTAttachment(string: app.debugDescription)
        diagnostic.name = "fixture-folder-unavailable-hierarchy"
        diagnostic.lifetime = .keepAlways
        add(diagnostic)
        print("R296_FIXTURE_FOLDER_UNAVAILABLE: " + app.debugDescription)
        return false
    }

    private func recordEligibility(_ app: XCUIApplication) {
        let names = ["R291-valid.json", "R291-invalid.json",
                     "R305-native-control.json", "R305-text-negative.txt"]
        var rows: [String] = []
        for name in names {
            // Files omits the extension from the disabled plain-text cell identifier.
            let renderedName = name == "R305-text-negative.txt" ? "R305-text-negative, txt" : name
            let matches = app.cells.matching(NSPredicate(
                format: "identifier BEGINSWITH %@ OR label BEGINSWITH %@", renderedName, renderedName))
            var row = "name=\(name) count=\(matches.count)"
            if matches.count == 1 {
                let e = matches.element(boundBy: 0)
                row += " enabled=\(e.isEnabled) hittable=\(e.isHittable) label=\(e.label) identifier=\(e.identifier) frame=\(e.frame)"
            }
            rows.append(row)
        }
        let report = rows.joined(separator: "\n") + "\n" + app.debugDescription
        let a = XCTAttachment(string: report)
        a.name = "r305-actual-picker-eligibility"
        a.lifetime = .keepAlways
        add(a)
        print("R305_PICKER_ELIGIBILITY:\n" + report)
        capture("r305-eligibility")
    }

    // Independent fresh-install control. The original source test is a separate
    // xcodebuild run after uninstalling this target, never a replacement.
    func testNativeJSONEligibilityControl() throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        let control = Data("{\"control\":\"native-ios-write\"}\n".utf8)
        let digest = SHA256.hash(data: control).map { String(format: "%02x", $0) }.joined()
        app.launch()
        XCTAssertTrue(app.staticTexts["project-status"].waitForExistence(timeout: 20))
        XCTAssertFalse(app.buttons["Export original"].isEnabled)
        choose("R305-native-control", in: app)
        XCTAssertTrue(app.staticTexts["Original bytes imported; geometry not validated"].waitForExistence(timeout: 20))
        assertDigest(digest, app: app)
        capture("r305-native-control-actual-import")
    }

    private func choose(_ name: String, in app: XCUIApplication) {
        let open = app.buttons["Open project"]
        XCTAssertTrue(open.waitForExistence(timeout: 15))
        open.tap()
        XCTAssertTrue(locateFixture(app), "Actual system fixture folder unavailable")
        recordEligibility(app)
        let end = Date().addingTimeInterval(20)
        while Date() < end {
            let filename = name + ".json"
            let matches = app.cells.matching(NSPredicate(
                format: "identifier == %@ OR label == %@ OR label == %@",
                filename + ", json", filename + ", json", filename))
            if matches.count == 1 {
                let cell = matches.element(boundBy: 0)
                if cell.isHittable {
                    XCTAssertTrue(cell.isEnabled, "Actual picker cell is disabled: " + filename)
                    let filenameLabel = cell.staticTexts.matching(
                        NSPredicate(format: "label == %@", filename))
                    XCTAssertEqual(filenameLabel.count, 1, "Expected one filename label inside the picker cell")
                    let label = filenameLabel.element(boundBy: 0)
                    XCTAssertTrue(label.isHittable, "Actual filename label is not hittable: " + filename)
                    let frame = label.frame
                    XCTAssertFalse(frame.isEmpty, "Actual filename label has no frame")
                    XCTAssertTrue(cell.frame.contains(CGPoint(x: frame.midX, y: frame.midY)),
                                  "Filename hit target is outside the selected picker cell")
                    let hit = "filename=\(filename) cell=\(cell.frame) filename_label=\(frame)"
                    let attachment = XCTAttachment(string: hit)
                    attachment.name = "actual-filename-tap-target"
                    attachment.lifetime = .keepAlways
                    add(attachment)
                    print("R309_PICKER_FILENAME_TAP_TARGET: " + hit)
                    capture("picker-" + name)
                    label.tap()
                    let dismissed = XCTNSPredicateExpectation(
                        predicate: NSPredicate(format: "exists == false"), object: cell)
                    if XCTWaiter.wait(for: [dismissed], timeout: 10) != .completed {
                        capture("picker-selection-not-dismissed-" + name)
                        let hierarchy = XCTAttachment(string: app.debugDescription)
                        hierarchy.name = "picker-selection-not-dismissed-hierarchy"
                        hierarchy.lifetime = .keepAlways
                        add(hierarchy)
                        print("R296_PICKER_NOT_DISMISSED: " + app.debugDescription)
                        XCTFail("System picker did not dismiss after tapping fixture cell: " + filename)
                    }
                    return
                }
            }
            Thread.sleep(forTimeInterval: 0.8)
        }
        capture("missing-" + name)
        XCTFail("Actual picker item not found: " + name)
    }

    private func assertDigest(_ digest: String, app: XCUIApplication) {
        let value = app.staticTexts.matching(
            NSPredicate(format: "label CONTAINS %@", digest)).firstMatch
        XCTAssertTrue(value.waitForExistence(timeout: 20), "Actual UI digest not displayed")
    }

    func testActualImportRestartRejectExport() throws {
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        let bytes = Data("{\"schema\":\"future/v9\",\"x\":1,\"x\":2,\"text\":\"Deutsch / ไทย\"}\n".utf8)
        let digest = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
        app.launch()
        XCTAssertTrue(app.staticTexts["project-status"].waitForExistence(timeout: 20))
        XCTAssertFalse(app.buttons["Export original"].isEnabled)
        choose(valid, in: app)
        let imported = app.staticTexts["Original bytes imported; geometry not validated"].waitForExistence(timeout: 20)
        // Capture the real post-selection state before XCTest tears down the app.
        capture("post-selection")
        let status = app.staticTexts["project-status"]
        let diagnostic = "project-status exists=\(status.exists) label=\(status.exists ? status.label : "<absent>")\n" + app.debugDescription
        let attachment = XCTAttachment(string: diagnostic)
        attachment.name = "post-selection-hierarchy"
        attachment.lifetime = .keepAlways
        add(attachment)
        print("R296_POST_SELECTION: " + diagnostic)
        XCTAssertTrue(imported, "Expected actual import status; see post-selection evidence")
        assertDigest(digest, app: app)
        capture("imported-actual")
        app.terminate()
        app.launch()
        XCTAssertTrue(app.staticTexts["Original source restored; unverified"].waitForExistence(timeout: 20))
        assertDigest(digest, app: app)
        capture("reopened-actual")
        choose(invalid, in: app)
        XCTAssertTrue(app.staticTexts["Import rejected; previous project preserved"].waitForExistence(timeout: 20))
        assertDigest(digest, app: app)
        capture("invalid-rejected")
        app.buttons["Export original"].tap()
        XCTAssertTrue(locateFixture(app), "Actual exporter destination unavailable")
        capture("export-picker")
        let save = app.buttons["Save"]
        XCTAssertTrue(save.waitForExistence(timeout: 20))
        save.tap()
        XCTAssertTrue(app.staticTexts["Original bytes exported"].waitForExistence(timeout: 30))
        assertDigest(digest, app: app)
        capture("exported-actual")
    }
}
