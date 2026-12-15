// Beta UI check on an iOS simulator, the counterpart of scripts/phone/android_beta_ui.py. Every step is a real tap
// or typed answer on the Release app. Run through scripts/phone/ios_beta_ui.py, which prepares the simulator and
// passes IBETO_ANSWERS (the expected quiz answers, from the same packs) and IBETO_SHOTS (a screenshot directory).
import XCTest

final class BetaUITests: XCTestCase {
  enum Match { case exact, prefix, contains }

  let app = XCUIApplication()
  var answers: [String: [String: [String]]] = [:]
  var shots: URL?
  var plan: [String: Any] = [:]

  override func setUpWithError() throws {
    continueAfterFailure = false
    let env = ProcessInfo.processInfo.environment
    if let path = env["IBETO_ANSWERS"] {
      answers = try JSONDecoder().decode(type(of: answers), from: Data(contentsOf: URL(fileURLWithPath: path)))
    }
    if let dir = env["IBETO_SHOTS"] { shots = URL(fileURLWithPath: dir) }
    if let path = env["IBETO_PLAN"] {
      plan = try JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: path))) as! [String: Any]
    }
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

  /// Course language: tap the header's course name, pick another by its picker row ("French, Français interactif …",
  /// "Japanese (preview), …").
  func switchCourse(_ old: String, _ row: String) {
    tap(old)
    find("Course language")
    tap(row, .prefix)
    find("Credits", hittable: true)
    find(header(row), hittable: true)
  }

  func lesson(_ title: String) {
    tap("Course")
    tap(title, .prefix)  // a chapter row reads "Salutations, Level Beginner · …"
    tapId("start-chapter")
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


  // MARK: lesson path (plan: scripts/phone/course_plan.py)

  func byId(_ id: String, _ timeout: TimeInterval = 20, file: StaticString = #filePath, line: UInt = #line) -> XCUIElement {
    let e = app.descendants(matching: .any).matching(identifier: id).firstMatch
    if !e.waitForExistence(timeout: timeout) {
      shot("failed_line\(line)")
      if let dir = shots {
        try? app.debugDescription.write(to: dir.appendingPathComponent("tree_line\(line).txt"), atomically: true,
                                        encoding: .utf8)
      }
      XCTFail("No element \(id)", file: file, line: line)
    }
    return e
  }

  /// Tap an element by test id, scrolling the page until it can be tapped.
  func tapId(_ id: String, file: StaticString = #filePath, line: UInt = #line) {
    let e = byId(id, file: file, line: line)
    var n = 0
    while !e.isHittable && n < 25 {
      app.scrollViews.firstMatch.swipeUp(velocity: .slow)
      n += 1
    }
    e.tap()
  }

  /// The item's one input (its test id is not always exposed on a recycled TextInput, so by role).
  func typeAnswer(_ text: String) {
    let input = app.textFields.firstMatch.exists ? app.textFields.firstMatch : app.textViews.firstMatch
    XCTAssertTrue(input.waitForExistence(timeout: 10), "no answer field")
    if !input.isHittable { app.scrollViews.firstMatch.swipeUp(velocity: .slow) }
    input.tap()
    input.typeText(text)
  }

  /// Back from an open step to the chapter's step list (a finished step may already have returned there).
  func toSteps(_ title: String) {
    let back = query("‹ \(title)", .exact)
    if back.count > 0 && back.firstMatch.isHittable { back.firstMatch.tap() }
    byId("lesson-status")
  }

  func runStep(_ scn: String, _ title: String, _ st: [String: Any]) {
    let ord = st["ord"] as! Int
    tapId("step-\(ord)")
    find(st["title"] as! String, .exact, 20)
    if st["reading"] as? Bool == true {
      shot("\(scn)_s\(ord)_reading")
      tapId("reading-done")
      toSteps(title)
      return
    }
    if st["play"] as? Bool == true {
      tapId("play")
      find("■ Stop", .contains, 10)  // the recording is playing (bundled file, no network)
      shot("\(scn)_s\(ord)_playing")
      tapId("play")
      find("▶ Play the recording", .contains, 10)
    }
    let inputs = st["inputs"] as! [[String: Any]]
    for (i, x) in inputs.enumerated() {
      XCTAssertEqual(byId("item-prompt").label, x["prompt"] as? String, "\(scn) step \(ord) item \(i)")
      switch x["do"] as! String {
      case "self":
        if x["play"] as? Bool == true {
          let play = query("▶ Listen", .contains).firstMatch
          XCTAssertTrue(play.waitForExistence(timeout: 10))
          play.tap()
          find("■ Stop", .contains, 10)
          shot("\(scn)_s\(ord)_i\(i)_listening")
          query("■ Stop", .contains).firstMatch.tap()
        }
        tapId("show-reference")
        tapId("self-ok")
      case "choice":
        tapId("choice-\(x["text"] as! String)")
        XCTAssertEqual(byId("verdict").label, x["says"] as? String, "\(scn) step \(ord) item \(i)")
        tapId("next")
      default:
        typeAnswer(x["text"] as! String)
        tapId("check")
        XCTAssertEqual(byId("verdict").label, x["says"] as? String, "\(scn) step \(ord) item \(i): \(x["text"]!)")
        if (x["says"] as? String) != "Right." { shot("\(scn)_s\(ord)_i\(i)_verdict") }
        tapId("next")
      }
    }
    if st["finish"] as? Bool == true {
      XCTAssertEqual(byId("activity-score").label, st["score"] as? String, "\(scn) step \(ord) score")
      shot("\(scn)_s\(ord)_score")
      tapId("activity-finish")
    }
    toSteps(title)
  }

  /// Tap a row by its label prefix, scrolling the page until it can be tapped (long lists: 14 chapters).
  func tapScrolling(_ label: String) {
    let row = find(label, .prefix, 20)
    var n = 0
    while !row.isHittable && n < 20 {
      app.scrollViews.firstMatch.swipeUp(velocity: .slow)
      n += 1
    }
    row.tap()
  }

  func openChapter(_ title: String) {
    tap("Course")
    tapScrolling(title)
    tapId("start-chapter")
    byId("lesson-status")
  }

  /// The header's course link reads the course language's English name.
  func header(_ row: String) -> String { String(row.prefix { $0 != "," && $0 != "(" }).trimmingCharacters(in: .whitespaces) }

  // MARK: tests

  /// Clean install: German chosen and its pack offered; the bundled French course and Japanese preview are there
  /// without any download (their lesson paths: test3CoursePaths); the German pack downloads in the app; its quiz;
  /// course switching; relaunch.
  func test1FreshInstall() {
    app.launch()
    find("Get the German pack", .prefix, 60)
    shot("a1_first_launch")

    tap("German")
    find("Course language")
    find("· 14 chapters · 1571 words · grammar notes · offline", .contains)
    find("· 1 chapter · 41 words · grammar notes · offline", .contains)
    find("not installed yet", .contains)
    shot("a2_picker")
    tap("French, ", .prefix)
    find("French", hittable: true)
    openChapter("Chapitre 01 · Bonjour!")
    shot("a3_french_path")
    tap("‹ Close")

    switchCourse("French", "German, ")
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
    switchCourse("German", "French, ")
    relaunch()
    find("French", hittable: true)
    switchCourse("French", "German, ")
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

  /// The released German pack is in place (laid out by the runner). French first, middle and last chapters through
  /// the lesson path (readings, a grammar explanation, exercises with right, accent and wrong answers, recordings,
  /// a chapter quiz), the Japanese preview (kana typed, small kana, voicing and script refused), the German quiz,
  /// and after a relaunch the course and the finished steps are still there.
  func test3CoursePaths() {
    app.launch()
    find("German", hittable: true)
    var current = "German"
    let scenarios = plan["scenarios"] as! [[String: Any]]
    for scn in scenarios {
      let name = scn["name"] as! String, title = scn["title"] as! String, row = scn["row"] as! String
      if header(row) != current {
        switchCourse(current, row)
        current = header(row)
      }
      openChapter(title)
      shot("\(name)_steps")
      for st in scn["steps"] as! [[String: Any]] { runStep(name, title, st) }
      shot("\(name)_done")
      for st in scn["steps"] as! [[String: Any]] where st["finish"] as? Bool == true {
        XCTAssertTrue(byId("step-\(st["ord"] as! Int)").label.hasPrefix("✓"), "\(name) step \(st["ord"]!) not ticked")
      }
      query("‹ Close", .exact).firstMatch.tap()
    }

    let de = plan["german"] as! [String: Any]
    answers = ["dib-01": de["answers"] as! [String: [String]]]
    switchCourse(current, "German, ")
    find("German pack v2 · retrieval v2", .contains, 30)
    lesson(de["title"] as! String)
    quiz("dib-01")
    shot("de_quiz")
    tap("Stop quiz")

    let last = scenarios.last!
    switchCourse("German", last["row"] as! String)
    relaunch()
    find(header(last["row"] as! String), hittable: true)
    openChapter(last["title"] as! String)
    for st in last["steps"] as! [[String: Any]] where st["finish"] as? Bool == true {
      XCTAssertTrue(byId("step-\(st["ord"] as! Int)").label.hasPrefix("✓"), "after relaunch: step \(st["ord"]!) not ticked")
    }
    shot("relaunch_progress_kept")
  }

  /// Build 3 state laid out by the runner: the French pilot pack and settings saved on its lesson fi-02, with
  /// Spanish replies. The new pack replaces the pilot's, the lesson opens at the same topic in chapter 1, and the
  /// reply language is kept.
  func test4PilotUpgrade() {
    app.launch()
    let p = plan["pilot"] as! [String: Any]
    find(p["topic"] as! String, .exact, 60)
    shot("pilot_upgrade_topic")
    tap("‹ \(p["title"] as! String)")
    byId("lesson-status")
    shot("pilot_upgrade_path")
    tap("‹ Close")
    find("Español", hittable: true)
    find("French", hittable: true)
    find(p["title"] as! String, .prefix)  // the lesson bar
  }
}
