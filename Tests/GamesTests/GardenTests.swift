import XCTest
@testable import Games

final class GardenRulesTests: XCTestCase {
    let clock = GardenClock()
    let start = Date(timeIntervalSince1970: 86_400 * 20_000)  // a day boundary

    func day(_ n: Double) -> Date { start.addingTimeInterval(n * 86_400) }

    func testItGrowsThroughFiveStagesWithRealDays() {
        let plot = GardenPlot(kind: .tulip, plantedAt: start)  // 4 days to bloom
        XCTAssertEqual(GardenRules.stage(plot, now: start, clock: clock), 0)
        XCTAssertEqual(GardenRules.stage(plot, now: day(1), clock: clock), 1)
        XCTAssertEqual(GardenRules.stage(plot, now: day(2), clock: clock), 2)
        XCTAssertEqual(GardenRules.stage(plot, now: day(3.5), clock: clock), 3, "a bud just before")
        XCTAssertEqual(GardenRules.stage(plot, now: day(4), clock: clock), 4)
        XCTAssertTrue(GardenRules.isInBloom(plot, now: day(40), clock: clock), "and it never wilts")
    }

    func testWateringHelpsOncePerDay() {
        var state = GardenRules.plant(.tulip, in: 0, of: GardenState(), now: start)
        var helped: Bool
        (state, helped) = GardenRules.water(0, of: state, now: start.addingTimeInterval(60), clock: clock)
        XCTAssertTrue(helped)
        (state, helped) = GardenRules.water(0, of: state, now: start.addingTimeInterval(120), clock: clock)
        XCTAssertFalse(helped, "once a day counts")
        let plot = state.plots[0]!
        XCTAssertEqual(GardenRules.growth(plot, now: day(1), clock: clock), 1 + GardenRules.waterBonus, accuracy: 0.001)
        XCTAssertTrue(GardenRules.wateredToday(plot, now: start.addingTimeInterval(3600), clock: clock))
        XCTAssertFalse(GardenRules.wateredToday(plot, now: day(1.1), clock: clock))
    }

    func testWateredDailyItBloomsSooner() {
        var state = GardenRules.plant(.sunflower, in: 2, of: GardenState(), now: start)  // 7 days
        for n in 0..<5 { state = GardenRules.water(2, of: state, now: day(Double(n) + 0.1), clock: clock).state }
        XCTAssertTrue(GardenRules.isInBloom(state.plots[2]!, now: day(5), clock: clock), "7 days of growth in 5")
        let unwatered = GardenRules.plant(.sunflower, in: 2, of: GardenState(), now: start)
        XCTAssertFalse(GardenRules.isInBloom(unwatered.plots[2]!, now: day(5), clock: clock))
    }

    func testPlantingOnlyInEmptyPlots() {
        let state = GardenRules.plant(.daisy, in: 1, of: GardenState(), now: start)
        XCTAssertEqual(state.plots[1]?.kind, .daisy)
        XCTAssertEqual(GardenRules.plant(.poppy, in: 1, of: state, now: start).plots[1]?.kind, .daisy)
        XCTAssertEqual(GardenRules.plant(.poppy, in: 9, of: state, now: start), state, "no such plot")
    }

    func testPickingABloomFillsThePotAndLeavesABud() {
        var state = GardenRules.plant(.daisy, in: 0, of: GardenState(), now: start)
        XCTAssertEqual(GardenRules.pick(0, of: state, now: day(1), clock: clock), state, "not in bloom yet")
        state = GardenRules.pick(0, of: state, now: day(3), clock: clock)
        XCTAssertEqual(state.potFlower, .daisy)
        XCTAssertEqual(state.picks, 1)
        let plot = state.plots[0]!
        XCTAssertEqual(GardenRules.stage(plot, now: day(3), clock: clock), 3, "back to a bud")
        XCTAssertTrue(GardenRules.isInBloom(plot, now: day(3 + 3 * (1 - GardenRules.regrowShare)), clock: clock), "and it blooms again soon")
    }

    func testStateSurvivesSaving() throws {
        var state = GardenRules.plant(.lavender, in: 4, of: GardenState(), now: start)
        state = GardenRules.water(4, of: state, now: start, clock: clock).state
        let data = try JSONEncoder().encode(state)
        XCTAssertEqual(try JSONDecoder().decode(GardenState.self, from: data), state)
        XCTAssertEqual(GardenState(plots: []).plots.count, GardenState.plotCount)
    }

    func testShortDaysForTheDemo() {
        let demo = GardenClock(dayLength: 30)
        let plot = GardenPlot(kind: .daisy, plantedAt: start)
        XCTAssertTrue(GardenRules.isInBloom(plot, now: start.addingTimeInterval(90), clock: demo))
    }
}

final class MemoryGardenStore: GardenStore {
    var state = GardenState()
    var saves = 0
    func load() -> GardenState { state }
    func save(_ state: GardenState) { self.state = state; saves += 1 }
}

final class GardenGameTests: XCTestCase {
    let dt = GameSession.stepLength
    var clockTime = Date(timeIntervalSince1970: 86_400 * 20_000)

    private func tap(_ game: inout GardenGame, _ x: Int, _ y: Int) {
        var input = GameInput()
        input.tap = GamePoint(x: Double(x), y: Double(y))
        game.step(input, dt: dt)
    }

    private func plotCentre(_ i: Int) -> (Int, Int) {
        let p = GardenGame.plots[i]
        return (p.x + 12, p.y + 2)
    }

    func testTapEmptyPlotThenASeedPlantsIt() {
        let store = MemoryGardenStore()
        let fixed = clockTime
        var game = GardenGame(store: store, now: { fixed })
        let (x, y) = plotCentre(0)
        tap(&game, x, y)
        XCTAssertEqual(game.picking, 0)
        XCTAssertTrue(game.scene.sprites.contains { $0.name.hasPrefix("panel") })
        let seed = GardenGame.seedOrigin(2)  // sunflower
        tap(&game, seed.x + 4, seed.y + 4)
        XCTAssertNil(game.picking)
        XCTAssertEqual(store.state.plots[0]?.kind, FlowerKind.allCases[2])
        XCTAssertTrue(game.scene.sprites.contains { $0.name == FlowerKind.allCases[2].rawValue })
    }

    func testATapAwayClosesThePickerWithoutPlanting() {
        let store = MemoryGardenStore()
        let fixed = clockTime
        var game = GardenGame(store: store, now: { fixed })
        let (x, y) = plotCentre(3)
        tap(&game, x, y)
        tap(&game, 2, 110)
        XCTAssertNil(game.picking)
        XCTAssertNil(store.state.plots[3])
    }

    func testTapGrowingWatersTapBloomPicks() {
        let store = MemoryGardenStore()
        store.state = GardenRules.plant(.daisy, in: 1, of: GardenState(), now: clockTime)
        var now = clockTime.addingTimeInterval(3600)
        var game = GardenGame(store: store, now: { now })
        let (x, y) = plotCentre(1)
        tap(&game, x, y)
        XCTAssertEqual(store.state.plots[1]?.wateredDays.count, 1, "watered")
        XCTAssertTrue(game.scene.texts.contains { $0.key == .splash })
        XCTAssertTrue(game.scene.sprites.contains { $0.name == "soil" && $0.frame == 1 }, "wet soil shows")

        now = clockTime.addingTimeInterval(3 * 86_400)
        tap(&game, x, y)
        XCTAssertEqual(store.state.potFlower, .daisy, "picked for the pool")
        XCTAssertTrue(game.scene.texts.contains { $0.key == .forThePool })
    }

    func testPibboWalksToThePlot() {
        let store = MemoryGardenStore()
        let fixed = clockTime
        var game = GardenGame(store: store, now: { fixed })
        let (x, y) = plotCentre(2)
        tap(&game, x, y)
        for _ in 0..<240 { game.step(GameInput(), dt: dt) }
        let pibbo = game.scene.sprites.first { $0.name == "pibbo" }!
        XCTAssertEqual(pibbo.x, GardenGame.plots[2].x - 14)
        XCTAssertFalse(game.scene.showsBest, "nothing is scored in the garden")
    }

    func testRainFallsWhenItRains() {
        let fixed = clockTime
        let game = GardenGame(store: MemoryGardenStore(), weather: "rain", now: { fixed })
        XCTAssertTrue(game.scene.sprites.contains { $0.name == "rain" })
        let dry = GardenGame(store: MemoryGardenStore(), weather: nil, now: { fixed })
        XCTAssertFalse(dry.scene.sprites.contains { $0.name == "rain" })
    }
}

final class GardenLifeTests: XCTestCase {
    let dt = 1.0 / 60
    let fixed = Date(timeIntervalSince1970: 1_800_000_000)

    func tap(_ x: Int, _ y: Int) -> GameInput {
        var input = GameInput()
        input.tap = GamePoint(x: Double(x), y: Double(y))
        return input
    }

    func testTappingTheFrogMakesItHopToTheOtherPad() {
        let fixed = self.fixed
        let store = MemoryGardenStore()
        var game = GardenGame(store: store, now: { fixed }, random: { $0.upperBound })
        let pad = GardenGame.pads[0]
        game.step(tap(pad.x + 3, pad.y + 3), dt: dt)
        XCTAssertTrue(game.scene.texts.contains { $0.key == .ribbit })
        XCTAssertEqual(game.scene.sprites.first { $0.name == "frog" }?.frame, 2, "mid-hop")
        for _ in 0..<Int(GardenGame.hopLength / dt) + 2 { game.step(GameInput(), dt: dt) }
        XCTAssertEqual(game.frogPad, 1)
        XCTAssertEqual(store.load(), GardenState(), "the frog is no plot: nothing planted")
    }

    func testTheFrogHopsOnItsOwnNowAndThen() {
        let fixed = self.fixed
        var game = GardenGame(store: MemoryGardenStore(), now: { fixed }, random: { $0.upperBound })
        for _ in 0..<Int(20 / dt) { game.step(GameInput(), dt: dt) }
        XCTAssertEqual(game.frogPad, 1)
    }

    func testTheRobinVisitsTheBirdbathAndStaysHomeInTheRain() {
        XCTAssertNil(GardenGame.robin(at: 30), "away most of the time")
        let perched = GardenGame.robin(at: 5)
        XCTAssertEqual(perched?.x, GardenGame.robinPerch.x)
        XCTAssertEqual(perched?.y, GardenGame.robinPerch.y)
        XCTAssertNotNil(GardenGame.robin(at: 1))

        let fixed = self.fixed
        var dry = GardenGame(store: MemoryGardenStore(), now: { fixed })
        var wet = GardenGame(store: MemoryGardenStore(), weather: "rain", now: { fixed })
        dry.step(GameInput(), dt: dt)
        wet.step(GameInput(), dt: dt)
        XCTAssertTrue(dry.scene.sprites.contains { $0.name == "robin" }, "it starts the window perched")
        XCTAssertFalse(wet.scene.sprites.contains { $0.name == "robin" })
    }

    func testTheSnailCrawlsAlongThePath() {
        let fixed = self.fixed
        var game = GardenGame(store: MemoryGardenStore(), now: { fixed })
        let before = game.scene.sprites.first { $0.name == "snail" }?.x
        for _ in 0..<Int(4 / dt) { game.step(GameInput(), dt: dt) }
        let after = game.scene.sprites.first { $0.name == "snail" }?.x
        XCTAssertNotNil(before)
        XCTAssertGreaterThan(after ?? 0, before ?? 0)
    }
}

final class GardenSheetTests: XCTestCase {
    func testTheSheetHasEverythingTheGardenDraws() throws {
        let repo = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        let sheet = try GameSheet(json: Data(contentsOf: repo.appendingPathComponent("Assets/Games/games.json")))
        let names = ["background", "soil", "panel1", "panel2", "arrows", "pibbo", "seeds", "rain", "snow", "butterfly", "cloud", "glint",
                     "frog", "robin", "snail", "ripple",
                     "backgroundSpring", "backgroundAutumn", "backgroundWinter", "tint", "pibboScarf", "star", "lantern", "firefly", "leaf"]
            + FlowerKind.allCases.map(\.rawValue)
        for name in names {
            XCTAssertNotNil(sheet.item(game: GardenGame.id, name: name), "garden.\(name)")
        }
        XCTAssertEqual(sheet.item(game: GardenGame.id, name: "seeds")?.frames, FlowerKind.allCases.count)
        XCTAssertEqual(sheet.item(game: GardenGame.id, name: "pibbo")?.frames, 7)
        XCTAssertEqual(sheet.item(game: GardenGame.id, name: "pibboScarf")?.frames, 7)
        XCTAssertEqual(sheet.item(game: GardenGame.id, name: "tint")?.frames, GardenGame.tints.count)
        for season in ["spring", "summer", "autumn", "winter"] {
            let background = sheet.item(game: GardenGame.id, name: GardenGame.background(season: season))
            XCTAssertEqual(background?.w, Playfield.width, season)
            XCTAssertEqual(background?.h, Playfield.height, season)
        }
        for kind in FlowerKind.allCases {
            XCTAssertEqual(sheet.item(game: GardenGame.id, name: kind.rawValue)?.frames, GardenRules.stages)
        }
    }
}

final class SeedPickerTests: XCTestCase {
    func testSixSeedsFitOneRowOnOnePage() {
        let layout = SeedPicker.layout(count: 6, page: 0)
        XCTAssertEqual(layout.slots.count, 6)
        XCTAssertEqual(layout.pages, 1)
        XCTAssertEqual(layout.panel, "panel1")
        XCTAssertNil(layout.previous)
        XCTAssertNil(layout.next)
        XCTAssertEqual(Set(layout.slots.map(\.y)).count, 1, "one row")
        XCTAssertTrue(layout.slots.allSatisfy { $0.x >= layout.x && $0.x + SeedPicker.seedSize <= layout.x + layout.w }, "inside the panel")
        XCTAssertTrue(layout.slots.allSatisfy { $0.y >= layout.y + SeedPicker.titleBand }, "under the title")
    }

    func testMoreSeedsUseTwoRowsThenPages() {
        let nine = SeedPicker.layout(count: 9, page: 0)
        XCTAssertEqual(nine.panel, "panel2")
        XCTAssertEqual(Set(nine.slots.map(\.y)).count, 2)

        let twenty = SeedPicker.layout(count: 20, page: 0)
        XCTAssertEqual(twenty.pages, 2)
        XCTAssertEqual(twenty.slots.count, 12)
        XCTAssertNil(twenty.previous)
        XCTAssertNotNil(twenty.next)
        let second = SeedPicker.layout(count: 20, page: 1)
        XCTAssertEqual(second.slots.map(\.index), Array(12..<20))
        XCTAssertNotNil(second.previous)
        XCTAssertNil(second.next)
        XCTAssertEqual(SeedPicker.layout(count: 20, page: 7).slots.map(\.index), Array(12..<20), "pages clamp")
    }

    func testTheWholePanelFitsThePlayfield() {
        for count in [1, 6, 12, 40] {
            let l = SeedPicker.layout(count: count, page: 0)
            XCTAssertGreaterThanOrEqual(l.x, 0)
            XCTAssertLessThanOrEqual(l.x + l.w, Playfield.width)
            XCTAssertLessThanOrEqual(l.y + l.h, 60, "clear of the beds")
        }
    }

    func testHoveringASeedNamesItInThePanelTitle() {
        let fixed = Date(timeIntervalSince1970: 86_400 * 20_000)
        var game = GardenGame(store: MemoryGardenStore(), now: { fixed })
        var tap = GameInput()
        let p = GardenGame.plots[0]
        tap.tap = GamePoint(x: Double(p.x + 12), y: Double(p.y + 2))
        game.step(tap, dt: 1.0 / 60)
        let layout = SeedPicker.layout(count: FlowerKind.allCases.count, page: 0)
        XCTAssertTrue(game.scene.texts.contains { $0.key == .pickSeed && $0.y == layout.titleY })
        var hover = GameInput()
        let seed = layout.slots[3]
        hover.pointer = GamePoint(x: Double(seed.x + 5), y: Double(seed.y + 5))
        game.step(hover, dt: 1.0 / 60)
        XCTAssertTrue(game.scene.texts.contains { $0.key == .flowerName(FlowerKind.allCases[3].rawValue) })
        var inside = GameInput()
        inside.tap = GamePoint(x: Double(layout.x + 2), y: Double(layout.y + 2))
        game.step(inside, dt: 1.0 / 60)
        XCTAssertNotNil(game.picking, "a tap inside the panel (not on a seed) keeps it open")
    }
}


/// v2.6: the garden takes the hour's light and dresses for the season.
final class GardenSeasonsTests: XCTestCase {
    let fixed = Date(timeIntervalSince1970: 86_400 * 20_000)

    func scene(lighting: String?, season: String?, weather: String? = nil) -> GameScene {
        var game = GardenGame(store: MemoryGardenStore(), weather: weather, lighting: lighting, season: season, now: { self.fixed })
        game.step(GameInput(), dt: 1.0 / 60)
        return game.scene
    }

    func testDaytimeSummerIsTheGardenAsItWas() {
        let plain = scene(lighting: "day", season: "summer")
        XCTAssertEqual(plain.background, "background")
        for name in ["tint", "star", "lantern", "firefly", "leaf", "pibboScarf"] {
            XCTAssertFalse(plain.sprites.contains { $0.name == name }, name)
        }
        XCTAssertEqual(scene(lighting: nil, season: nil).background, "background")
    }

    func testNightHasStarsAndLanterns() {
        let night = scene(lighting: "night", season: "autumn")
        XCTAssertTrue(night.sprites.contains { $0.name == "tint" && $0.frame == GardenGame.tints["night"] })
        XCTAssertEqual(night.sprites.filter { $0.name == "star" }.count, GardenGame.stars.count)
        XCTAssertEqual(night.sprites.filter { $0.name == "lantern" }.count, GardenGame.lanterns.count)
        XCTAssertFalse(scene(lighting: "night", season: "autumn", weather: "rain").sprites.contains { $0.name == "star" },
                       "no stars through the rain")
        let dusk = scene(lighting: "dusk", season: "spring")
        XCTAssertTrue(dusk.sprites.contains { $0.name == "lantern" })
        XCTAssertFalse(dusk.sprites.contains { $0.name == "star" })
        XCTAssertFalse(scene(lighting: "dawn", season: "spring").sprites.contains { $0.name == "lantern" })
    }

    func testTheLightGoesOverTheGardenAndUnderTheWords() {
        let night = scene(lighting: "night", season: "summer")
        let tint = night.sprites.firstIndex { $0.name == "tint" }
        let pibbo = night.sprites.firstIndex { $0.name == "pibbo" }
        XCTAssertNotNil(tint)
        XCTAssertLessThan(pibbo ?? .max, tint ?? 0, "Pibbo is in the night too")
        XCTAssertFalse(night.texts.isEmpty, "words are drawn over everything")
    }

    func testTheGardenDressesForTheSeason() {
        XCTAssertEqual(scene(lighting: nil, season: "winter").background, "backgroundWinter")
        XCTAssertTrue(scene(lighting: nil, season: "winter").sprites.contains { $0.name == "pibboScarf" })
        XCTAssertEqual(scene(lighting: nil, season: "spring").background, "backgroundSpring")
        XCTAssertTrue(scene(lighting: nil, season: "autumn").sprites.contains { $0.name == "leaf" })
        XCTAssertFalse(scene(lighting: nil, season: "autumn", weather: "rain").sprites.contains { $0.name == "leaf" })
        XCTAssertTrue(scene(lighting: "night", season: "summer").sprites.contains { $0.name == "firefly" })
        XCTAssertFalse(scene(lighting: "night", season: "winter").sprites.contains { $0.name == "firefly" })
    }
}
