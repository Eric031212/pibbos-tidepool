import Foundation

/// Pebble Stack 🪨 (v2.6): otters like stacking stones, and so does Pibbo.
/// A pebble slides back and forth above the stack; a click, space or return
/// drops it. What hangs over the edge breaks off and falls into the sea, so
/// the next pebble is that much narrower; a drop right on top keeps its width
/// and the pebble grows back a little. A pebble that misses only splashes
/// (it costs a moment, never points). A round lasts 60 s; the stack scrolls
/// down as it grows and the pebbles slide a little faster.
public struct PebbleStack: Game {
    public static let id = "pebbleStack"

    public struct Pebble: Equatable, Sendable {
        /// Left edge in art pixels (whole, even).
        public var x: Int
        /// Width in art pixels (even, `minWidth` … `maxWidth`).
        public var width: Int
        /// Which of the sheet's pebble colours.
        public var tint: Int
    }

    struct Effect: Equatable {
        let name: String
        let x: Int
        /// In stack coordinates (before scrolling), like the pebbles.
        let y: Double
        var age: Double
        let length: Double
        let frame: Int
    }

    struct Falling: Equatable {
        var pebble: Pebble
        var y: Double
        /// Lands on the stack (true) or misses and drops into the sea.
        let lands: Bool
        /// The piece hanging over the edge, if any, that breaks off on landing.
        let chip: Pebble?
    }

    // Layout (art pixels). The sea's surface in the background is at y 101.
    static let pebbleHeight = 6
    /// Top of the base rock the stack starts on.
    static let baseY = 100
    static let baseX = 52
    static let baseWidth = 56
    /// Where the sliding pebble rides (screen y).
    static let sliderY = 22.0
    /// Sliding range of a pebble's left edge.
    static let slideRange = (left: 6, right: 154)
    static let maxWidth = 40
    static let minWidth = 4
    /// The stack's top is kept at least this far down the screen.
    static let keepTopBelow = 50.0
    static let pibboX = 8
    static let pibboY = 94
    static let tints = 3

    // Tuning.
    static let roundLength: Double = 60
    /// Sliding speed at the start, more per pebble stacked, and at most.
    static let slideSpeed: (start: Double, perPebble: Double, most: Double) = (42, 3, 104)
    static let fallSpeed: Double = 240
    /// Off by this much or less counts as right on top.
    static let perfectSlack = 1
    /// A drop right on top grows the next pebble back by this much.
    static let regrow = 2
    /// A missed pebble splashes; the next one comes after this long.
    static let missPause: Double = 0.6
    static let restartDelay: Double = 1

    public private(set) var score = 0
    public private(set) var phase: GamePhase = .ready
    public private(set) var stack: [Pebble] = []
    /// The pebble sliding above, waiting to drop (nil while one falls or after a miss).
    public private(set) var slider: Pebble?
    public private(set) var elapsed: Double = 0
    /// How far the stack has scrolled down the screen.
    public private(set) var scroll: Double = 0
    private var falling: Falling?
    private var chips: [(pebble: Pebble, y: Double)] = []
    private var effects: [Effect] = []
    private var direction: Double = 1
    private var sliderX: Double = 6
    private var untilNext: Double = 0
    private var sinceOver: Double = 0
    private var clock: Double = 0
    /// When Pibbo last cheered (a drop right on top).
    private var cheeredAt: Double = -10
    private var placed = 0

    private let random: (ClosedRange<Double>) -> Double

    public init(random: @escaping (ClosedRange<Double>) -> Double = { Double.random(in: $0) }) {
        self.random = random
    }

    /// Seconds left in the round, rounded up (60 … 0).
    public var secondsLeft: Int { Int((Self.roundLength - elapsed).rounded(.up)) }

    /// Top edge (stack coordinates) of the stack: the base rock or the last pebble.
    var top: Int { Self.baseY - stack.count * Self.pebbleHeight }

    /// The surface the next pebble lands on.
    var surface: (x: Int, width: Int) {
        stack.last.map { ($0.x, $0.width) } ?? (Self.baseX + (Self.baseWidth - Self.maxWidth) / 2, Self.maxWidth)
    }

    var slideSpeed: Double {
        min(Self.slideSpeed.start + Self.slideSpeed.perPebble * Double(stack.count), Self.slideSpeed.most)
    }

    public mutating func step(_ input: GameInput, dt: Double) {
        clock += dt
        effects = effects.compactMap { effect in
            var effect = effect
            effect.age += dt
            return effect.age < effect.length ? effect : nil
        }
        chips = chips.compactMap { chip -> (pebble: Pebble, y: Double)? in
            let y = chip.y + Self.fallSpeed * 0.7 * dt
            return y < Double(Self.baseY + 40) ? (pebble: chip.pebble, y: y) : nil
        }
        // The stack scrolls down gently so its top stays in view.
        let wanted = max(0, Self.keepTopBelow - Double(top))
        if scroll < wanted { scroll = min(wanted, scroll + 30 * dt) }
        switch phase {
        case .ready:
            if input.pressed { startRound() }
        case .over:
            sinceOver += dt
            if input.pressed && sinceOver >= Self.restartDelay { startRound() }
        case .playing:
            play(input, dt: dt)
        }
    }

    private mutating func startRound() {
        phase = .playing
        score = 0
        elapsed = 0
        scroll = 0
        stack = []
        chips = []
        falling = nil
        placed = 0
        nextPebble(width: Self.maxWidth)
    }

    private mutating func nextPebble(width: Int) {
        let fromLeft = random(0...1) < 0.5
        let x = fromLeft ? Self.slideRange.left : Self.slideRange.right - width
        direction = fromLeft ? 1 : -1
        sliderX = Double(x)
        slider = Pebble(x: x, width: width, tint: placed % Self.tints)
    }

    private mutating func play(_ input: GameInput, dt: Double) {
        elapsed += dt
        if elapsed >= Self.roundLength {
            phase = .over
            sinceOver = 0
            slider = nil
            falling = nil
            return
        }
        if var pebble = slider {
            sliderX += direction * slideSpeed * dt
            let rightmost = Double(Self.slideRange.right - pebble.width)
            if sliderX <= Double(Self.slideRange.left) { sliderX = Double(Self.slideRange.left); direction = 1 }
            if sliderX >= rightmost { sliderX = rightmost; direction = -1 }
            pebble.x = Int(sliderX / 2) * 2  // whole, even art pixels: crisp edges
            slider = pebble
            if input.pressed { drop(pebble) }
        } else if var fall = falling {
            fall.y += Self.fallSpeed * dt
            let landing = Double(top - Self.pebbleHeight)
            if fall.lands && fall.y >= landing {
                land(fall)
            } else if !fall.lands && fall.y >= Double(Self.baseY + 6) {
                falling = nil
                effects.append(Effect(name: "splash", x: fall.pebble.x + fall.pebble.width / 2 - 6, y: Double(Self.baseY - 4) - scroll,
                                      age: 0, length: 0.45, frame: 0))
                untilNext = Self.missPause
            } else {
                falling = fall
            }
        } else {
            untilNext -= dt
            if untilNext <= 0 { nextPebble(width: stack.last?.width ?? Self.maxWidth) }
        }
    }

    /// Lets the sliding pebble go: works out now what lands and what breaks off.
    private mutating func drop(_ pebble: Pebble) {
        slider = nil
        let under = surface
        let left = max(pebble.x, under.x), right = min(pebble.x + pebble.width, under.x + under.width)
        let y = Self.sliderY - scroll  // screen → stack coordinates
        guard right - left >= Self.minWidth else {
            falling = Falling(pebble: pebble, y: y, lands: false, chip: nil)
            return
        }
        var kept = Pebble(x: left, width: right - left, tint: pebble.tint)
        var chip: Pebble?
        if abs(pebble.x - under.x) <= Self.perfectSlack {
            // Right on top: it lands whole, lined up, and grows back a little.
            kept = Pebble(x: under.x, width: min(under.width + Self.regrow, Self.maxWidth), tint: pebble.tint)
            if kept.x + kept.width > Self.slideRange.right { kept.x = Self.slideRange.right - kept.width }
        } else if pebble.x < under.x {
            chip = Pebble(x: pebble.x, width: under.x - pebble.x, tint: pebble.tint)
        } else {
            chip = Pebble(x: right, width: pebble.x + pebble.width - right, tint: pebble.tint)
        }
        falling = Falling(pebble: kept, y: y, lands: true, chip: chip)
    }

    private mutating func land(_ fall: Falling) {
        falling = nil
        stack.append(fall.pebble)
        placed += 1
        score += 1
        let y = Double(top)
        if let chip = fall.chip {
            chips.append((pebble: chip, y: y))
        } else {
            score += 1  // right on top
            cheeredAt = clock
            effects.append(Effect(name: "sparkle", x: fall.pebble.x + fall.pebble.width / 2 - 6, y: y - 12, age: 0, length: 0.4, frame: 0))
        }
        effects.append(Effect(name: "dust", x: fall.pebble.x - 2, y: y + 2, age: 0, length: 0.25, frame: 0))
        nextPebble(width: fall.pebble.width)
    }

    public var scene: GameScene {
        var scene = GameScene(background: "background")
        let middle = Playfield.width / 2
        let shift = Int(scroll.rounded())
        scene.sprites.append(GameSprite("base", x: Self.baseX, y: Self.baseY + shift))
        for (k, pebble) in stack.enumerated() {
            let y = Self.baseY - (k + 1) * Self.pebbleHeight + shift
            guard y > -Self.pebbleHeight else { continue }
            scene.sprites.append(Self.sprite(pebble, y: y))
        }
        for chip in chips {
            scene.sprites.append(Self.sprite(chip.pebble, y: Int(chip.y.rounded()) + shift))
        }
        if let fall = falling {
            scene.sprites.append(Self.sprite(fall.pebble, y: Int(fall.y.rounded()) + shift))
        }
        if let slider {
            scene.sprites.append(Self.sprite(slider, y: Int(Self.sliderY)))
        }
        for effect in effects {
            let frames = effect.name == "splash" ? 3 : 2
            let frame = min(Int(effect.age / effect.length * Double(frames)), frames - 1)
            scene.sprites.append(GameSprite(effect.name, frame: frame, x: effect.x, y: Int(effect.y.rounded()) + shift))
        }
        // Pibbo floats by the stack and watches; a drop right on top makes him hop for joy.
        let cheering = clock - cheeredAt < 0.5
        scene.sprites.append(GameSprite("pibbo", frame: cheering ? 2 : Int(clock * 3) % 2,
                                        x: Self.pibboX, y: Self.pibboY - (cheering ? 6 : 0)))
        switch phase {
        case .ready:
            scene.texts.append(GameText(.clickToPlay, x: middle, y: 36, align: .center))
            scene.texts.append(GameText(.stackHint, x: middle, y: 50, align: .center))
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

    /// A pebble of any width is drawn from the sheet's pebble of that width
    /// ("pebble<width>", one frame per tint).
    static func sprite(_ pebble: Pebble, y: Int) -> GameSprite {
        GameSprite("pebble\(pebble.width)", frame: pebble.tint, x: pebble.x, y: y)
    }

    /// Every width a pebble or a broken-off piece can have (the sheet draws each).
    public static var widths: [Int] { Array(stride(from: 2, through: maxWidth, by: 2)) }
}
