// Beta UI check on an iOS simulator, the counterpart of scripts/phone/android_beta_ui.py. Every step is a real tap
// or typed answer on the Release app. Run through scripts/phone/ios_beta_ui.py, which prepares the simulator and
// passes IBETO_ANSWERS (the expected quiz answers, from the same packs) and IBETO_SHOTS (a screenshot directory).
import XCTest

final class BetaUITests: XCTestCase {
  enum Match { case exact, prefix, contains }

  let app = XCUIApplication()
  var answers: [String: [String: [String]]] = [:]
  var shots: URL?

  override func setUpWithError() throws {
    continueAfterFailure = false
    let env = ProcessInfo.processInfo.environment
    if let path = env["IBETO_ANSWERS"] {
      answers = try JSONDecoder().decode(type(of: answers), from: Data(contentsOf: URL(fileURLWithPath: path)))
    }
    if let dir = env["IBETO_SHOTS"] { shots = URL(fileURLWithPath: dir) }
  }

  override func tearDown() {
    if (testRun?.totalFailureCount ?? 0) > 0, let dir = shots {
      try? app.debugDescription.write(to: dir.appendingPathComponent("tree_\(name.split(separator: " ").last ?? "").txt"),
                                      atomically: true, encoding: .utf8)
      shot("failed_end")
    }
    super.tearDown()
  }

  // MARK: helpers

  func query(_ label: String, _ match: Match) -> XCUIElementQuery {
    let op = match == .exact ? "==" : match == .prefix ? "BEGINSWITH" : "CONTAINS"
    return app.descendants(matching: .any).matching(NSPredicate(format: "label \(op) %@", label))
  }

  @discardableResult
  func find(_ label: String, _ match: Match = .exact, _ timeout: TimeInterval = 45, hittable: Bool = false,
            file: StaticString = #filePath, line: UInt = #line) -> XCUIElement {
    let deadline = Date().addingTimeInterval(timeout)
    repeat {
      for e in query(label, match).allElementsBoundByIndex where e.exists && (!hittable || e.isHittable) {
        return e
      }
      usleep(300_000)
    } while Date() < deadline
    if let dir = shots {
      try? app.debugDescription.write(to: dir.appendingPathComponent("tree_line\(line).txt"), atomically: true,
                                      encoding: .utf8)
    }
    shot("failed_line\(line)")
    XCTFail("Could not find \(label)", file: file, line: line)
    return query(label, match).firstMatch
  }

  func tap(_ label: String, _ match: Match = .exact, _ timeout: TimeInterval = 45,
           file: StaticString = #filePath, line: UInt = #line) {
    find(label, match, timeout, hittable: true, file: file, line: line).tap()
  }

  func gone(_ labels: [String], _ match: Match, _ timeout: TimeInterval) {
    let deadline = Date().addingTimeInterval(timeout)
    while labels.contains(where: { query($0, match).count > 0 }) {
      if Date() > deadline { return XCTFail("\(labels) still shown") }
      usleep(500_000)
    }
  }

  func count(_ text: String) -> Int { app.staticTexts.matching(NSPredicate(format: "label CONTAINS %@", text)).count }

  func shot(_ name: String) {
    let png = XCUIScreen.main.screenshot().pngRepresentation
    if let dir = shots { try? png.write(to: dir.appendingPathComponent("\(name).png")) }
    let a = XCTAttachment(data: png, uniformTypeIdentifier: "public.png")
    a.name = name
    a.lifetime = .keepAlways
    add(a)
  }

  func relaunch() {
    app.terminate()
    app.launch()
  }

  /// Course language: tap the header's course name, pick another.
  func switchCourse(_ old: String, _ new: String) {
    tap(old)
    find("Course language")
    tap("\(new), ", .prefix)  // a picker row reads "French, French pilot pack · …"
    find("Credits", hittable: true)
    find(new, hittable: true)
  }

  func lesson(_ title: String) {
    tap("Course")
    tap(title, .prefix)  // a chapter row reads "Salutations, Level Beginner · …"
    tap("Start this lesson")
    find(title, .prefix)  // the lesson bar
    tap("Quiz")
  }

  static let ask = try! NSRegularExpression(pattern: "How do you say \"(.*)\" in (?:German|French)\\?",
                                            options: .dotMatchesLineSeparators)

  /// Answer the open quiz: the course answer to the first question, then a wrong answer. Returns (right, wrong).
  @discardableResult
  func quiz(_ unit: String) -> (Int, Int) {
    guard let items = answers[unit] else {
      XCTFail("No expected answers for \(unit)")
      return (0, 0)
    }
    var seen = Set<String>()
    var right = 0, wrong = 0
    for _ in 0..<6 where right == 0 || wrong == 0 {
      var cue: String?
      let deadline = Date().addingTimeInterval(30)
      while cue == nil && Date() < deadline {
        for label in app.staticTexts.matching(NSPredicate(format: "label CONTAINS 'How do you say'"))
          .allElementsBoundByIndex.map(\.label) {
          let all = BetaUITests.ask.matches(in: label, range: NSRange(label.startIndex..., in: label))
          for m in all {
            let c = String(label[Range(m.range(at: 1), in: label)!])
            if !seen.contains(c) { cue = c }
          }
        }
        if cue == nil { usleep(300_000) }
      }
      guard let c = cue else {
        XCTFail("No new quiz question shown")
        break
      }
      seen.insert(c)
      guard let targets = items[c], let first = targets.first else {
        XCTFail("The quiz asked \(c), which is not a course item of \(unit)")
        break
      }
      let giveRight = right == 0
      let verdict = giveRight ? "Right!" : "Not quite."
      let before = count(verdict)
      let input = app.textViews.firstMatch.exists ? app.textViews.firstMatch : app.textFields.firstMatch
      input.tap()
      input.typeText(giveRight ? first : "xyz")
      tap("Send")
      let deadline2 = Date().addingTimeInterval(20)
      while count(verdict) <= before && Date() < deadline2 { usleep(300_000) }
      XCTAssertGreaterThan(count(verdict), before, "No \(verdict) for the answer to \(c)")
      if giveRight { right += 1 } else { wrong += 1 }
    }
    XCTAssertEqual([right, wrong], [1, 1], "Quiz not exercised in full")
    return (right, wrong)
  }

  // MARK: tests

  /// Clean install: German chosen and its pack offered; the bundled French pilot works without any download;
  /// the German pack downloads in the app; both quizzes; course switching; relaunch.
  func test1FreshInstall() {
    app.launch()
    find("Get the German pack", .prefix, 60)
    shot("a1_first_launch")

    tap("German")
    find("Course language")
    find("French pilot pack · 3 lessons · 66 words · offline", .contains)
    find("not installed yet", .contains)
    shot("a2_picker")
    tap("French, ", .prefix)
    find("Course language: French. French pilot pack: 3 chapters, 66 words", .prefix)
    lesson("Salutations")
    quiz("fi-01")
    shot("a3_french_quiz")
    tap("Stop quiz")
    find("Quiz over: 1 of 2 right.")

    switchCourse("French", "German")
    tap("Get the German pack", .prefix)
    find("Downloading the German pack", .prefix, 30)
    gone(["Downloading the German pack", "Get the German pack"], .prefix, 900)
    find("German pack v2 · retrieval v2", .contains, 10)
    lesson("Kapitel 1: Willkommen in Würzburg!")
    quiz("dib-01")
    shot("a4_german_quiz")
    tap("Stop quiz")

    relaunch()
    find("German", hittable: true)
    find("Kapitel 1: Willkommen in Würzburg!", .prefix)
    switchCourse("German", "French")
    relaunch()
    find("French", hittable: true)
    switchCourse("French", "German")
    find("Free conversation is experimental", .prefix)
    shot("a5_relaunch")
  }

  /// A German v1 pack is in place (laid out by the runner): the update is offered, the reply language chosen
  /// before it survives the update, v2 is installed in the app and the update is not offered again.
  func test2UpdateFromV1() {
    app.launch()
    find("Update to the German pack v2", .prefix, 120)
    find("older German pack", .contains)
    shot("b1_v1_offered")
    tap("English")
    tap("Español")
    find("Español", hittable: true)
    tap("Update to the German pack v2", .prefix)
    find("Downloading the German pack", .prefix, 30)
    gone(["Downloading the German pack", "Update to the German pack"], .prefix, 900)
    find("German pack v2 · retrieval v2", .contains, 10)
    relaunch()
    find("Español", hittable: true)
    find("German pack v2 · retrieval v2", .contains, 30)
    sleep(5)
    XCTAssertEqual(query("Update to the German pack", .prefix).count, 0, "Update still offered after relaunch")
    shot("b2_v2_installed")
  }
}
