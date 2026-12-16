import XCTest
@testable import Games

final class PebbleStackTests: XCTestCase {
    let dt = 1.0 / 60

    /// Lowest values: every pebble starts at the left and slides right.
    func makeGame() -> PebbleStack { PebbleStack(random: { $0.lowerBound }) }

    func press() -> GameInput {
        var input = GameInput()
        input.pressed = true
        return input
    }

    func run(_ game: inout PebbleStack, seconds: Double) {
        for _ in 0..<Int((seconds / dt).rounded()) { game.step(GameInput(), dt: dt) }
    }

    /// Waits until the sliding pebble's left edge is at `x` (or close), then drops it
    /// and lets it fall.
    func drop(_ game: inout PebbleStack, at x: Int) {
        var guardSteps = 0
        while game.slider == nil || game.slider!.x != x {
            game.step(GameInput(), dt: dt / 4)
            guardSteps += 1
            if guardSteps > 20_000 { XCTFail("the pebble never reached \(x)"); return }
        }
        game.step(press(), dt: dt / 4)
        run(&game, seconds: 1)
    }

    func testAClickStartsTheRoundWithAFullWidthPebble() {
        var game = makeGame()
        XCTAssertEqual(game.phase, .ready)
        XCTAssertNil(game.slider)
        game.step(press(), dt: dt)
        XCTAssertEqual(game.phase, .playing)
        XCTAssertEqual(game.slider?.width, PebbleStack.maxWidth)
        XCTAssertTrue(game.stack.isEmpty, "starting doesn't drop anything")
        let before = game.slider!.x
        run(&game, seconds: 0.5)
        XCTAssertGreaterThan(game.slider!.x, before, "it slides")
        XCTAssertEqual(game.slider!.x % 2, 0, "on whole, even art pixels")
    }

    func testARightOnTopDropKeepsItsWidthAndScoresExtra() {
        var game = makeGame()
        game.step(press(), dt: dt)
        drop(&game, at: game.surface.x)
        XCTAssertEqual(game.stack.count, 1)
        XCTAssertEqual(game.stack[0].width, PebbleStack.maxWidth, "nothing broke off (and it can't grow past the most)")
        XCTAssertEqual(game.score, 2, "1 for the pebble, 1 for right on top")
        XCTAssertEqual(game.slider?.width, PebbleStack.maxWidth)
    }

    func testWhatHangsOverBreaksOff() {
        var game = makeGame()
        game.step(press(), dt: dt)
        let surface = game.surface
        drop(&game, at: surface.x + 10)
        XCTAssertEqual(game.stack.count, 1)
        XCTAssertEqual(game.stack[0].x, surface.x + 10)
        XCTAssertEqual(game.stack[0].width, surface.width - 10)
        XCTAssertEqual(game.score, 1)
        XCTAssertEqual(game.slider?.width, surface.width - 10, "the next pebble is that much narrower")

        // Right on top of a narrower one, it grows back a little.
        drop(&game, at: game.surface.x)
        XCTAssertEqual(game.stack[1].width, surface.width - 10 + PebbleStack.regrow)
        XCTAssertEqual(game.score, 3)
    }

    func testAMissOnlySplashes() {
        var game = makeGame()
        game.step(press(), dt: dt)
        drop(&game, at: PebbleStack.slideRange.left)  // far left of the rock: no overlap
        XCTAssertTrue(game.stack.isEmpty, "it fell into the sea")
        XCTAssertEqual(game.score, 0, "a miss costs nothing")
        run(&game, seconds: PebbleStack.missPause + 0.1)
        XCTAssertEqual(game.slider?.width, PebbleStack.maxWidth, "a new pebble comes, as wide as before")
    }

    func testTheStackScrollsSoItsTopStaysInView() {
        var game = makeGame()
        game.step(press(), dt: dt)
        for _ in 0..<12 { drop(&game, at: game.surface.x) }
        XCTAssertEqual(game.stack.count, 12)
        run(&game, seconds: 3)
        XCTAssertGreaterThan(game.scroll, 0)
        let screenTop = Double(game.top) + game.scroll
        XCTAssertGreaterThanOrEqual(screenTop, PebbleStack.keepTopBelow - 0.5)
        XCTAssertGreaterThan(screenTop, PebbleStack.sliderY + Double(PebbleStack.pebbleHeight), "room to drop the next one")
    }

    func testTheRoundEndsAfterAMinuteAndAClickTooSoonDoesNothing() {
        var game = makeGame()
        game.step(press(), dt: dt)
        run(&game, seconds: PebbleStack.roundLength + 0.1)
        XCTAssertEqual(game.phase, .over)
        XCTAssertNil(game.slider)
        game.step(press(), dt: dt)
        XCTAssertEqual(game.phase, .over, "no accidental restart")
        run(&game, seconds: PebbleStack.restartDelay)
        game.step(press(), dt: dt)
        XCTAssertEqual(game.phase, .playing)
        XCTAssertTrue(game.stack.isEmpty)
        XCTAssertEqual(game.score, 0)
    }

    func testEveryPebbleItDrawsHasAWidthTheSheetHas() {
        var game = makeGame()
        game.step(press(), dt: dt)
        drop(&game, at: game.surface.x + 6)
        drop(&game, at: game.surface.x - 4)
        let widths = Set(PebbleStack.widths)
        for _ in 0..<30 {
            game.step(GameInput(), dt: dt)
            for sprite in game.scene.sprites where sprite.name.hasPrefix("pebble") {
                XCTAssertTrue(widths.contains(Int(sprite.name.dropFirst("pebble".count)) ?? -1), sprite.name)
            }
        }
    }
}
