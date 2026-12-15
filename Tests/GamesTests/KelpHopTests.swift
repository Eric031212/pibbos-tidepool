import XCTest
@testable import Games

final class KelpHopTests: XCTestCase {
    let dt = 1.0 / 60

    /// Lowest values: every spawn is a log with a golden shell above it.
    func makeGame() -> KelpHop { KelpHop(random: { $0.lowerBound }) }

    func press() -> GameInput {
        var input = GameInput()
        input.pressed = true
        return input
    }

    func run(_ game: inout KelpHop, seconds: Double, pressWhen: ((KelpHop) -> Bool)? = nil, watch: ((KelpHop) -> Void)? = nil) {
        for _ in 0..<Int(seconds / dt) {
            let input = pressWhen?(game) == true ? press() : GameInput()
            game.step(input, dt: dt)
            watch?(game)
        }
    }

    func testAClickStartsTheRoundAndAnotherHops() {
        var game = makeGame()
        XCTAssertEqual(game.phase, .ready)
        game.step(press(), dt: dt)
        XCTAssertEqual(game.phase, .playing)
        XCTAssertFalse(game.isHopping, "starting doesn't hop")

        game.step(press(), dt: dt)
        XCTAssertTrue(game.isHopping)
        var highest = KelpHop.swimY
        run(&game, seconds: 0.4) { highest = min(highest, $0.pibboY) }
        XCTAssertLessThan(highest, KelpHop.swimY - 18, "high enough to clear the kelp")
        run(&game, seconds: 0.6)
        XCTAssertFalse(game.isHopping, "back in the water")
        XCTAssertEqual(game.pibboY, KelpHop.swimY)
    }

    func testNoHoppingInMidAir() {
        var game = makeGame()
        game.step(press(), dt: dt)
        game.step(press(), dt: dt)
        run(&game, seconds: 0.1)
        let velocity = game.velocity
        game.step(press(), dt: dt)
        XCTAssertGreaterThan(game.velocity, velocity, "still falling the same way: no second hop")
    }

    func testBumpingALogOnlyMakesHimDizzy() {
        var game = makeGame()
        game.step(press(), dt: dt)
        var wasDizzy = false
        run(&game, seconds: 4.5) { if $0.dizzy > 0 { wasDizzy = true } }
        XCTAssertTrue(wasDizzy, "the log bumped into him")
        XCTAssertEqual(game.score, 0, "no points lost, none won")
        XCTAssertEqual(game.phase, .playing, "the round goes on")

        // dizzy: a press does nothing
        var dizzyGame = makeGame()
        dizzyGame.step(press(), dt: dt)
        run(&dizzyGame, seconds: 10) { _ in }
        while dizzyGame.dizzy == 0 { dizzyGame.step(GameInput(), dt: dt) }
        dizzyGame.step(press(), dt: dt)
        XCTAssertFalse(dizzyGame.isHopping)
    }

    func testHoppingOverALogScoresAndPicksUpTheTreatAbove() {
        var game = makeGame()
        game.step(press(), dt: dt)
        var wasDizzy = false
        var hopped = false
        run(&game, seconds: 4.5, pressWhen: { game in
            guard !hopped, let log = game.things.first(where: { if case .obstacle = $0.kind { return true } else { return false } }),
                  log.x <= Double(KelpHop.pibboX + KelpHop.pibboWidth) + 1 else { return false }
            hopped = true
            return true
        }, watch: { if $0.dizzy > 0 { wasDizzy = true } })
        XCTAssertTrue(hopped)
        XCTAssertFalse(wasDizzy, "cleared it")
        XCTAssertEqual(game.score, 1 + KelpHop.Treat.golden.points, "one for the hop, ten for the golden shell")
    }

    func testRoundEndsAfterAMinuteAndWaitsBeforeRestarting() {
        var game = makeGame()
        game.step(press(), dt: dt)
        run(&game, seconds: KelpHop.roundLength + 0.1)
        XCTAssertEqual(game.phase, .over)
        XCTAssertTrue(game.things.isEmpty)
        game.step(press(), dt: dt)
        XCTAssertEqual(game.phase, .over, "too soon: an accidental click")
        run(&game, seconds: KelpHop.restartDelay)
        game.step(press(), dt: dt)
        XCTAssertEqual(game.phase, .playing)
        XCTAssertEqual(game.score, 0)
    }

    func testSceneShowsTheHopAndTheSeaMoving() {
        var game = makeGame()
        let before = game.scene.sprites.filter { $0.name == "foam" }.map(\.x)
        run(&game, seconds: 0.5)
        let after = game.scene.sprites.filter { $0.name == "foam" }.map(\.x)
        XCTAssertNotEqual(before, after, "the sea drifts by even before a round")
        XCTAssertTrue(game.scene.texts.contains { $0.key == .hopHint })

        game.step(press(), dt: dt)
        game.step(press(), dt: dt)
        run(&game, seconds: 0.1)
        XCTAssertEqual(game.scene.sprites.last(where: { $0.name == "pibbo" })?.frame, 2, "the hopping frame")
    }

    func testIsInTheCatalog() {
        XCTAssertNotNil(GameCatalog.entry(id: KelpHop.id))
    }
}
