import AppKit
import Content
import QuartzCore

/// Plays skin clips as Core Animation keyframe animations on `contents`, so
/// the system render server animates Pibbo and this process stays idle
/// (spike 4: 0 % CPU, 0 wakeups). Discrete frames, nearest-neighbour scaling.
/// Also shows the skin's optional flower in `gardenLayer`.
final class SpriteRenderer {
    let layer = CALayer()
    let gardenLayer = CALayer()
    /// Holiday extras over the flower; a sublayer of `gardenLayer`, so they
    /// show and hide with the flower.
    private let decorLayer = CALayer()
    /// Holiday extras over the meadow (a sublayer of the meadow layer).
    private let meadowDecorLayer = CALayer()
    /// The season over the flower's rock and the meadow (v2.0): under snow,
    /// decor and props.
    private let seasonLayer = CALayer()
    private let seasonMeadowLayer = CALayer()
    /// The playing radio theme's prop, beside the flower (also a sublayer of it).
    private let propLayer = CALayer()
    /// The meadow on the long rock left of the flower; a sublayer of
    /// `gardenLayer` one cell to its left, so it shows and hides with it.
    private let meadowLayer = CALayer()
    /// A message in a bottle, in the flower's cell *under* the garden: the
    /// rocks cover it, the channel between them shows it, and its own strip
    /// of water carries it while the garden hides.
    let bottleLayer = CALayer()
    /// Rain or snow falling over each cell of the pool (Pibbo's, flower's, meadow's).
    private let weatherLayers = [CALayer(), CALayer(), CALayer()]
    /// The rainbow's three pieces: over the meadow, the flower and Pibbo. All
    /// sublayers of the garden, so the rainbow shows and hides with it.
    private let rainbowLayers = [CALayer(), CALayer(), CALayer()]
    /// A petal, fluff or leaf drifting across the pool (a sublayer of the garden).
    private let driftLayer = CALayer()
    /// The seagull's present, lying on the meadow rock.
    private let giftLayer = CALayer()
    /// Snow resting on the flower's rock and the meadow's.
    private let snowLayers = [CALayer(), CALayer()]
    /// A visitor walking, flying or swimming along the pool (plays once).
    let visitorLayer = CALayer()
    /// A shooting star streaking over the pool (plays once, on top of everything).
    let starLayer = CALayer()
    /// The aurora (v2.6): ribbons of light over the whole pool, behind
    /// everything; three pieces, over the meadow's, the flower's and Pibbo's cells.
    let auroraLayer = CALayer()
    private let auroraPieces = [CALayer(), CALayer(), CALayer()]
    /// Splash effect drawn over the water where the user clicked.
    let rippleLayer = CALayer()
    let pointSize: CGFloat
    private lazy var ripple = OneShot(rippleLayer)
    private lazy var walkOn = OneShot(visitorLayer)
    private lazy var star = OneShot(starLayer)
    private lazy var aurora = OneShot(auroraLayer)
    var hasGarden: Bool { pack.manifest.garden != nil }
    var hasMeadow: Bool { pack.hasMeadow }

    private let pack: SkinPack
    /// The sheet as drawn; `sheet` is it with the water coloured for `lighting`.
    private let baseSheet: CGImage
    private var sheet: CGImage
    private var frameCache: [String: [CGImage]] = [:]
    private(set) var currentClip: String?
    /// Length of the in-between played by the last clip switch (0 = a cut).
    private var transitionDuration: CFTimeInterval = 0
    private var gardenVisible = true
    private var isPaused = false

    /// Beats of the built-in track playing now: clips with `beats` (the
    /// `music` bob) play in time with it. Changing it re-syncs at once.
    var beat: BeatSync? {
        didSet { if currentClipHasBeats { restartCurrentClip() } }
    }
    private var currentClipHasBeats = false

    /// Time of day ("dawn", "day", "dusk", "night"): colours the water.
    /// Changing it redraws everything once.
    var lighting: String? {
        didSet { if lighting != oldValue { applyLighting() } }
    }

    /// How full the moon is (0…1): the glints on the night water.
    var moonlight: Double = 1 {
        didSet { if moonlight != oldValue && lighting == "night" { applyLighting() } }
    }

    /// The playing radio theme's mood (v2.4): its colours on the water instead
    /// of the time of day's; nil = none. The whole pool cross-fades over 1 s.
    var mood: String? {
        didSet {
            guard mood != oldValue else { return }
            let fade = CATransition()
            fade.type = .fade
            fade.duration = 1
            layer.superlayer?.add(fade, forKey: "mood")
            applyLighting()
        }
    }

    /// Recolours the water for `mood`, `lighting` and `moonlight` and redraws everything once.
    private func applyLighting() {
        let tint = pack.waterTint(for: lighting, moonlight: moonlight, mood: mood)
        sheet = tint.flatMap { Self.tinted(baseSheet, with: $0, frameSize: pack.manifest.frameSize) } ?? baseSheet
        frameCache.removeAll()
        if let stage = gardenStage {
            gardenStage = nil
            showGarden(stage: stage)
        }
        if let stage = meadowStage {
            meadowStage = nil
            showMeadow(stage: stage)
        }
        if !bottleLayer.isHidden {
            bottleLayer.isHidden = true
            showBottle(true)
        }
        showDecor()
        showSeason()
        showProp()
        showWeather()
        showSnowCover()
        showGift()
        showRainbow()
        showDrift()
        restartCurrentClip()
    }

    private static func tinted(_ image: CGImage, with tint: WaterTint, frameSize: Int) -> CGImage? {
        let (width, height) = (image.width, image.height)
        // Same colour space as the sheet, so drawing copies the pixels unchanged.
        guard let space = image.colorSpace ?? CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        var pixels = [UInt8](repeating: 0, count: width * height * 4)
        return pixels.withUnsafeMutableBytes { raw -> CGImage? in
            guard let context = CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                          bytesPerRow: width * 4, space: space,
                                          bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
            tint.recolor(raw.bindMemory(to: UInt8.self), width: width, height: height, frameSize: frameSize)
            return context.makeImage()
        }
    }

    /// Holiday outfit worn by every clip (nil = none). Setting it redraws
    /// the current clip on the next `show`.
    var outfit: String? {
        didSet {
            guard outfit != oldValue else { return }
            currentClip = nil
            showDecor()
        }
    }

    init(pack: SkinPack, scale: Int) throws {
        guard let image = NSImage(contentsOf: pack.spriteSheetURL)?
            .cgImage(forProposedRect: nil, context: nil, hints: nil) else {
            throw SkinError.unreadable(pack.spriteSheetURL.path)
        }
        self.pack = pack
        baseSheet = image
        sheet = image
        pointSize = CGFloat(pack.manifest.frameSize * scale)
        let noFades: [String: CAAction] = ["contents": NSNull(), "position": NSNull(), "bounds": NSNull(), "hidden": NSNull(), "opacity": NSNull()]
        rippleLayer.isHidden = true
        for extra in [decorLayer, propLayer] {
            extra.isHidden = true
            gardenLayer.addSublayer(extra)
        }
        meadowLayer.isHidden = !pack.hasMeadow
        gardenLayer.insertSublayer(meadowLayer, at: 0)
        // Snow sits on the rocks under decor and props; falling weather goes on top.
        gardenLayer.insertSublayer(seasonLayer, at: 1)
        gardenLayer.insertSublayer(snowLayers[0], at: 2)
        meadowLayer.addSublayer(seasonMeadowLayer)
        meadowLayer.addSublayer(giftLayer)
        meadowLayer.addSublayer(meadowDecorLayer)
        meadowLayer.addSublayer(rainbowLayers[0])
        gardenLayer.addSublayer(rainbowLayers[1])
        gardenLayer.addSublayer(rainbowLayers[2])
        rainbowLayers.forEach { $0.isHidden = true }
        gardenLayer.addSublayer(driftLayer)
        driftLayer.isHidden = true
        meadowDecorLayer.isHidden = true
        meadowLayer.addSublayer(snowLayers[1])
        giftLayer.isHidden = true
        layer.addSublayer(weatherLayers[0])
        gardenLayer.addSublayer(weatherLayers[1])
        meadowLayer.addSublayer(weatherLayers[2])
        (weatherLayers + snowLayers).forEach { $0.isHidden = true }
        bottleLayer.isHidden = true
        starLayer.isHidden = true
        visitorLayer.isHidden = true
        seasonLayer.isHidden = true
        seasonMeadowLayer.isHidden = true
        for sprite in [layer, gardenLayer, rippleLayer, decorLayer, meadowDecorLayer, seasonLayer, seasonMeadowLayer, propLayer, meadowLayer, bottleLayer, starLayer,
                       visitorLayer, giftLayer]
            + weatherLayers + snowLayers + rainbowLayers + [driftLayer] {
            sprite.frame = CGRect(x: 0, y: 0, width: pointSize, height: pointSize)
            sprite.magnificationFilter = .nearest
            sprite.actions = noFades
        }
        meadowLayer.frame.origin.x = -pointSize
        rainbowLayers[2].frame.origin.x = pointSize  // over Pibbo's cell (he is drawn on top)
        auroraLayer.isHidden = true
        auroraLayer.actions = noFades
        auroraLayer.frame = CGRect(x: 0, y: 0, width: pointSize * 3, height: pointSize)
        for (k, piece) in auroraPieces.enumerated() {
            piece.frame = CGRect(x: pointSize * CGFloat(k), y: 0, width: pointSize, height: pointSize)
            piece.magnificationFilter = .nearest
            piece.actions = noFades
            auroraLayer.addSublayer(piece)
        }
    }

    private var gardenStage: Int?
    private var meadowStage: Int?

    /// Shows the meadow at a stage (no-op for skins without one).
    func showMeadow(stage: Int) {
        guard stage != meadowStage, let rect = pack.meadowFrameRect(stage: stage, season: season) else { return }
        meadowStage = stage
        meadowLayer.contents = sheet.cropping(to: CGRect(x: rect.x, y: rect.y, width: rect.width, height: rect.height))
    }

    /// Floats the message in a bottle, or takes it away.
    func showBottle(_ visible: Bool) {
        guard visible != !bottleLayer.isHidden else { return }
        bottleLayer.removeAllAnimations()
        guard visible, let clip = pack.manifest.bottle else {
            bottleLayer.isHidden = true
            return
        }
        let frames = self.frames(for: "bottle", clip: clip)
        bottleLayer.contents = frames.first
        bottleLayer.isHidden = false
        Self.fadeIn(bottleLayer, over: 0.8)  // drifts in rather than appearing
        guard frames.count > 1 else { return }
        let animation = keyframes(frames, fps: clip.fps)
        animation.repeatCount = .infinity
        bottleLayer.add(animation, forKey: "frames")
    }

    /// Shows the flower at a growth stage (no-op for skins without a garden).
    func showGarden(stage: Int) {
        let picked = potFlower.flatMap { pack.potFlowerFrameRect(kind: $0, season: season) }
        guard stage != gardenStage, let rect = picked ?? pack.gardenFrameRect(stage: stage, season: season) else { return }
        gardenStage = stage
        gardenLayer.contents = sheet.cropping(to: CGRect(x: rect.x, y: rect.y, width: rect.width, height: rect.height))
    }

    /// The season's drifting thing ("spring", "summer", "autumn"), or nil.
    var drift: String? {
        didSet { if drift != oldValue { showDrift() } }
    }

    /// Every ~30 s the item crosses the pool from the meadow to past Pibbo in
    /// whole art pixels, bobbing a little, then waits off to the side. One
    /// looping Core Animation keyframe animation: no timers.
    private func showDrift() {
        driftLayer.removeAllAnimations()
        guard let season = drift, let clip = pack.manifest.drift?[season] else {
            driftLayer.isHidden = true
            return
        }
        let flutter = keyframes(frames(for: "drift#\(season)", clip: clip), fps: clip.fps)
        flutter.repeatCount = .infinity
        let artPixel = pointSize / CGFloat(pack.manifest.frameSize)
        let size = pack.manifest.frameSize
        let left = hasMeadow ? -size : 0  // garden-layer coordinates, in art pixels
        let steps = Array(stride(from: left - 4, through: 2 * size + 2, by: 2))
        let bob = [0, 1, 2, 1]
        let hold = 30.0, crossing = Double(steps.count) / 3  // 3 art-pixel steps per second
        let move = CAKeyframeAnimation(keyPath: "position")
        move.values = steps.enumerated().map { k, x in
            // The item sits in its frame's top rows; lower the frame 2–4 art
            // pixels (y grows upward) so it floats over the pool, inside the window.
            NSValue(point: CGPoint(x: (CGFloat(x) + CGFloat(size) / 2) * artPixel,
                                   y: pointSize / 2 - CGFloat(2 + bob[k % bob.count]) * artPixel))
        } + [NSValue(point: CGPoint(x: -pointSize * 3, y: pointSize / 2))]
        move.calculationMode = .discrete
        let total = crossing + hold
        move.keyTimes = (0...steps.count).map { NSNumber(value: Double($0) / 3 / total) } + [1]
        move.duration = total
        move.repeatCount = .infinity
        driftLayer.contents = nil
        driftLayer.isHidden = false
        driftLayer.add(flutter, forKey: "flutter")
        driftLayer.add(move, forKey: "drift")
    }

    /// Whether a rainbow arches over the pool.
    var rainbowVisible = false {
        didSet { if rainbowVisible != oldValue { showRainbow() } }
    }

    private func showRainbow() {
        let size = pack.manifest.frameSize
        for (cell, piece) in rainbowLayers.enumerated() {
            guard rainbowVisible, let rainbow = pack.manifest.rainbow, cell < rainbow.stages, cell > 0 || hasMeadow else {
                piece.isHidden = true
                continue
            }
            piece.contents = sheet.cropping(to: CGRect(x: cell * size, y: rainbow.row * size, width: size, height: size))
            if piece.isHidden { Self.fadeIn(piece, over: 2) }  // the arc comes out slowly
            piece.isHidden = false
        }
    }

    /// Whether the seagull's present lies on the meadow rock.
    var showsGift = false {
        didSet { if showsGift != oldValue { showGift() } }
    }

    private func showGift() {
        guard showsGift, hasMeadow, let gift = pack.manifest.gift else {
            giftLayer.isHidden = true
            return
        }
        let size = pack.manifest.frameSize
        giftLayer.contents = sheet.cropping(to: CGRect(x: 0, y: gift.row * size, width: size, height: size))
        giftLayer.isHidden = false
    }

    /// "rain" or "snow" falling over the pool (nil = none).
    var weatherEffect: String? {
        didSet { if weatherEffect != oldValue { showWeather() } }
    }

    /// Snow resting on the rocks.
    var snowCovered = false {
        didSet { if snowCovered != oldValue { showSnowCover() } }
    }

    private func showWeather() {
        let clip = weatherEffect.flatMap { pack.manifest.weatherEffects?[$0] }
        for (cell, effect) in weatherLayers.enumerated() {
            let shown = cell == 0 || (cell == 1 && hasGarden) || (cell == 2 && hasMeadow)
            loop(shown ? clip : nil, named: "weather#\(weatherEffect ?? "")", on: effect)
        }
    }

    private func showSnowCover() {
        for (cell, cover) in snowLayers.enumerated() {
            let rect = snowCovered && (cell == 0 || hasMeadow) ? pack.snowCoverFrameRect(cell: cell) : nil
            cover.contents = rect.flatMap { sheet.cropping(to: CGRect(x: $0.x, y: $0.y, width: $0.width, height: $0.height)) }
            cover.isHidden = rect == nil
        }
    }

    /// Name of the radio prop to show (nil = none). See `SkinPack.prop(named:)`.
    var prop: String? {
        didSet { if prop != oldValue { showProp() } }
    }

    /// Plays the current holiday's extras over the flower, or hides them.
    private func showDecor() {
        let night = lighting == "night"
        let key = "\(outfit ?? "")\(night ? "@night" : "")"
        loop(pack.decor(for: outfit, night: night), named: "decor#\(key)", on: decorLayer)
        loop(pack.meadowDecor(for: outfit, night: night), named: "meadowDecor#\(key)", on: meadowDecorLayer)
    }

    /// The flower picked in the garden (v2.3), shown in the pot; nil = the growing one.
    var potFlower: String? {
        didSet {
            guard potFlower != oldValue, let stage = gardenStage else { return }
            gardenStage = nil
            showGarden(stage: stage)
        }
    }

    /// The season ("spring" … "winter"; nil = none) dressing the rocks.
    var season: String? {
        didSet {
            guard season != oldValue else { return }
            // Redraw the flower and meadow in the season's colours.
            if let stage = gardenStage { gardenStage = nil; showGarden(stage: stage) }
            if let stage = meadowStage { meadowStage = nil; showMeadow(stage: stage) }
            showSeason()
        }
    }

    private func showSeason() {
        let night = lighting == "night"
        let key = "\(season ?? "")\(night ? "@night" : "")"
        loop(pack.seasonDecor(for: season, night: night), named: "season#\(key)", on: seasonLayer)
        loop(pack.seasonMeadow(for: season, night: night), named: "seasonMeadow#\(key)", on: seasonMeadowLayer)
    }

    private func showProp() {
        loop(pack.prop(named: prop), named: "prop#\(prop ?? "")", on: propLayer)
    }

    /// A short opacity fade-in, played by the render server (no timers).
    private static func fadeIn(_ layer: CALayer, over duration: CFTimeInterval) {
        let fade = CABasicAnimation(keyPath: "opacity")
        fade.fromValue = 0
        fade.toValue = 1
        fade.duration = duration
        fade.timingFunction = CAMediaTimingFunction(name: .easeOut)
        layer.add(fade, forKey: "fadeIn")
    }

    /// Loops `clip` on one of the flower's extra layers, or hides the layer.
    private func loop(_ clip: Clip?, named name: String, on extra: CALayer) {
        extra.removeAllAnimations()
        guard let clip else {
            extra.isHidden = true
            return
        }
        let frames = self.frames(for: name, clip: clip)
        extra.contents = frames.first
        let wasHidden = extra.isHidden
        extra.isHidden = false
        if wasHidden { Self.fadeIn(extra, over: 0.4) }  // a prop or decor arriving fades in
        guard frames.count > 1 else { return }
        let animation = keyframes(frames, fps: clip.fps)
        animation.repeatCount = .infinity
        extra.add(animation, forKey: "frames")
    }

    /// Shows or hides the flower in step with Pibbo's last clip switch: it
    /// stays until he has sunk, and comes back halfway through his rise.
    func setGardenVisible(_ visible: Bool) {
        guard visible != gardenVisible else { return }
        gardenVisible = visible
        // Fade with his rise or sink instead of popping (v2.0): coming up, the
        // rocks surface from about a third of the way through his rise; going
        // down, they fade while he sinks. Rendered by Core Animation.
        let current = gardenLayer.presentation()?.opacity ?? gardenLayer.opacity
        gardenLayer.removeAnimation(forKey: "visibility")
        gardenLayer.opacity = visible ? 1 : 0
        let lead = transitionDuration * (visible ? 0.3 : 0.1)
        let length = max(0.35, transitionDuration * (visible ? 0.7 : 0.8))
        let fade = CABasicAnimation(keyPath: "opacity")
        fade.fromValue = current
        fade.toValue = visible ? 1 : 0
        fade.beginTime = gardenLayer.convertTime(CACurrentMediaTime(), from: nil) + lead
        fade.duration = length
        fade.fillMode = .backwards
        fade.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        gardenLayer.add(fade, forKey: "visibility")
    }

    /// Shows a state or action by name, applying the pack's fallbacks. When
    /// the skin has an in-between clip for this switch, it plays once first
    /// and the new clip takes over when it ends, all scheduled in Core
    /// Animation (no timers).
    func show(_ name: String) {
        let (resolvedName, clip) = pack.resolve(name, outfit: outfit)
        guard resolvedName != currentClip else { return }
        let previous = currentClip
        currentClip = resolvedName
        currentClipHasBeats = clip.beats != nil
        transitionDuration = 0

        let frames = self.frames(for: "\(resolvedName)#\(outfit ?? "")", clip: clip)
        layer.removeAnimation(forKey: "transition")
        layer.removeAnimation(forKey: "frames")
        layer.contents = clip.loops ? frames.first : frames.last

        let now = layer.convertTime(CACurrentMediaTime(), from: nil)
        var start = now
        if let previous, let between = pack.transition(from: previous, to: resolvedName, outfit: outfit) {
            let inBetween = self.frames(for: "\(previous)>\(resolvedName)#\(outfit ?? "")", clip: between)
            if !inBetween.isEmpty {
                let animation = keyframes(inBetween, fps: between.fps)
                animation.beginTime = start
                layer.add(animation, forKey: "transition")
                start += animation.duration
                transitionDuration = animation.duration
            }
        }
        guard frames.count > 1 || layer.animation(forKey: "transition") != nil else { return }

        // Added after the in-between, so it wins once it begins.
        let animation = keyframes(frames, fps: clip.fps)
        animation.beginTime = start
        if let beats = clip.beats, let beat {
            // One loop per `beats` beats, entered mid-loop so frame 0 lands on a beat.
            animation.duration = beat.grid.beatLength * Double(beats)
            let trackTime = CACurrentMediaTime() + (start - now) - beat.trackStart
            animation.timeOffset = beat.grid.phase(at: trackTime, beats: beats)
        }
        if clip.loops {
            animation.repeatCount = .infinity
        } else {
            // Play once and hold the last frame (e.g. `unplug`).
            animation.fillMode = .forwards
            animation.isRemovedOnCompletion = false
        }
        layer.add(animation, forKey: "frames")
    }

    private func keyframes(_ frames: [CGImage], fps: Double) -> CAKeyframeAnimation {
        let animation = CAKeyframeAnimation(keyPath: "contents")
        animation.values = frames
        animation.calculationMode = .discrete
        // Discrete mode needs one more key time than values for equal slots.
        animation.keyTimes = (0...frames.count).map { NSNumber(value: Double($0) / Double(frames.count)) }
        animation.duration = Double(frames.count) / fps
        return animation
    }

    /// Plays the skin's `ripple` effect once, centred on `x` (layer points),
    /// kept inside `width`. No-op for skins without one.
    func playRipple(atX x: CGFloat, within width: CGFloat) {
        guard let clip = pack.manifest.actions?["ripple"] else { return }
        let frames = self.frames(for: "ripple", clip: clip)
        guard !frames.isEmpty else { return }
        let play = ripple.begin()
        rippleLayer.frame.origin.x = min(max((x - pointSize / 2).rounded(), 0), width - pointSize)
        rippleLayer.contents = frames.last

        let animation = keyframes(frames, fps: clip.fps)
        rippleLayer.add(animation, forKey: "ripple")
        ripple.end(after: animation.duration, play: play)
    }

    /// Starts the current clip over (no in-between), e.g. to re-sync its beat.
    private func restartCurrentClip() {
        guard let name = currentClip else { return }
        currentClip = nil
        show(name)
    }

    /// Plays a visit once: frames and position step together, in whole art
    /// pixels, scheduled in Core Animation (no timers while it plays).
    func playVisitor(_ name: String) {
        guard let visit = pack.manifest.visitors?[name] else { return }
        let frames = self.frames(for: "visitor#\(name)", clip: visit.clip)
        guard !frames.isEmpty else { return }
        let artPixel = pointSize / CGFloat(pack.manifest.frameSize)
        let play = walkOn.begin()
        visitorLayer.contents = nil

        let look = keyframes(frames, fps: visit.fps)
        let walk = CAKeyframeAnimation(keyPath: "position.x")
        walk.values = visit.path.map { CGFloat($0) * artPixel + pointSize / 2 }
        walk.calculationMode = .discrete
        walk.keyTimes = look.keyTimes
        walk.duration = look.duration
        for animation in [look, walk] {
            // Hold the last frame and spot until the layer hides (no jump back).
            animation.fillMode = .forwards
            animation.isRemovedOnCompletion = false
        }
        visitorLayer.add(look, forKey: "visit")
        visitorLayer.add(walk, forKey: "walk")
        walkOn.end(after: look.duration, play: play)
    }

    /// Ends any splash, visit or shooting star still playing (Pibbo dived, a
    /// call started, the screen locked).
    func stopEffects() {
        ripple.stop()
        walkOn.stop()
        star.stop()
        aurora.stop()
    }

    /// The pieces of the aurora that have a cell to sit over: without a
    /// meadow the window starts at the flower, so the first piece is dropped.
    private var auroraClips: [Clip] {
        let pieces = pack.manifest.aurora ?? []
        guard pieces.count == 3 else { return [] }
        return hasMeadow ? pieces : (hasGarden ? Array(pieces.dropFirst()) : [])
    }

    /// On a clear winter night (v2.6) a shooting star is sometimes an aurora instead.
    static let auroraChance = 0.35

    /// Plays the skin's shooting star once (no-op for skins without one);
    /// in winter, now and then, the aurora instead.
    func playShootingStar() {
        if season == "winter", !auroraClips.isEmpty, Double.random(in: 0..<1) < Self.auroraChance || Self.forcedAurora {
            playAurora()
            return
        }
        guard let clip = pack.manifest.shootingStar else { return }
        let frames = self.frames(for: "shootingStar", clip: clip)
        guard !frames.isEmpty else { return }
        let play = star.begin()
        starLayer.contents = nil
        let animation = keyframes(frames, fps: clip.fps)
        starLayer.add(animation, forKey: "star")
        star.end(after: animation.duration, play: play)
    }

    /// `--aurora`: every shooting star in winter is an aurora (for trying it out).
    static let forcedAurora = CommandLine.arguments.contains("--aurora")

    /// Plays the aurora once over the whole pool, behind everything.
    func playAurora() {
        let clips = auroraClips
        guard !clips.isEmpty else { return }
        let play = aurora.begin()
        var longest = 0.0
        for (k, piece) in auroraPieces.enumerated() {
            piece.removeAllAnimations()
            piece.contents = nil
            guard k < clips.count else { continue }
            let frames = self.frames(for: "aurora#\(k)#\(hasMeadow)", clip: clips[k])
            guard !frames.isEmpty else { continue }
            let animation = keyframes(frames, fps: clips[k].fps)
            piece.add(animation, forKey: "aurora")
            longest = max(longest, animation.duration)
        }
        aurora.end(after: longest, play: play)
    }

    func pause() {
        guard !isPaused else { return }
        isPaused = true
        for sprite in [layer, gardenLayer, bottleLayer] {
            sprite.timeOffset = sprite.convertTime(CACurrentMediaTime(), from: nil)
            sprite.speed = 0
        }
    }

    func resume() {
        guard isPaused else { return }
        isPaused = false
        for sprite in [layer, gardenLayer, bottleLayer] {
            let pausedAt = sprite.timeOffset
            sprite.speed = 1
            sprite.timeOffset = 0
            sprite.beginTime = 0
            sprite.beginTime = sprite.convertTime(CACurrentMediaTime(), from: nil) - pausedAt
        }
        // The music kept playing while we were paused: catch up with its beat.
        if currentClipHasBeats, beat != nil { restartCurrentClip() }
    }

    private func frames(for name: String, clip: Clip) -> [CGImage] {
        if let cached = frameCache[name] { return cached }
        let frames = pack.frameRects(for: clip).compactMap {
            sheet.cropping(to: CGRect(x: $0.x, y: $0.y, width: $0.width, height: $0.height))
        }
        frameCache[name] = frames
        return frames
    }
}

/// A one-shot effect on its own layer (a splash, a visitor, a shooting star).
/// Each play gets a number: a hide scheduled for an earlier play is ignored,
/// so a quick second play is never cut short, and `stop()` ends it at once
/// (when Pibbo dives, a call starts or the screen locks).
private final class OneShot {
    let layer: CALayer
    private var play = 0

    init(_ layer: CALayer) { self.layer = layer }

    /// Starts a new play on a clean, visible layer; returns its number.
    func begin() -> Int {
        play += 1
        layer.removeAllAnimations()
        layer.isHidden = false
        return play
    }

    /// Hides the layer after `seconds`, unless another play has begun by then.
    func end(after seconds: Double, play number: Int) {
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds) { [weak self] in
            guard let self, self.play == number else { return }
            self.stop()
        }
    }

    func stop() {
        play += 1
        layer.removeAllAnimations()
        layer.isHidden = true
    }
}
