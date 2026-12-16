import XCTest
import Brain
@testable import Content
import Strings
import World

/// v2.5: everything Pibbo may now do on his own, every answer to play and
/// every visitor is drawn in the bundled skin (none silently falls back to chill).
final class LivelyTests: XCTestCase {
    let repo = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()

    func pack() throws -> SkinPack {
        try SkinPack.load(from: repo.appendingPathComponent("Assets/Skins/pibbo"))
    }

    var everyContext: [WorldContext] {
        var contexts: [WorldContext] = []
        for time in TimeOfDay.allCases {
            for season in Season.allCases {
                for weather in [nil] + Weather.allCases.map(Optional.some) {
                    contexts.append(WorldContext(timeOfDay: time, season: season, weather: weather))
                }
            }
        }
        return contexts
    }

    func testEveryActionTheRulesPickIsDrawn() throws {
        let drawn = Set(try pack().availableActions)
        for context in everyContext {
            for action in ActionRules.actions(for: context) {
                XCTAssertTrue(drawn.contains(action), "\(action) is not in the skin")
            }
        }
    }

    func testEveryAnswerToPlayIsDrawn() throws {
        let skin = try pack()
        for name in BrainConfig().rubReactions + ["splashback", "hello"] {
            XCTAssertEqual(skin.resolve(name).name, name, "\(name) is not in the skin")
        }
    }

    func testEveryVisitorIsDrawnAndDreamtOf() throws {
        let visits = try pack().manifest.visitors ?? [:]
        var everyone = Set<String>()
        for context in everyContext { everyone.formUnion(Visitors.candidates(for: context)) }
        for visitor in everyone {
            XCTAssertNotNil(visits[visitor], "\(visitor) has no visit in the skin")
            XCTAssertNotNil(Strings.dreams[visitor], "Pibbo can't dream of \(visitor)")
            XCTAssertEqual(try pack().resolve(Visitors.reaction(to: visitor)).name, Visitors.reaction(to: visitor))
        }
    }

    func testTheAuroraSpansThePool() throws {
        let aurora = try XCTUnwrap(try pack().manifest.aurora)
        XCTAssertEqual(aurora.count, 3, "meadow, flower and Pibbo")
        for piece in aurora {
            XCTAssertFalse(piece.loops, "it plays once")
            XCTAssertEqual(piece.frames, aurora[0].frames, "the pieces play together")
        }
    }
}
