import XCTest
@testable import World

final class WorldTests: XCTestCase {
    let tokyo = Coordinate(latitude: 35.68, longitude: 139.69)

    func date(_ iso: String) -> Date { ISO8601DateFormatter().date(from: iso)! }

    func testSeasonsFlipInTheSouth() {
        XCTAssertEqual(Season.of(month: 1, latitude: 40), .winter)
        XCTAssertEqual(Season.of(month: 4, latitude: 40), .spring)
        XCTAssertEqual(Season.of(month: 7, latitude: 40), .summer)
        XCTAssertEqual(Season.of(month: 10, latitude: 40), .autumn)
        XCTAssertEqual(Season.of(month: 1, latitude: -33), .summer)
        XCTAssertEqual(Season.of(month: 10, latitude: -33), .spring)
    }

    func testMETSymbols() {
        XCTAssertEqual(Weather.fromMETSymbol("clearsky_day"), .clear)
        XCTAssertEqual(Weather.fromMETSymbol("fair_night"), .clear)
        XCTAssertEqual(Weather.fromMETSymbol("partlycloudy_polartwilight"), .cloudy)
        XCTAssertEqual(Weather.fromMETSymbol("fog"), .cloudy)
        XCTAssertEqual(Weather.fromMETSymbol("lightrainshowers_day"), .rain)
        XCTAssertEqual(Weather.fromMETSymbol("heavysleet"), .rain)
        XCTAssertEqual(Weather.fromMETSymbol("snowshowers_night"), .snow)
        XCTAssertEqual(Weather.fromMETSymbol("rainandthunder"), .storm)
        XCTAssertEqual(Weather.fromMETSymbol("heavysnowshowersandthunder_day"), .storm)
        XCTAssertNil(Weather.fromMETSymbol("somethingnew"))
    }

    func testTimeOfDayAroundSunriseAndSunset() throws {
        let noon = date("2026-10-12T03:00:00Z")  // 12:00 in Tokyo
        let day = try XCTUnwrap(SunClock.day(containing: noon, at: tokyo))
        // Tokyo in mid-October: sunrise ~05:40, sunset ~17:10 local (UTC+9).
        let hour = { (d: Date) -> Double in (d.timeIntervalSince1970 / 3600 + 9).truncatingRemainder(dividingBy: 24) }
        XCTAssertEqual(hour(day.sunrise), 5.7, accuracy: 0.3)
        XCTAssertEqual(hour(day.sunset), 17.2, accuracy: 0.3)
        XCTAssertLessThan(day.dawn, day.sunrise)
        XCTAssertLessThan(day.sunset, day.dusk)

        XCTAssertEqual(SunClock.timeOfDay(at: day.sunrise.addingTimeInterval(-600), coordinate: tokyo), .dawn)
        XCTAssertEqual(SunClock.timeOfDay(at: noon, coordinate: tokyo), .day)
        XCTAssertEqual(SunClock.timeOfDay(at: day.sunset.addingTimeInterval(-600), coordinate: tokyo), .dusk)
        XCTAssertEqual(SunClock.timeOfDay(at: day.dusk.addingTimeInterval(7200), coordinate: tokyo), .night)
    }

    func testTimeOfDayIsRightAllAroundTheClockFarFromUTC() {
        // Walk a whole day in 10-minute steps in Tokyo, Honolulu and Auckland:
        // every moment must fall in exactly the expected order with no gaps.
        for place in [tokyo, Coordinate(latitude: 21.31, longitude: -157.86), Coordinate(latitude: -36.85, longitude: 174.76)] {
            var seen: [TimeOfDay] = []
            var t = date("2026-10-12T00:00:00Z")
            for _ in 0..<(6 * 24) {
                let phase = SunClock.timeOfDay(at: t, coordinate: place)
                if seen.last != phase { seen.append(phase) }
                t = t.addingTimeInterval(600)
            }
            let cycle: [TimeOfDay] = [.dawn, .day, .dusk, .night]
            for (a, b) in zip(seen, seen.dropFirst()) {
                XCTAssertEqual(cycle[(cycle.firstIndex(of: a)! + 1) % 4], b, "\(place): \(seen)")
            }
            XCTAssertTrue(seen.contains(.dawn) && seen.contains(.day) && seen.contains(.dusk) && seen.contains(.night), "\(place): \(seen)")
        }
    }

    func testNextChangeIsTheNextBoundary() throws {
        let noon = date("2026-10-12T03:00:00Z")
        let day = try XCTUnwrap(SunClock.day(containing: noon, at: tokyo))
        let next = SunClock.nextChange(after: noon, coordinate: tokyo)
        // Day ends half an hour before sunset.
        XCTAssertEqual(next.timeIntervalSince(day.sunset.addingTimeInterval(-1800)), 0, accuracy: 1)
        XCTAssertEqual(SunClock.timeOfDay(at: next.addingTimeInterval(60), coordinate: tokyo), .dusk)
    }

    func testPolarDayAndNight() {
        let tromsoNorth = Coordinate(latitude: 78.2, longitude: 15.6)  // Svalbard
        XCTAssertEqual(SunClock.timeOfDay(at: date("2026-06-21T00:00:00Z"), coordinate: tromsoNorth), .day)
        XCTAssertEqual(SunClock.timeOfDay(at: date("2026-12-21T12:00:00Z"), coordinate: tromsoNorth), .night)
    }

    func testZoneTab() {
        let table = "# comment\nJP\t+353916+1394441\tAsia/Tokyo\nAU\t-3352+15113\tAustralia/Sydney\tNSW\n"
        let tokyo = ZoneTab.coordinate(for: "Asia/Tokyo", in: table)!
        XCTAssertEqual(tokyo.latitude, 35.654, accuracy: 0.001)
        XCTAssertEqual(tokyo.longitude, 139.745, accuracy: 0.001)
        let sydney = ZoneTab.coordinate(for: "Australia/Sydney", in: table)!
        XCTAssertEqual(sydney.latitude, -33.867, accuracy: 0.001)
        XCTAssertNil(ZoneTab.coordinate(for: "Mars/Olympus", in: table))
    }

    func testRoundingForPrivacy() {
        XCTAssertEqual(Coordinate(latitude: 35.68123, longitude: 139.76712).rounded,
                       Coordinate(latitude: 35.68, longitude: 139.77))
    }

    func testActionRules() {
        let sunnySummer = ActionRules.actions(for: WorldContext(timeOfDay: .day, season: .summer, weather: .clear))
        XCTAssertTrue(sunnySummer.contains("sunbathe"))
        XCTAssertTrue(sunnySummer.contains("water"))

        let rainy = ActionRules.actions(for: WorldContext(timeOfDay: .day, season: .autumn, weather: .rain))
        XCTAssertTrue(rainy.contains("raindrops"))
        XCTAssertFalse(rainy.contains("water"), "no watering in the rain")

        let storm = ActionRules.actions(for: WorldContext(timeOfDay: .day, season: .summer, weather: .storm))
        XCTAssertEqual(Set(storm), ["huddle", "groom"])

        let clearNight = ActionRules.actions(for: WorldContext(timeOfDay: .night, season: .winter, weather: .clear))
        XCTAssertTrue(clearNight.contains("stargaze"))
        XCTAssertTrue(clearNight.contains("cocoa"))
        XCTAssertFalse(clearNight.contains("sunbathe"))

        let unknownWeather = ActionRules.actions(for: WorldContext(timeOfDay: .dawn, season: .spring, weather: nil))
        XCTAssertTrue(unknownWeather.contains("stretch"))
        XCTAssertTrue(unknownWeather.contains("petal"))
    }

    func testLivelyDays() {
        let anyDay = ActionRules.actions(for: WorldContext(timeOfDay: .day, season: .autumn, weather: .cloudy))
        for action in ActionRules.lively { XCTAssertTrue(anyDay.contains(action), action) }
        XCTAssertTrue(anyDay.contains("cloudwatch"))

        let rainy = ActionRules.actions(for: WorldContext(timeOfDay: .day, season: .autumn, weather: .rain))
        XCTAssertTrue(rainy.contains("leafbrella"))

        let snowy = ActionRules.actions(for: WorldContext(timeOfDay: .day, season: .winter, weather: .snow))
        XCTAssertTrue(snowy.contains("snowball"))

        let summerNight = ActionRules.actions(for: WorldContext(timeOfDay: .night, season: .summer, weather: .clear))
        XCTAssertTrue(summerNight.contains("fireflies"))
        XCTAssertFalse(summerNight.contains("butterfly"), "butterflies sleep at night")
        XCTAssertFalse(ActionRules.actions(for: WorldContext(timeOfDay: .night, season: .winter, weather: .clear)).contains("fireflies"))

        let springDay = ActionRules.actions(for: WorldContext(timeOfDay: .day, season: .spring, weather: .clear))
        XCTAssertTrue(springDay.contains("butterfly"))

        // the moment's own things still come up often next to the everyday ones
        let sunny = ActionRules.actions(for: WorldContext(timeOfDay: .day, season: .autumn, weather: .clear))
        let share = Double(sunny.filter { $0 == "sunbathe" }.count) / Double(sunny.count)
        XCTAssertGreaterThan(share, 0.2)
    }

    func testGardenGrowsAndStops() {
        XCTAssertEqual(Garden.stage(daysSinceFirstLaunch: 0, stageCount: 6), 0)
        XCTAssertEqual(Garden.stage(daysSinceFirstLaunch: 1.5, stageCount: 6), 1)
        XCTAssertEqual(Garden.stage(daysSinceFirstLaunch: 7, stageCount: 6), 3)
        XCTAssertEqual(Garden.stage(daysSinceFirstLaunch: 400, stageCount: 6), 5)
        XCTAssertEqual(Garden.stage(daysSinceFirstLaunch: 400, stageCount: 3), 2, "skins with fewer stages")
        XCTAssertEqual(Garden.stage(daysSinceFirstLaunch: -3, stageCount: 6), 0, "clock set backwards")
    }
}

final class MeadowTests: XCTestCase {
    func testTheMeadowFillsUpOverThreeMonthsAndStays() {
        XCTAssertEqual(Garden.meadowStage(daysSinceFirstLaunch: 0, stageCount: 7), 0)
        XCTAssertEqual(Garden.meadowStage(daysSinceFirstLaunch: 20.9, stageCount: 7), 0, "nothing new until the flower has bloomed a while")
        XCTAssertEqual(Garden.meadowStage(daysSinceFirstLaunch: 21, stageCount: 7), 1)
        XCTAssertEqual(Garden.meadowStage(daysSinceFirstLaunch: 91, stageCount: 7), 6)
        XCTAssertEqual(Garden.meadowStage(daysSinceFirstLaunch: 5000, stageCount: 7), 6, "never resets")
        XCTAssertEqual(Garden.meadowStage(daysSinceFirstLaunch: 91, stageCount: 3), 2, "clamped to the skin's stages")
    }

    func testEveryNewStageComesAfterTheFlowerHasBloomed() {
        let bloom = Garden.stageDays.last!
        for day in Garden.meadowDays.dropFirst() { XCTAssertGreaterThan(day, bloom) }
        XCTAssertEqual(Garden.meadowDays, Garden.meadowDays.sorted())
    }
}

final class MoonPhaseTests: XCTestCase {
    private func utc(_ text: String) -> Date {
        let formatter = ISO8601DateFormatter()
        return formatter.date(from: text)!
    }

    func testFullMoonOfTheJanuary2000Eclipse() {
        XCTAssertEqual(MoonPhase.illumination(at: utc("2000-01-21T04:44:00Z")), 1, accuracy: 0.02)
        XCTAssertEqual(MoonPhase.moonlight(at: utc("2000-01-21T04:44:00Z")), 1)
    }

    func testNewMoonOfTheApril2024SolarEclipse() {
        XCTAssertEqual(MoonPhase.illumination(at: utc("2024-04-08T18:21:00Z")), 0, accuracy: 0.02)
        XCTAssertEqual(MoonPhase.moonlight(at: utc("2024-04-08T18:21:00Z")), 0)
    }

    func testHalfMoonAQuarterCycleLater() {
        let firstQuarter = utc("2024-04-08T18:21:00Z").addingTimeInterval(29.53 / 4 * 86_400)
        XCTAssertEqual(MoonPhase.illumination(at: firstQuarter), 0.5, accuracy: 0.05)
    }

    func testAgeWrapsWithinOneCycle() {
        for days in stride(from: -400.0, through: 400, by: 13.7) {
            let age = MoonPhase.age(at: utc("2026-01-01T00:00:00Z").addingTimeInterval(days * 86_400))
            XCTAssertGreaterThanOrEqual(age, 0)
            XCTAssertLessThan(age, 29.54)
        }
    }

    func testOnlyClearNightsAreStarry() {
        XCTAssertTrue(WorldContext(timeOfDay: .night, season: .autumn, weather: .clear).isClearNight)
        XCTAssertFalse(WorldContext(timeOfDay: .night, season: .autumn, weather: .cloudy).isClearNight)
        XCTAssertFalse(WorldContext(timeOfDay: .dusk, season: .autumn, weather: .clear).isClearNight)
        XCTAssertFalse(WorldContext(timeOfDay: .night, season: .autumn, weather: nil).isClearNight)
    }
}

final class VisitorRulesTests: XCTestCase {
    func testWhoComesWhen() {
        let sunny = Visitors.candidates(for: WorldContext(timeOfDay: .day, season: .summer, weather: .clear))
        XCTAssertEqual(Set(sunny), ["crab", "seagull", "fish", "friend", "turtle", "ducks", "puffin", "whale"])
        XCTAssertLessThan(sunny.filter { $0 == "friend" }.count, sunny.filter { $0 == "crab" }.count, "the friend is rarer")

        let rainyNight = Visitors.candidates(for: WorldContext(timeOfDay: .night, season: .autumn, weather: .rain))
        XCTAssertEqual(Set(rainyNight), ["fish", "friend", "jelly", "octopus"])

        let storm = Visitors.candidates(for: WorldContext(timeOfDay: .day, season: .summer, weather: .storm))
        XCTAssertTrue(storm.isEmpty, "nobody visits in a storm")

        let snow = Visitors.candidates(for: WorldContext(timeOfDay: .day, season: .winter, weather: .snow))
        XCTAssertEqual(Set(snow), ["seagull", "friend", "penguin"])
    }

    func testPibboHoldsPawsWithHisFriendAndLooksAtEveryoneElse() {
        XCTAssertEqual(Visitors.reaction(to: "friend"), "friendpaw")
        XCTAssertEqual(Visitors.reaction(to: "crab"), "look")
        XCTAssertEqual(Visitors.reaction(to: "ducks"), "hello", "he waves to the ducklings")
    }

    func testNewFolkKeepToTheirHours() {
        let autumnDay = Visitors.candidates(for: WorldContext(timeOfDay: .day, season: .autumn, weather: .clear))
        XCTAssertTrue(autumnDay.contains("turtle"))
        XCTAssertFalse(autumnDay.contains("ducks"), "ducklings only in spring and summer")
        XCTAssertFalse(autumnDay.contains("jelly"), "the jellyfish only glows at night")

        let springRain = Visitors.candidates(for: WorldContext(timeOfDay: .day, season: .spring, weather: .rain))
        XCTAssertFalse(springRain.contains("ducks"), "no duck walk in the rain")

        let clearNight = Visitors.candidates(for: WorldContext(timeOfDay: .night, season: .summer, weather: .clear))
        XCTAssertTrue(clearNight.contains("jelly"))
        XCTAssertFalse(clearNight.contains("turtle"))
    }

    func testWinterFolkAndNightFolk() {
        let winterDay = Visitors.candidates(for: WorldContext(timeOfDay: .day, season: .winter, weather: .clear))
        XCTAssertTrue(winterDay.contains("penguin"))
        XCTAssertFalse(winterDay.contains("puffin"), "puffins are away at sea in winter")
        let summerDay = Visitors.candidates(for: WorldContext(timeOfDay: .day, season: .summer, weather: .clear))
        XCTAssertFalse(summerDay.contains("penguin"), "the penguin only comes in winter")
        XCTAssertLessThan(summerDay.filter { $0 == "whale" }.count, summerDay.filter { $0 == "crab" }.count, "the whale is rare")
        let night = Visitors.candidates(for: WorldContext(timeOfDay: .night, season: .winter, weather: .clear))
        XCTAssertTrue(night.contains("octopus"))
        XCTAssertFalse(night.contains("whale"))
        XCTAssertFalse(night.contains("penguin"))
        XCTAssertEqual(Visitors.reaction(to: "penguin"), "hello", "he waves to the penguin")
    }
}

final class SeagullGiftTests: XCTestCase {
    func testTheFifthVisitBringsTheGiftOnce() {
        for visits in 0..<SeagullGift.visitsBeforeGift {
            XCTAssertEqual(SeagullGift.visit(seagullVisitsSoFar: visits, hasGift: false), "seagull")
        }
        XCTAssertEqual(SeagullGift.visit(seagullVisitsSoFar: SeagullGift.visitsBeforeGift, hasGift: false), "seagullGift")
        XCTAssertEqual(SeagullGift.visit(seagullVisitsSoFar: 40, hasGift: true), "seagull", "only one gift, ever")
    }
}

final class WeatherScheduleTests: XCTestCase {
    let now = Date(timeIntervalSince1970: 1_000_000)

    func testEveryOneToThreeHoursButNeverBeforeExpires() {
        XCTAssertEqual(WeatherSchedule.next(after: now, expires: nil, failed: false), now.addingTimeInterval(3600))
        XCTAssertEqual(WeatherSchedule.next(after: now, expires: now.addingTimeInterval(600), failed: false),
                       now.addingTimeInterval(3600), "at least an hour apart")
        XCTAssertEqual(WeatherSchedule.next(after: now, expires: now.addingTimeInterval(2 * 3600), failed: false),
                       now.addingTimeInterval(2 * 3600))
        XCTAssertEqual(WeatherSchedule.next(after: now, expires: now.addingTimeInterval(5 * 3600), failed: false),
                       now.addingTimeInterval(5 * 3600), "never before Expires, even past 3 hours")
        XCTAssertEqual(WeatherSchedule.next(after: now, expires: nil, failed: true), now.addingTimeInterval(1800))
    }
}
