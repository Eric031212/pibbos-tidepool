import Foundation

/// The garden as a place to be in (v2.3): opened like a game in its own
/// window, but nothing is scored. Tap an empty plot to plant (a seed picker
/// opens), a growing plant to water it, a flower in bloom to pick it for the
/// pot by the pool. Pibbo walks to the plot and does it with you.
public struct GardenGame: Game {
    public static let id = "garden"

    /// Soil patches: left edge, top (art pixels). Two rows of three.
    static let plots: [(x: Int, y: Int)] = [(22, 64), (68, 64), (114, 64), (22, 92), (68, 92), (114, 92)]
    static let soilSize = (w: 24, h: 8)
    /// The seed picker for every kind there is, on a page.
    static func picker(page: Int) -> SeedPicker.Layout { SeedPicker.layout(count: FlowerKind.allCases.count, page: page) }
    /// Where a kind's packet is on the first page (tests).
    static func seedOrigin(_ i: Int) -> (x: Int, y: Int) {
        let slot = picker(page: 0).slots[i]
        return (slot.x, slot.y)
    }
    static let walkSpeed: Double = 70
    static let messageLength: Double = 2
    static let actionLength: Double = 1.2
    /// Left alone this long, Pibbo wanders off to potter about.
    static let wanderAfter: ClosedRange<Double> = 5...9
    /// Spots he likes to stand: beside each bed, by the shed, on the path, by the pond.
    static let wanderSpots: [(x: Double, y: Double)] = {
        var spots: [(x: Double, y: Double)] = plots.map { p in (x: Double(p.x - 14), y: Double(p.y - 12)) }
        spots.append((x: 126, y: 40))
        spots.append((x: 24, y: 102))
        spots.append((x: 90, y: 76))
        spots.append((x: 40, y: 100))  // watching the frog
        return spots
    }()

    // Garden life (v2.5). Positions match the background (Tools/generate_sprites.py).
    /// Where the frog sits on each lily pad (top-left of its 8×6 sprite).
    static let pads: [(x: Int, y: Int)] = [(61, 102), (77, 105)]
    static let frogSize = (w: 8, h: 6)
    static let hopLength: Double = 0.6
    /// Left alone, the frog hops to the other pad this often.
    static let frogHopEvery: ClosedRange<Double> = 9...18
    /// The robin sits on the birdbath's rim here...
    static let robinPerch = (x: 103, y: 97)
    /// ...one visit every `robinCycle` seconds (never in rain or snow).
    static let robinCycle: Double = 40
    /// The snail's slow crawl along the path (art pixels per second).
    static let snailSpeed: Double = 1.5
    static let snailY = 72

    public let score = 0
    public let phase: GamePhase = .playing

    private let store: GardenStore
    private let clock: GardenClock
    private let now: () -> Date
    /// "rain" or "snow" falls over the garden when it does outside.
    private let weather: String?
    /// The time of day outside (v2.6): "dawn", "day", "dusk" or "night".
    /// The garden takes its light: a pink morning mist, a golden evening,
    /// a deep blue night with stars, lanterns on the fence and, in summer, fireflies.
    private let lighting: String?
    /// The season outside (v2.6): "spring" … "winter". The garden dresses for
    /// it (blossom, falling leaves, snow and a scarf); the flowers grow the same.
    private let season: String?

    /// Lanterns on the fence posts, lit at dusk and night (top-left of the glow).
    static let lanterns: [(x: Int, y: Int)] = [(20, 36), (60, 36), (100, 36)]
    /// Stars in the night sky (they twinkle in turn).
    static let stars: [(x: Int, y: Int)] = [(8, 4), (27, 12), (44, 3), (63, 9), (82, 2), (97, 14), (116, 5), (133, 11), (150, 3), (71, 20)]
    public private(set) var state: GardenState
    /// The plot whose seed picker is open.
    public private(set) var picking: Int?
    public private(set) var pickerPage = 0
    /// The last place the pointer was seen over the playfield (for naming a seed).
    private var pointer: GamePoint?
    private var pibbo = (x: 4.0, y: 82.0)
    private var target: (x: Double, y: Double)?
    private var action: (name: Int, until: Double)?  // frame of the action pose
    private var message: (key: GameText.Key, until: Double)?
    private var time: Double = 0
    private var nextWander: Double = 6
    /// Which lily pad the frog is on, and when its current hop began.
    public private(set) var frogPad = 0
    private var frogHopStart: Double?
    private var nextFrogHop: Double = 12
    private var frogLandedAt: Double?
    private let random: (ClosedRange<Double>) -> Double

    public init(store: GardenStore, clock: GardenClock = GardenClock(), weather: String? = nil,
                lighting: String? = nil, season: String? = nil, now: @escaping () -> Date = Date.init,
                random: @escaping (ClosedRange<Double>) -> Double = { Double.random(in: $0) }) {
        self.store = store
        self.clock = clock
        self.weather = weather
        self.lighting = lighting == "day" ? nil : lighting
        self.season = season
        self.now = now
        self.random = random
        state = store.load()
    }

    public mutating func step(_ input: GameInput, dt: Double) {
        time += dt
        if let p = input.pointer { pointer = p }
        if let tap = input.tap {
            if picking == nil, frogHopStart == nil, Self.isOnFrog(tap, pad: frogPad) {
                hopFrog()
                message = (.ribbit, time + Self.messageLength)
            } else {
                handle(tap)
            }
            nextWander = time + random(Self.wanderAfter)
        }
        if let start = frogHopStart, time - start >= Self.hopLength {
            frogHopStart = nil
            frogPad = 1 - frogPad
            frogLandedAt = time
        } else if frogHopStart == nil, time >= nextFrogHop {
            hopFrog()
        }
        if target == nil, action == nil, picking == nil, time >= nextWander {
            // Nobody about: he potters off somewhere in the garden.
            let index = min(Int(random(0...0.999) * Double(Self.wanderSpots.count)), Self.wanderSpots.count - 1)
            target = Self.wanderSpots[index]
            nextWander = time + random(Self.wanderAfter)
        }
        if let (tx, ty) = target {
            let dx = tx - pibbo.x, dy = ty - pibbo.y
            let distance = (dx * dx + dy * dy).squareRoot()
            let reach = Self.walkSpeed * dt
            if distance <= reach { pibbo = (tx, ty); target = nil } else {
                pibbo = (pibbo.x + dx / distance * reach, pibbo.y + dy / distance * reach)
            }
        }
        if let a = action, a.until <= time { action = nil }
        if let m = message, m.until <= time { message = nil }
    }

    private mutating func handle(_ tap: GamePoint) {
        if let plot = picking {
            let layout = Self.picker(page: pickerPage)
            if layout.isPrevious(tap) { pickerPage -= 1; return }
            if layout.isNext(tap) { pickerPage += 1; return }
            if let slot = layout.slot(at: tap) {
                picking = nil
                change(GardenRules.plant(FlowerKind.allCases[slot.index], in: plot, of: state, now: now()))
                goTo(plot, pose: 6, say: .planted)
                return
            }
            if !layout.contains(tap) { picking = nil }  // a tap outside closes it; inside, nothing happens
            return
        }
        guard let index = Self.plotIndex(at: tap) else { return }
        guard let plot = state.plots[index] else {
            picking = index
            pickerPage = 0
            goTo(index, pose: nil, say: nil)
            return
        }
        if GardenRules.isInBloom(plot, now: now(), clock: clock) {
            change(GardenRules.pick(index, of: state, now: now(), clock: clock))
            goTo(index, pose: 6, say: .forThePool)
        } else {
            change(GardenRules.water(index, of: state, now: now(), clock: clock).state)
            goTo(index, pose: 4, say: .splash)
        }
    }

    private mutating func hopFrog() {
        frogHopStart = time
        nextFrogHop = time + Self.hopLength + random(Self.frogHopEvery)
    }

    /// Whether a tap is on the frog sitting on `pad` (a little generous, so it's easy to hit).
    static func isOnFrog(_ tap: GamePoint, pad: Int) -> Bool {
        let p = pads[pad]
        return tap.x >= Double(p.x - 2) && tap.x < Double(p.x + frogSize.w + 2)
            && tap.y >= Double(p.y - 2) && tap.y < Double(p.y + frogSize.h + 2)
    }

    /// Where the robin is and which frame it shows `t` seconds into its visit
    /// (nil while it's away). Flies in, sits and drinks, flies off to the left.
    static func robin(at t: Double) -> (x: Int, y: Int, frame: Int)? {
        let flap = Int(t * 8) % 2 == 0 ? 2 : 3
        switch t {
        case 0..<2.5:
            let k = t / 2.5
            return (Int(170 - Double(170 - robinPerch.x) * k), Int(14 + Double(robinPerch.y - 14) * k), flap)
        case 2.5..<12:
            return (robinPerch.x, robinPerch.y, Int(t) % 3 == 0 ? 1 : 0)
        case 12..<14.5:
            let k = (t - 12) / 2.5
            return (Int(Double(robinPerch.x) - 110 * k), Int(Double(robinPerch.y) - 80 * k), flap)
        default:
            return nil
        }
    }

    /// The garden's background for a season: blossom in spring, leaves
    /// turning in autumn, snow in winter (summer is the plain one).
    static func background(season: String?) -> String {
        switch season {
        case "spring": return "backgroundSpring"
        case "autumn": return "backgroundAutumn"
        case "winter": return "backgroundWinter"
        default: return "background"
        }
    }

    /// Frames of the sheet's "tint": the light of the hour laid over the garden.
    static let tints: [String: Int] = ["dawn": 0, "dusk": 1, "night": 2]

    /// Which plot a tap is on: the soil and the plant above it.
    static func plotIndex(at tap: GamePoint) -> Int? {
        plots.firstIndex { p in
            tap.x >= Double(p.x) && tap.x < Double(p.x + soilSize.w) && tap.y >= Double(p.y - 16) && tap.y < Double(p.y + soilSize.h)
        }
    }

    private mutating func change(_ new: GardenState) {
        guard new != state else { return }
        state = new
        store.save(new)
    }

    private mutating func goTo(_ index: Int, pose: Int?, say key: GameText.Key?) {
        let p = Self.plots[index]
        target = (Double(p.x - 14), Double(p.y - 12))
        if let pose { action = (pose, time + Self.actionLength) }
        if let key { message = (key, time + Self.messageLength) }
    }

    public var scene: GameScene {
        var scene = GameScene(background: Self.background(season: season))
        scene.showsBest = false
        let at = now()
        // Life that needs no state: clouds drifting, glints on the sea.
        for (k, base) in [20.0, 110.0].enumerated() {
            let drift: Double = base + time * (1.5 + Double(k))
            let x = Int(drift.truncatingRemainder(dividingBy: 176)) - 12
            scene.sprites.append(GameSprite("cloud", x: x, y: 6 + k * 10))
        }
        for (k, x) in [18, 57, 96, 128].enumerated() {
            scene.sprites.append(GameSprite("glint", frame: Int(time * 1.5 + Double(k) * 0.7) % 3 == 0 ? 0 : 1, x: x, y: 31 + (k % 2) * 3))
        }
        for (i, p) in Self.plots.enumerated() {
            let plot = state.plots[i]
            let wet = plot.map { GardenRules.wateredToday($0, now: at, clock: clock) } ?? false
            scene.sprites.append(GameSprite("soil", frame: wet ? 1 : 0, x: p.x, y: p.y))
            if let plot {
                scene.sprites.append(GameSprite(plot.kind.rawValue, frame: GardenRules.stage(plot, now: at, clock: clock),
                                                x: p.x + 4, y: p.y - 12))
            }
        }
        // The snail on the path, the frog on its lily pad, the robin at the birdbath (v2.5).
        let crawl = (time * Self.snailSpeed + 30).truncatingRemainder(dividingBy: Double(Playfield.width + 16))
        scene.sprites.append(GameSprite("snail", frame: Int(time * 1.5) % 2, x: Int(crawl) - 8, y: Self.snailY))
        if let start = frogHopStart {
            let k = min((time - start) / Self.hopLength, 1)
            let from = Self.pads[frogPad], to = Self.pads[1 - frogPad]
            let x = Double(from.x) + Double(to.x - from.x) * k
            let y = Double(from.y) + Double(to.y - from.y) * k - 10 * sin(k * .pi)
            scene.sprites.append(GameSprite("frog", frame: 2, x: Int(x.rounded()), y: Int(y.rounded())))
        } else {
            let pad = Self.pads[frogPad]
            let croak = time.truncatingRemainder(dividingBy: 7) < 0.6
            scene.sprites.append(GameSprite("frog", frame: croak ? 1 : 0, x: pad.x, y: pad.y))
            if let landed = frogLandedAt, time - landed < 0.5 {  // rings where it landed
                scene.sprites.append(GameSprite("ripple", frame: time - landed < 0.25 ? 0 : 1, x: pad.x, y: pad.y + 6))
            }
        }
        if weather != "rain" && weather != "snow",
           let robin = Self.robin(at: (time + 6).truncatingRemainder(dividingBy: Self.robinCycle)) {
            scene.sprites.append(GameSprite("robin", frame: robin.frame, x: robin.x, y: robin.y))
        }
        // Two butterflies fluttering over the beds.
        for k in 0..<2 {
            let phase = Double(k) * 2.4
            let wide: Double = 50 * sin(time * 0.35 + phase)
            let flit: Double = 8 * sin(time * 1.7 + phase)
            let rise: Double = 18 * sin(time * 0.5 + phase * 1.3)
            let flap: Double = 3 * sin(time * 4 + phase)
            let x = Int(70 + wide + flit)
            let y = Int(66 + rise + flap)
            scene.sprites.append(GameSprite("butterfly", frame: k * 2 + Int(time * 7 + phase) % 2, x: x, y: y))
        }
        // Pibbo's frames: 0-1 idle, 2-3 walking, 4-5 watering, 6 holding a flower.
        let frame: Int
        if let pose = action?.name {
            frame = pose == 4 ? 4 + Int(time * 6) % 2 : pose
        } else if target != nil {
            frame = 2 + Int(time * 6) % 2
        } else {
            frame = Int(time * 2) % 2
        }
        scene.sprites.append(GameSprite(season == "winter" ? "pibboScarf" : "pibbo", frame: frame,
                                        x: Int(pibbo.x.rounded()), y: Int(pibbo.y.rounded())))
        // The light of the hour over everything, then what glows through it (v2.6).
        if let lighting, let tint = Self.tints[lighting] {
            scene.sprites.append(GameSprite("tint", frame: tint, x: 0, y: 0))
        }
        if lighting == "night" && weather == nil {
            for (k, star) in Self.stars.enumerated() {
                let twinkle = Int(time * 1.2 + Double(k) * 0.37) % 4 == 0
                scene.sprites.append(GameSprite("star", frame: twinkle ? 1 : 0, x: star.x, y: star.y))
            }
        }
        if lighting == "dusk" || lighting == "night" {
            for (k, lantern) in Self.lanterns.enumerated() {
                let flicker = Int(time * 3 + Double(k)) % 5 == 0
                scene.sprites.append(GameSprite("lantern", frame: flicker ? 1 : 0, x: lantern.x, y: lantern.y))
            }
        }
        if lighting == "night" && season == "summer" && weather == nil {
            for k in 0..<6 {  // fireflies drifting over the beds, blinking
                let phase = Double(k) * 1.9
                let x = Int(80 + 64 * sin(time * 0.21 + phase))
                let y = Int(80 + 22 * sin(time * 0.33 + phase * 1.7))
                if Int(time * 2 + phase) % 3 != 0 { scene.sprites.append(GameSprite("firefly", x: x, y: y)) }
            }
        }
        if season == "autumn" && weather == nil {
            for i in 0..<7 {  // leaves drifting down, worked out from the time
                let x = (i * 41 + Int(sin(time * 0.8 + Double(i)) * 6) + Int(time * 4)) % Playfield.width
                let y = Int(Double(i * 47) + time * 11) % Playfield.height
                scene.sprites.append(GameSprite("leaf", frame: (Int(time * 2) + i) % 2, x: (x + Playfield.width) % Playfield.width, y: y))
            }
        }
        if let weather, weather == "rain" || weather == "snow" {
            for i in 0..<18 {  // a light fall, worked out from the time: no state to keep
                let speed = weather == "rain" ? 90.0 : 18.0
                let x = (i * 37 + (weather == "snow" ? Int(sin(time + Double(i)) * 3) : 0)) % Playfield.width
                let y = Int(Double(i * 53) + time * speed) % Playfield.height
                scene.sprites.append(GameSprite(weather, x: (x + Playfield.width) % Playfield.width, y: y))
            }
        }
        let middle = Playfield.width / 2
        if picking != nil {
            // The picker carries its own title, on its own cream panel: readable over anything.
            let layout = Self.picker(page: pickerPage)
            scene.sprites.append(GameSprite(layout.panel, x: layout.x, y: layout.y))
            for slot in layout.slots {
                scene.sprites.append(GameSprite("seeds", frame: slot.index, x: slot.x, y: slot.y))
            }
            if let a = layout.previous { scene.sprites.append(GameSprite("arrows", frame: 0, x: a.x, y: a.y)) }
            if let a = layout.next { scene.sprites.append(GameSprite("arrows", frame: 1, x: a.x, y: a.y)) }
            let hovered = pointer.flatMap { layout.slot(at: $0) }
            let title: GameText.Key = hovered.map { .flowerName(FlowerKind.allCases[$0.index].rawValue) } ?? .pickSeed
            scene.texts.append(GameText(title, x: layout.titleX, y: layout.titleY, align: .center))
        } else {
            scene.texts.append(GameText(message?.key ?? .gardenHint, x: middle, y: 3, align: .center))
        }
        return scene
    }
}
