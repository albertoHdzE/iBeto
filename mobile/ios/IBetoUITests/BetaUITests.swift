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

  /// Course ids by the English name the app shows, from the plan (scripts/phone/course_plan.py, which reads the
  /// course registry mobile/assets/packs.json).
  var ids: [String: String] { plan["chats"] as? [String: String] ?? [:] }

  /// Open a course's chat: back to the chat list (from a chat), the Chats tab, the course's row.
  func openChat(_ name: String) {
    let back = app.descendants(matching: .any).matching(identifier: "chat-back").firstMatch
    if back.exists && back.isHittable { back.tap() }
    tapId("tab-chats")
    tapId("chat-\(ids[name]!)")
    byId("chat-back")
    find(name, .prefix, 10)  // the chat's header ("Japanese (preview)")
  }

  /// Back from a chat to the tabs, then the given tab (chats, courses, profile).
  func toTab(_ tab: String) {
    let back = app.descendants(matching: .any).matching(identifier: "chat-back").firstMatch
    if back.exists && back.isHittable { back.tap() }
    tapId("tab-\(tab)")
  }

  /// Start a chapter from the open chat's Lessons and start its quiz (German: no lesson path).
  func lesson(_ title: String) {
    tapId("open-lessons")
    tapScrolling(title)  // a chapter row reads "Kapitel 1: …, Level …"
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
      let keyboard = app.keyboards.firstMatch
      XCTAssertTrue(keyboard.waitForExistence(timeout: 5), "The on-screen keyboard did not open")
      // the message box and its Send button stay above the keyboard while typing (build 5 hid them under it)
      XCTAssertEqual(query("Send", .exact).count, 0, "Send shown with nothing to send")
      aboveKeyboard(input, "the message box")
      input.typeText(giveRight ? first : "xyz")
      let send = byId("send")
      aboveKeyboard(send, "Send")
      if quizShots < 1 { shot("\(unit)_typing"); quizShots += 1 }
      send.tap()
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

  var quizShots = 0

  /// The element is on screen and entirely above the on-screen keyboard.
  func aboveKeyboard(_ e: XCUIElement, _ what: String, file: StaticString = #filePath, line: UInt = #line) {
    let kb = app.keyboards.firstMatch
    usleep(600_000)  // the keyboard animation
    XCTAssertTrue(e.isHittable, "\(what) is not tappable with the keyboard open", file: file, line: line)
    if kb.exists {
      XCTAssertLessThanOrEqual(e.frame.maxY, kb.frame.minY + 1,
                               "\(what) (bottom \(e.frame.maxY)) is under the keyboard (top \(kb.frame.minY))",
                               file: file, line: line)
    }
  }

  /// The item's one input (its test id is not always exposed on a recycled TextInput, so by role).
  func typeAnswer(_ text: String) {
    let input = app.textFields.firstMatch.exists ? app.textFields.firstMatch : app.textViews.firstMatch
    XCTAssertTrue(input.waitForExistence(timeout: 10), "no answer field")
    if !input.isHittable { app.scrollViews.firstMatch.swipeUp(velocity: .slow) }
    input.tap()
    // a new simulator's keyboard can drop the first keys ("le commerce" became "lommerce"): wait for it, then check
    // the field holds what was meant, and type it again once if not (the verdict must be the app's, not the keyboard's)
    XCTAssertTrue(app.keyboards.firstMatch.waitForExistence(timeout: 10), "no keyboard")
    input.typeText(text)
    if (input.value as? String) != text {
      let typed = (input.value as? String) ?? ""
      input.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: typed.count + 2))
      input.typeText(text)
    }
    XCTAssertEqual(input.value as? String, text, "the answer field does not hold what was typed")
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

  /// A chapter's step list: start it from Chapters (on the class screen); Beto then opens its words (closed here)
  /// or, for a chapter without a word list, its steps; the class screen's Lesson steps opens them in either case.
  func openChapter(_ title: String) {
    tapId("open-class")
    tapId("class-chapters")
    tapScrolling(title)
    tapId("start-chapter")
    let el = { (id: String) in self.app.descendants(matching: .any).matching(identifier: id).firstMatch }
    let end = Date().addingTimeInterval(30)
    while Date() < end && !el("lesson-status").exists && !el("words-count").exists && !el("words-done").exists {
      usleep(400_000)
    }
    if el("lesson-status").exists { return }
    XCTAssertTrue(el("words-count").exists || el("words-done").exists, "\(title): neither its words nor its steps opened")
    tap("‹ Close")
    tapId("open-class")
    tapId("class-steps")
    byId("lesson-status")
  }

  /// The open chat's chapter, read on its class screen (the header button reads only "<course> class").
  func openChapterIs(_ title: String) {
    tapId("open-class")
    XCTAssertEqual(byId("class-chapter").label, title, "the chat's chapter")
    tapId("class-close")
  }

  /// The course's English name, from a plan row ("French, Français interactif …" -> "French").
  func header(_ row: String) -> String { String(row.prefix { $0 != "," && $0 != "(" }).trimmingCharacters(in: .whitespaces) }

  // MARK: tests

  /// Clean install: the chat list shows every course; the bundled courses are there without any download (their
  /// lesson paths: test3CoursePaths); the German pack downloads in the German chat; a German chapter starts with its
  /// words; chats per course keep their chapter; relaunch.
  func test1FreshInstall() {
    app.launch()
    byId("chat-de", 60)
    byId("chat-fr")
    byId("chat-ja")
    byId("chat-en")
    byId("chat-es")
    shot("a1_first_launch")

    tapId("tab-courses")
    find("· 14 chapters · 1578 words · grammar notes · offline", .contains)
    find("· 1 chapter · 41 words · grammar notes · offline", .contains)
    find("not installed yet", .contains)
    shot("a2_courses")
    openChat("French")
    openChapter("Chapitre 01 · Bonjour!")
    shot("a3_french_path")
    tap("‹ Close")

    openChat("German")
    find("Get the German pack", .prefix, 30)
    tap("Get the German pack", .prefix)
    find("Downloading the German pack", .prefix, 30)
    gone(["Downloading the German pack", "Get the German pack"], .prefix, 900)
    // a German chapter starts with its word cards (build 8+: no Quiz button; German's practice: android_practice_test.py)
    tapId("open-class")
    tapId("class-chapters")
    tapScrolling("Kapitel 1: Willkommen in Würzburg!")
    tapId("start-chapter")
    byId("words-count", 30)
    shot("a4_german_words")
    tap("‹ Close")
    toTab("profile")
    find("German pack v2 · retrieval v2", .contains, 10)

    relaunch()
    openChat("German")
    openChapterIs("Kapitel 1: Willkommen in Würzburg!")
    openChat("French")
    relaunch()
    openChat("French")
    openChat("German")
    openChapterIs("Kapitel 1: Willkommen in Würzburg!")  // the German chat kept its chapter
    find("Free conversation is experimental", .prefix)
    shot("a5_relaunch")
  }

  /// A German v1 pack is in place (laid out by the runner): the update is offered, the reply language chosen
  /// before it survives the update, v2 is installed in the app and the update is not offered again.
  func test2UpdateFromV1() {
    app.launch()
    tapId("tab-profile")
    find("Update to the German pack v2", .prefix, 120)
    find("older German pack", .contains)
    shot("b1_v1_offered")
    tapId("reply-Spanish")
    XCTAssertTrue(byId("reply-Spanish").isSelected, "Spanish not selected")
    tapScrolling("Update to the German pack v2")  // below the reply languages and the model
    find("Downloading the German pack", .prefix, 30)
    gone(["Downloading the German pack", "Update to the German pack"], .prefix, 900)
    find("German pack v2 · retrieval v2", .contains, 10)
    relaunch()
    tapId("tab-profile")
    XCTAssertTrue(byId("reply-Spanish").isSelected, "Spanish not kept after relaunch")
    find("German pack v2 · retrieval v2", .contains, 30)
    sleep(5)
    XCTAssertEqual(query("Update to the German pack", .prefix).count, 0, "Update still offered after relaunch")
    shot("b2_v2_installed")
  }

  /// The released German pack is in place (laid out by the runner). Every planned chapter through its lesson path:
  /// French first, middle and last (readings, a grammar explanation, exercises with right, accent and wrong answers,
  /// recordings, a chapter quiz), the Japanese preview (kana typed, small kana, voicing and script refused), English
  /// (Level 1 and 2) and Spanish (recordings, accents, pronunciation, a chapter without a quiz); after a relaunch the
  /// course and the finished steps are still there. German's practice with Beto: android_practice_test.py.
  func test3CoursePaths() {
    app.launch()
    byId("chat-de", 60)
    var current = ""
    let scenarios = plan["scenarios"] as! [[String: Any]]
    for scn in scenarios {
      let name = scn["name"] as! String, title = scn["title"] as! String, row = scn["row"] as! String
      if header(row) != current {
        openChat(header(row))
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

    toTab("profile")
    find("German pack v2 · retrieval v2", .contains, 30)

    let last = scenarios.last!
    openChat(header(last["row"] as! String))
    relaunch()
    openChat(header(last["row"] as! String))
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
    byId("chat-fr", 60)
    tapId("chat-fr")  // the saved course's chat opens at the topic
    find(p["topic"] as! String, .exact, 60)
    shot("pilot_upgrade_topic")
    tap("‹ \(p["title"] as! String)")
    byId("lesson-status")
    shot("pilot_upgrade_path")
    tap("‹ Close")
    find("French", hittable: true)
    find(p["title"] as! String, .prefix)  // the lesson bar
    toTab("profile")
    XCTAssertTrue(byId("reply-Spanish").isSelected, "Spanish replies not kept")
  }
}
