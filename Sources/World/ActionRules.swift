import Foundation

/// Which small actions fit the moment. Returns a weighted list (an action
/// listed twice is twice as likely); the caller intersects it with the
/// actions the skin actually provides.
public enum ActionRules {
    /// Everyday idle actions.
    public static let idle = ["water", "crack", "groom"]
    /// More of his own little life (v2.5), anywhere, any time: juggling,
    /// a soap bubble, a kelp noodle, a hiccup, peekaboo, a wave, a twirl.
    public static let lively = ["juggle", "blowbubble", "slurp", "hiccup", "peekaboo", "hello", "twirl",
                                // v2.6: a shell on his nose, a sneeze, a roll, a pebble stack, a sea urchin
                                "balance", "sneeze", "roll", "pebbles", "urchin"]

    public static func actions(for context: WorldContext) -> [String] {
        var result: [String] = []
        let wet = context.weather == .rain || context.weather == .storm || context.weather == .snow

        switch context.weather {
        case .storm:
            return ["huddle", "huddle", "groom"]  // no watering or sunbathing in a storm
        case .rain:
            result += ["raindrops", "leafbrella"]
        case .snow:
            result += ["cocoa", "snowball"]
        case .clear:
            if context.timeOfDay == .day && context.season != .winter { result += ["sunbathe", "sunbathe"] }
            if context.timeOfDay == .night { result += ["stargaze", "stargaze"] }
        case .cloudy:
            if context.timeOfDay != .night { result += ["cloudwatch", "cloudwatch"] }
        case nil:
            break
        }

        switch context.timeOfDay {
        case .dawn: result += ["stretch", "yawn"]
        case .dusk: result += ["yawn"]
        case .night: result += ["yawn"]
        case .day: break
        }

        switch context.season {
        case .spring:
            result += ["petal"]
            if context.timeOfDay != .night && !wet { result += ["butterfly"] }
        case .summer:
            if context.timeOfDay == .night && !wet { result += ["fireflies", "fireflies"] }
            if context.timeOfDay == .day && !wet { result += ["butterfly"] }
        case .autumn: result += ["leaf"]
        case .winter where context.weather != .rain: result += ["cocoa"]
        default: break
        }

        // Watering at night or in the rain would be odd.
        let everyday = context.timeOfDay == .night || context.weather == .rain ? ["crack", "groom"] : idle
        // The moment's own things count three times, so the everyday ones don't crowd them out.
        return result + result + result + everyday + lively
    }
}

/// The flower beside Pibbo grows with real days since the first launch: no
/// care needed, never wilts (decided 2026-10-12). After it blooms, the
/// meadow on the long rock to its left keeps filling up for about three
/// months (v0.7.0): something new every two weeks, nothing ever resets.
public enum Garden {
    /// Day thresholds for each meadow stage: bare rock, moss, mushrooms,
    /// succulent, little blue flower, starfish, shell and butterfly.
    public static let meadowDays: [Double] = [0, 21, 35, 49, 63, 77, 91]

    public static func meadowStage(daysSinceFirstLaunch days: Double, stageCount: Int) -> Int {
        guard stageCount > 0 else { return 0 }
        let reached = meadowDays.lastIndex(where: { days >= $0 }) ?? 0
        return min(reached, stageCount - 1)
    }

    /// Day thresholds for each stage: seed, sprout, leaves, bud, bloom, full bloom.
    public static let stageDays: [Double] = [0, 1, 3, 6, 10, 14]

    public static func stage(daysSinceFirstLaunch days: Double, stageCount: Int) -> Int {
        guard stageCount > 0 else { return 0 }
        let reached = stageDays.lastIndex(where: { days >= $0 }) ?? 0
        return min(reached, stageCount - 1)
    }
}
