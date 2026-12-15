import Foundation

/// Kelp Hop 🌿 (v2.5): Pibbo swims along the sea while driftwood and kelp come
/// his way. A click, space or return makes him hop out of the water over them;
/// shells float on the water and up in the air, a starfish only up high, now
/// and then a golden shell. Bumping into something only makes him dizzy for a
/// moment (he can't hop) and never costs points. A round lasts 60 s and the
/// sea slowly speeds up. Calm on purpose, like the other games.
public struct KelpHop: Game {
    public static let id = "kelpHop"

    public enum Obstacle: String, CaseIterable, Sendable {
        case log, kelp

        /// Size in art pixels (the sprite's size in the games sheet).
        var size: (w: Int, h: Int) {
            switch self {
            case .log: return (16, 6)
            case .kelp: return (12, 14)
            }
        }
    }

    public enum Treat: String, CaseIterable, Sendable {
        case shell, starfish, golden

        var points: Int {
            switch self {
            case .shell: return 1
            case .starfish: return 2
            case .golden: return 10
            }
        }
    }

    public struct Thing: Equatable, Sendable {
        public enum Kind: Equatable, Sendable {
            case obstacle(Obstacle)
            case treat(Treat)
        }
        public let kind: Kind
        /// Left edge and top, in art pixels.
        public var x: Double
        public let y: Double
        /// An obstacle he already bumped into, or cleared.
        var done = false
    }

    struct Effect: Equatable {
        let name: String
        let x: Int
        let y: Int
        var age: Double
        let length: Double
    }

    // Layout (art pixels). The sea's surface in the background is at y 101.
    static let pibboX = 24
    static let pibboWidth = 18
    /// His sprite's height; the bottom row is the foam around his paws.
    static let pibboHeight = 11
    /// Top of Pibbo's sprite while he swims (his belly in the water).
    static let swimY = 94.0
    /// Where obstacles rest: their bottom edge, a little under the surface.
    static let floatLine = 105
    /// Treats are 12×12; on the water, or up where only a hop reaches.
    static let treatSize = 12
    static let waterTreatY = 92.0
    static let airTreatY: ClosedRange<Double> = 68...74

    // Tuning.
    static let roundLength: Double = 60
    /// Upward speed at the start of a hop, and gravity (art pixels per s, per s²).
    static let hopSpeed: Double = 120
    static let gravity: Double = 320
    static let dizzyLength: Double = 1
    /// How fast the sea goes by at the start and at the end of a round.
    static let seaSpeed: (start: Double, end: Double) = (42, 80)
    /// Seconds between things coming along at the start and at the end.
    static let spawnInterval: (start: Double, end: Double) = (1.6, 0.95)
    /// After a round ends, clicks are ignored this long (no accidental restart).
    static let restartDelay: Double = 1

    public private(set) var score = 0
    public private(set) var phase: GamePhase = .ready
    /// Top of Pibbo's sprite.
    public private(set) var pibboY = KelpHop.swimY
    /// Upward is negative, like the playfield's y.
    public private(set) var velocity: Double = 0
    public private(set) var things: [Thing] = []
    public private(set) var elapsed: Double = 0
    public private(set) var dizzy: Double = 0
    private var effects: [Effect] = []
    private var untilNext: Double = 0
    private var sinceOver: Double = 0
    private var clock: Double = 0
    /// How far the sea has gone by, for the foam that drifts past.
    private var travelled: Double = 0

    private let random: (ClosedRange<Double>) -> Double

    public init(random: @escaping (ClosedRange<Double>) -> Double = { Double.random(in: $0) }) {
        self.random = random
    }

    public var isHopping: Bool { pibboY < Self.swimY || velocity < 0 }

    /// Seconds left in the round, rounded up (60 … 0).
    public var secondsLeft: Int { Int((Self.roundLength - elapsed).rounded(.up)) }

    private var progress: Double { min(elapsed / Self.roundLength, 1) }

    /// Between rounds the sea keeps drifting by, slowly.
    private var seaSpeed: Double {
        phase == .playing ? Self.seaSpeed.start + (Self.seaSpeed.end - Self.seaSpeed.start) * progress : 20
    }

    public mutating func step(_ input: GameInput, dt: Double) {
        clock += dt
        travelled += seaSpeed * dt
        effects = effects.compactMap { effect in
            var effect = effect
            effect.age += dt
            return effect.age < effect.length ? effect : nil
        }
        dizzy = max(0, dizzy - dt)
        switch phase {
        case .ready:
            if input.pressed { startRound() }
        case .over:
            sinceOver += dt
            if input.pressed && sinceOver >= Self.restartDelay { startRound() }
        case .playing:
            if input.pressed { hop() }
            play(dt: dt)
        }
        fall(dt: dt)
    }

    private mutating func startRound() {
        phase = .playing
        score = 0
        elapsed = 0
        dizzy = 0
        things = []
        untilNext = 0.8
    }

    /// A hop out of the water; only from the water, and not while dizzy.
    private mutating func hop() {
        guard !isHopping, dizzy == 0 else { return }
        velocity = -Self.hopSpeed
        effects.append(Effect(name: "splash", x: Self.pibboX + 2, y: Int(Self.swimY) - 2, age: 0, length: 0.3))
    }

    private mutating func fall(dt: Double) {
        guard isHopping else { return }
        velocity += Self.gravity * dt
        pibboY += velocity * dt
        if pibboY >= Self.swimY {
            pibboY = Self.swimY
            velocity = 0
            effects.append(Effect(name: "splash", x: Self.pibboX + 2, y: Int(Self.swimY) - 2, age: 0, length: 0.45))
        }
    }

    private mutating func play(dt: Double) {
        elapsed += dt
        if elapsed >= Self.roundLength {
            phase = .over
            sinceOver = 0
            things = []
            dizzy = 0
            return
        }
        let dx = seaSpeed * dt
        for index in things.indices { things[index].x -= dx }
        things.removeAll { $0.x < -20 }
        untilNext -= dt
        if untilNext <= 0 {
            spawn()
            let interval = Self.spawnInterval.start + (Self.spawnInterval.end - Self.spawnInterval.start) * progress
            untilNext += interval * random(0.85...1.15)
        }
        meet()
    }

    /// What comes along next: an obstacle (often with a treat above it), a
    /// treat on the water, or one up in the air.
    private mutating func spawn() {
        let x = Double(Playfield.width + 2)
        let roll = random(0...1)
        if roll < 0.65 {
            let obstacle: Obstacle = random(0...1) < 0.55 ? .log : .kelp
            things.append(Thing(kind: .obstacle(obstacle), x: x, y: Double(Self.floatLine - obstacle.size.h)))
            if roll < 0.35 {  // a reward for hopping over it
                let centre = x + Double(obstacle.size.w - Self.treatSize) / 2
                things.append(Thing(kind: .treat(airTreat()), x: centre, y: random(Self.airTreatY)))
            }
        } else if roll < 0.85 {
            things.append(Thing(kind: .treat(.shell), x: x, y: Self.waterTreatY))
        } else {
            things.append(Thing(kind: .treat(airTreat()), x: x, y: random(Self.airTreatY)))
        }
    }

    private func airTreat() -> Treat {
        let roll = random(0...1)
        return roll < 0.06 ? .golden : roll < 0.5 ? .starfish : .shell
    }

    /// Bumps, treats picked up, obstacles cleared.
    private mutating func meet() {
        let body = (left: Double(Self.pibboX + 2), right: Double(Self.pibboX + Self.pibboWidth - 2),
                    top: pibboY + 1, bottom: pibboY + Double(Self.pibboHeight) - 2)
        var kept: [Thing] = []
        for var thing in things {
            switch thing.kind {
            case .obstacle(let obstacle):
                let left = thing.x + 1, right = thing.x + Double(obstacle.size.w) - 1, top = thing.y + 1
                if !thing.done && right > body.left && left < body.right && body.bottom > top {
                    thing.done = true
                    dizzy = Self.dizzyLength
                } else if !thing.done && right < body.left {
                    thing.done = true
                    score += 1  // hopped clean over it
                    effects.append(Effect(name: "sparkle", x: Int(thing.x), y: Int(thing.y) - 12, age: 0, length: 0.35))
                }
                kept.append(thing)
            case .treat(let treat):
                let size = Double(Self.treatSize)
                let overlaps = thing.x + size - 2 > body.left && thing.x + 2 < body.right
                    && thing.y + size - 2 > body.top && thing.y + 2 < body.bottom
                if overlaps {
                    score += treat.points
                    effects.append(Effect(name: "sparkle", x: Int(thing.x), y: Int(thing.y), age: 0, length: 0.4))
                } else {
                    kept.append(thing)
                }
            }
        }
        things = kept
    }

    public var scene: GameScene {
        var scene = GameScene(background: "background")
        let middle = Playfield.width / 2
        let tick = Int(clock * 4)
        // foam drifting by, so the sea moves even when nothing is coming
        let foamGap = 40
        let offset = Int(travelled) % foamGap
        for k in 0...(Playfield.width / foamGap) {
            scene.sprites.append(GameSprite("foam", frame: 0, x: k * foamGap - offset + 6, y: 103))
            scene.sprites.append(GameSprite("foam", frame: 1, x: k * foamGap - offset + 26, y: 108))
        }
        for thing in things {
            let x = Int(thing.x.rounded()), y = Int(thing.y.rounded())
            switch thing.kind {
            case .obstacle(let obstacle):
                scene.sprites.append(GameSprite(obstacle.rawValue, frame: tick % 2, x: x, y: y))
            case .treat(let treat):
                scene.sprites.append(GameSprite(treat.rawValue, frame: tick % 2, x: x, y: y))
            }
        }
        for effect in effects {
            let frames = effect.name == "splash" ? 3 : 2
            let frame = min(Int(effect.age / effect.length * Double(frames)), frames - 1)
            scene.sprites.append(GameSprite(effect.name, frame: frame, x: effect.x, y: effect.y))
        }
        let y = Int(pibboY.rounded())
        let frame = isHopping ? 2 : Int(clock * 4) % 2
        scene.sprites.append(GameSprite("pibbo", frame: frame, x: Self.pibboX, y: y))
        if dizzy > 0 {
            scene.sprites.append(GameSprite("dizzy", frame: tick % 4, x: Self.pibboX + 8, y: y - 10))
        }
        switch phase {
        case .ready:
            scene.texts.append(GameText(.clickToPlay, x: middle, y: 36, align: .center))
            scene.texts.append(GameText(.hopHint, x: middle, y: 50, align: .center))
            scene.texts.append(GameText(.escToClose, x: middle, y: 64, align: .center))
        case .playing:
            scene.texts.append(GameText(.score(score), x: 4, y: 3))
            scene.texts.append(GameText(.timeLeft(secondsLeft), x: middle, y: 3, align: .center))
        case .over:
            scene.texts.append(GameText(.timeUp, x: middle, y: 38, align: .center))
            scene.texts.append(GameText(.score(score), x: middle, y: 52, align: .center))
            if sinceOver >= Self.restartDelay {
                scene.texts.append(GameText(.clickToPlay, x: middle, y: 70, align: .center))
            }
        }
        return scene
    }
}
