import Foundation
import World

/// Tidepool's behavior state machine (CLAUDE.md Section 5).
///
/// Pure and deterministic: it never reads the clock or calls system APIs.
/// Platform code feeds it `BrainEvent`s with the current time, reads `output`,
/// and keeps one timer for `nextDeadline`, delivering `.timerFired` when it
/// fires. Randomness is injected so tests can control it.
///
/// Visual priority, highest first: work mode (`submerged`) > music > sleep
/// (user away) > presence (hidden / peek / chill / random appearance).
/// Suspension (fullscreen, lock, sleep) hides everything on top of that.
public struct Brain {
    /// Source id of the built-in radio (`musicChanged(source:)`).
    public static let builtInSource = "built-in"

    public private(set) var output: BrainOutput

    private let config: BrainConfig
    private let random: (ClosedRange<Double>) -> Double

    /// Pibbo's own visibility cycle when nothing overrides it.
    private enum Presence: Equatable {
        case hidden
        case peek(until: Date)
        case chill(hideAt: Date)
        /// Random appearance; `nil` action shows `chill`.
        case appearance(action: String?, until: Date)

        var isChill: Bool { if case .chill = self { return true } else { return false } }
    }

    private var presence: Presence
    private var lastInteraction: Date
    private var hovering = false
    private var workMode = false
    /// A camera or microphone is in use (a call, most likely): Pibbo stays
    /// under water like in work mode, without the user asking.
    private var inCall = false
    /// During a call, a click brings him up for a moment: until when.
    private var callPeekUntil: Date?
    /// A game window is open: Pibbo plays along (`game`) and stays put.
    private var inGame = false
    /// The garden window is open: he's over there (quiet, out of the pool).
    private var inGarden = false
    /// Work mode, a call or a game: no surfacing, no bubbles, no visitors.
    private var isQuiet: Bool { workMode || inCall || inGame || inGarden }
    private var suspendReasons: Set<SuspendReason> = []
    private var playingSources: Set<String> = []
    private var pendingStops: [String: Date] = [:]
    private var isUserAway = false
    private var timeOfDay: TimeOfDay = .day
    private var availableActions: [String] = []
    private var nextAppearance: Date?

    /// A small action played while Pibbo is out (`chill`).
    private var chillAction: (name: String, until: Date)?
    private var nextChillAction: Date?

    private var builtInMusicAvailable = false
    private var bubble: (kind: Bubble, until: Date)?
    private var lastInvitation: Date?

    /// Sources fading out right now; they stop at their `pendingStops` time.
    private var fadingSources: Set<String> = []
    /// Headphones-off clip after music stops.
    private var unplugUntil: Date?
    /// "theme - track" bubble while the built-in radio plays.
    private var nowPlayingUntil: Date?

    /// A short reaction to the user (backfloat after a rub, look at a splash).
    private var reaction: (name: String, until: Date)?
    /// The cursor is resting on Pibbo and he holds its "paw".
    private var holdingPaw = false

    /// When the next message in a bottle drifts in. The platform saves it, so
    /// the wait carries over across launches.
    public private(set) var nextBottle: Date
    /// While a bottle floats beside Pibbo: when it drifts off unopened.
    private var bottleUntil: Date?

    private var visitors: [String] = []
    private var visitDurations: [String: TimeInterval] = [:]
    /// Who is visiting during the current appearance.
    private var visitor: String?

    /// What the playing radio theme lets him play with, and when he picks it up next.
    /// Moves while listening (v2.2): the playing theme's own, the general
    /// ones, and which end with a finale bubble.
    private var themedMoves: [String] = []
    private var generalMoves: [String] = []
    private var finaleMoves: Set<String> = []
    private var nextToy: Date?
    /// When the `GG! ✨` of the current game shows.
    private var ggAt: Date?

    /// Next dream bubble while Pibbo sleeps (nil while awake).
    private var nextDream: Date?

    private var isClearNight = false
    /// Next shooting star (only scheduled on clear nights).
    private var nextStar: Date?
    /// Just after a star fell: until when a click on Pibbo is a wish.
    private var wishUntil: Date?

    /// Starts in the launch flow: `peek` for a few seconds, then `chill`.
    /// `nextBottle`: a saved arrival time; nil schedules a fresh one.
    public init(config: BrainConfig = BrainConfig(), now: Date, nextBottle: Date? = nil,
                random: @escaping (ClosedRange<Double>) -> Double = { Double.random(in: $0) }) {
        self.config = config
        self.random = random
        self.nextBottle = nextBottle ?? now.addingTimeInterval(random(config.bottleInterval))
        presence = .peek(until: now.addingTimeInterval(config.launchPeek))
        lastInteraction = now
        output = BrainOutput(visual: .state(.peek), isSuspended: false, isWorkMode: false, bubble: nil)
        refreshOutput()
    }

    /// When the platform should deliver `.timerFired`; `nil` means no timer.
    /// Always `nil` while suspended, so nothing runs in the background.
    public var nextDeadline: Date? {
        guard suspendReasons.isEmpty else { return nil }
        var candidates = Array(pendingStops.values)
        if let bubble { candidates.append(bubble.until) }
        if let unplugUntil { candidates.append(unplugUntil) }
        if let reaction { candidates.append(reaction.until) }
        if let nowPlayingUntil, nowPlayingUntil != .distantFuture { candidates.append(nowPlayingUntil) }
        if let bottleUntil { candidates.append(bottleUntil) } else if !isQuiet { candidates.append(nextBottle) }
        if let wishUntil { candidates.append(wishUntil) }
        if let callPeekUntil { candidates.append(callPeekUntil) }
        if let nextDream, isUserAway, !isQuiet { candidates.append(nextDream) }
        if let nextToy, isListening, !isQuiet { candidates.append(nextToy) }
        if let ggAt { candidates.append(ggAt) }
        if let nextStar, !workMode { candidates.append(nextStar) }
        switch presence {
        case .hidden:
            if let nextAppearance, !isQuiet { candidates.append(nextAppearance) }
        case .peek(let until), .appearance(_, let until):
            candidates.append(until)
        case .chill(let hideAt):
            candidates.append(hideAt)
            if let chillAction { candidates.append(chillAction.until) } else if let nextChillAction { candidates.append(nextChillAction) }
        }
        return candidates.min()
    }

    public mutating func handle(_ event: BrainEvent, at now: Date) {
        if suspendReasons.isEmpty { advance(to: now) }

        switch event {
        case .hoverBegan:
            guard !isQuiet else { break }
            hovering = true
            if isBuiltInPlaying { nowPlayingUntil = .distantFuture }
            isUserAway = false
            lastInteraction = now
            switch presence {
            case .hidden:
                if chance(config.helloChance) {
                    // Now and then he comes up waving (v2.5).
                    setPresence(.chill(hideAt: now.addingTimeInterval(config.hideAfterNoInteraction)), at: now)
                    reaction = ("hello", now.addingTimeInterval(config.helloDuration))
                } else {
                    setPresence(.peek(until: now.addingTimeInterval(config.hoverPeek)), at: now)
                }
            case .peek: break
            case .chill, .appearance: setPresence(.chill(hideAt: now.addingTimeInterval(config.hideAfterNoInteraction)), at: now)
            }

        case .hoverEnded:
            guard hovering else { break }
            hovering = false
            if nowPlayingUntil == .distantFuture { nowPlayingUntil = now.addingTimeInterval(config.nowPlayingAfterHover) }
            lastInteraction = now
            if presence.isChill {
                setPresence(.chill(hideAt: now.addingTimeInterval(config.hideAfterNoInteraction)), at: now)
            }

        case .musicMovesChanged(let themed, let general, let finales):
            themedMoves = themed
            generalMoves = general
            finaleMoves = finales
            if themed.isEmpty && general.isEmpty {
                nextToy = nil
            } else if nextToy == nil || !themed.isEmpty {  // a new theme: its first move comes fresh
                nextToy = now.addingTimeInterval(random(config.toyInterval))
            }

        case .splashCombo:
            guard !isQuiet else { break }
            interact(at: now)
            holdingPaw = false
            reaction = ("flip", now.addingTimeInterval(config.flipDuration))

        case .rainbowAppeared:
            guard case .hidden = presence, canAppearOnHisOwn else { break }
            setPresence(.appearance(action: "admire", until: now.addingTimeInterval(config.admireDuration)), at: now)

        case .visitorsChanged(let names, let durations):
            visitors = names.filter { durations[$0] != nil }
            visitDurations = durations

        case .callChanged(let active):
            guard active != inCall else { break }
            inCall = active
            callPeekUntil = nil
            if bubble?.kind == .shh { bubble = nil }
            if active {
                hovering = false
                holdingPaw = false
                reaction = nil
                bubble = nil
                setPresence(.hidden, at: now)
            } else {
                becomeHidden(at: now)  // resurface quietly: back to hidden, no popping up
            }

        case .gameChanged(let open):
            guard open != inGame else { break }
            inGame = open
            hovering = false
            holdingPaw = false
            reaction = nil
            bubble = nil
            if open {
                setPresence(.hidden, at: now)
            } else if suspendReasons.isEmpty && !workMode && !inCall {
                interact(at: now)  // just played together: he stays out a while
            } else {
                setPresence(.hidden, at: now)
            }

        case .gardenChanged(let open, let picked):
            guard open != inGarden else { break }
            inGarden = open
            hovering = false
            holdingPaw = false
            reaction = nil
            bubble = nil
            if open {
                setPresence(.hidden, at: now)
            } else if suspendReasons.isEmpty && !workMode && !inCall {
                interact(at: now)
                if picked { reaction = ("water", now.addingTimeInterval(config.tendDuration)) }  // tends the new flower
            } else {
                setPresence(.hidden, at: now)
            }

        case .peekedDuringCall:
            guard inCall, !workMode, suspendReasons.isEmpty else { break }
            let until = now.addingTimeInterval(config.callPeekDuration)
            callPeekUntil = until
            bubble = (.shh, until)

        case .greeted(let greeting):
            guard !isQuiet, suspendReasons.isEmpty, !isUserAway else { break }
            lastInteraction = now
            let until = now.addingTimeInterval(config.greetingDuration)
            bubble = (.greeting(greeting), until)
            switch presence {
            case .hidden, .peek, .appearance:
                setPresence(.appearance(action: greeting.action, until: until), at: now)
            case .chill:
                if let action = greeting.action { reaction = (action, until) }
            }

        case .clicked:
            workMode = false
            isUserAway = false
            bubble = nil  // the menu takes the bubble's place
            lastInteraction = now
            setPresence(.chill(hideAt: now.addingTimeInterval(config.hideAfterNoInteraction)), at: now)

        case .workModeEntered:
            workMode = true
            hovering = false
            bubble = nil
            setPresence(.hidden, at: now)
            nextAppearance = nil

        case .userIdle(let seconds):
            let threshold = timeOfDay == .night ? config.idleBeforeSleepAtNight : config.idleBeforeSleep
            let wasAway = isUserAway
            isUserAway = seconds >= threshold
            if isUserAway && !wasAway {
                nextDream = now.addingTimeInterval(random(config.dreamInterval))
            }
            if !isUserAway { nextDream = nil }
            if wasAway && !isUserAway {
                // Wake up quietly: back to hidden rather than popping up.
                becomeHidden(at: now)
            }

        case .musicChanged(let source, let playing):
            if playing {
                if playingSources.isEmpty, !(themedMoves.isEmpty && generalMoves.isEmpty) {
                    nextToy = now.addingTimeInterval(random(config.toyInterval))  // the music just began
                }
                playingSources.insert(source)
                pendingStops[source] = nil
                fadingSources.remove(source)
                unplugUntil = nil
                bubble = nil
            } else if playingSources.contains(source), !fadingSources.contains(source) {
                pendingStops[source] = now.addingTimeInterval(config.musicStopDebounce)
            }

        case .musicFadingOut(let source, let duration):
            guard playingSources.contains(source) else { break }
            fadingSources.insert(source)
            pendingStops[source] = now.addingTimeInterval(duration)
            if source == Self.builtInSource { nowPlayingUntil = nil }

        case .builtInTrackStarted:
            nowPlayingUntil = hovering ? .distantFuture : now.addingTimeInterval(config.nowPlayingDuration)

        case .rubbed:
            guard !isQuiet else { break }
            interact(at: now)
            holdingPaw = false
            reaction = (pick(config.rubReactions) ?? "backfloat", now.addingTimeInterval(config.backfloatDuration))

        case .holdBegan:
            guard !isQuiet else { break }
            interact(at: now)
            holdingPaw = true

        case .holdEnded:
            holdingPaw = false

        case .splashed:
            // Only reachable while the flower (and so Pibbo) is showing.
            guard !isQuiet else { break }
            interact(at: now)
            if chance(config.splashBackChance) {
                reaction = ("splashback", now.addingTimeInterval(config.splashBackDuration))  // v2.5
            } else {
                reaction = ("look", now.addingTimeInterval(config.lookDuration))
            }

        case .suspended(let reason):
            callPeekUntil = nil
            if suspendReasons.isEmpty {
                hovering = false
                bubble = nil
                unplugUntil = nil
                nowPlayingUntil = nil
                reaction = nil
                holdingPaw = false
                setPresence(.hidden, at: now)
                nextAppearance = nil
            }
            suspendReasons.insert(reason)

        case .resumed(let reason):
            guard suspendReasons.remove(reason) != nil, suspendReasons.isEmpty else { break }
            advance(to: now)  // settle music stops that came due while suspended
            becomeHidden(at: now)

        case .timeOfDayChanged(let newValue):
            timeOfDay = newValue

        case .availableActionsChanged(let actions):
            availableActions = actions

        case .builtInMusicAvailable(let available):
            builtInMusicAvailable = available

        case .bottleClicked:
            guard bottleUntil != nil, !isQuiet else { break }
            bottleUntil = nil
            nextBottle = now.addingTimeInterval(random(config.bottleInterval))
            interact(at: now)
            holdingPaw = false
            reaction = ("note", now.addingTimeInterval(config.noteDuration))
            bubble = (.note(pick: random(0...0.999_999)), now.addingTimeInterval(config.noteDuration))

        case .clearNightChanged(let clear):
            isClearNight = clear
            if !clear {
                nextStar = nil
            } else if nextStar == nil {
                nextStar = now.addingTimeInterval(random(config.shootingStarInterval))
            }

        case .wished:
            guard wishUntil != nil, !isQuiet else { break }
            wishUntil = nil
            interact(at: now)
            holdingPaw = false
            reaction = ("wish", now.addingTimeInterval(config.wishDuration))
            bubble = (.wish, now.addingTimeInterval(config.wishDuration))

        case .bubbleClicked:
            bubble = nil

        case .timerFired:
            break  // advance(to:) above already did the work
        }

        refreshOutput()
    }

    // MARK: - Private

    /// Any direct play with Pibbo: wakes him, keeps him out, restarts the hide timer.
    private mutating func interact(at now: Date) {
        isUserAway = false
        lastInteraction = now
        setPresence(.chill(hideAt: now.addingTimeInterval(config.hideAfterNoInteraction)), at: now)
    }

    /// Any music on (and not fading out): the moments for listening moves.
    private var isListening: Bool {
        !playingSources.isEmpty && !playingSources.isSubset(of: fadingSources)
    }

    private var isBuiltInPlaying: Bool {
        playingSources.contains(Self.builtInSource) && !fadingSources.contains(Self.builtInSource)
    }

    private var canAppearOnHisOwn: Bool {
        !isQuiet && suspendReasons.isEmpty && playingSources.isEmpty && !isUserAway
    }

    /// Changes presence, starting or clearing the small-action cycle that
    /// runs while Pibbo is out.
    private mutating func setPresence(_ new: Presence, at now: Date) {
        if case .appearance = new {} else { visitor = nil }  // a visit only lasts its appearance
        if new.isChill && !presence.isChill {
            nextChillAction = now.addingTimeInterval(random(config.chillActionInterval))
        } else if !new.isChill {
            chillAction = nil
            nextChillAction = nil
        }
        presence = new
    }

    private mutating func becomeHidden(at now: Date) {
        setPresence(.hidden, at: now)
        if !workMode {
            nextAppearance = now.addingTimeInterval(random(config.randomAppearanceInterval))
        }
    }

    /// Applies every deadline that is due at `now`, in order.
    private mutating func advance(to now: Date) {
        for (source, at) in pendingStops.sorted(by: { $0.value < $1.value }) where at <= now {
            pendingStops[source] = nil
            playingSources.remove(source)
            let faded = fadingSources.remove(source) != nil
            if playingSources.isEmpty && !faded {
                // A plain stop: take the headphones off now. (A fade already showed it.)
                unplugUntil = at.addingTimeInterval(config.unplugDuration)
            }
        }
        if !isBuiltInPlaying { nowPlayingUntil = nil }
        if let until = unplugUntil, until <= now { unplugUntil = nil }
        if let current = reaction, current.until <= now { reaction = nil }
        if let until = nowPlayingUntil, until <= now { nowPlayingUntil = nil }
        if let current = bubble, current.until <= now { bubble = nil }
        if let until = bottleUntil, until <= now {
            // Nobody opened it: it drifts off, and another comes in a few days.
            bottleUntil = nil
            nextBottle = until.addingTimeInterval(random(config.bottleInterval))
        }
        if bottleUntil == nil, nextBottle <= now, !isQuiet {
            bottleUntil = now.addingTimeInterval(config.bottleStay)
        }
        if let until = wishUntil, until <= now { wishUntil = nil }
        if let until = callPeekUntil, until <= now {
            callPeekUntil = nil
            if bubble?.kind == .shh { bubble = nil }
        }
        if let at = ggAt, at <= now {
            ggAt = nil
            if let reaction, finaleMoves.contains(reaction.name) {  // still at it: the finale
                bubble = (.finale(reaction.name), now.addingTimeInterval(config.ggDuration))
            }
        }
        if let due = nextToy, due <= now, isListening, !isQuiet {
            let themed = isBuiltInPlaying ? themedMoves : []  // a theme's moves only with its music
            if reaction == nil, !holdingPaw,
               let move = MusicMoves.pick(themed: themed, general: generalMoves, roll: random(0...0.999_999), index: random(0...0.999_999)) {
                reaction = (move, now.addingTimeInterval(config.toyDuration))
                if finaleMoves.contains(move) { ggAt = now.addingTimeInterval(config.toyDuration - config.ggDuration) }
            }
            nextToy = now.addingTimeInterval(random(config.toyInterval))
        }
        if let due = nextDream, due <= now, isUserAway, !isQuiet {
            if playingSources.isEmpty, bubble == nil {
                bubble = (.dream(pick: random(0...0.999_999)), now.addingTimeInterval(config.dreamDuration))
            }
            nextDream = now.addingTimeInterval(random(config.dreamInterval))
        }
        if let due = nextStar, due <= now, !workMode {
            // Nobody to see it while away: let that one go by unseen.
            if !isUserAway && !inCall && !inGame { wishUntil = now.addingTimeInterval(config.wishWindow) }
            nextStar = isClearNight ? now.addingTimeInterval(random(config.shootingStarInterval)) : nil
        }

        // A few passes cover chains such as peek → chill → hidden after a long gap.
        for _ in 0..<4 {
            switch presence {
            case .peek(let until) where until <= now:
                setPresence(.chill(hideAt: lastInteraction.addingTimeInterval(config.hideAfterNoInteraction)), at: until)
            case .chill(let hideAt) where hideAt <= now:
                if hovering {
                    presence = .chill(hideAt: now.addingTimeInterval(config.hideAfterNoInteraction))
                } else {
                    becomeHidden(at: hideAt)
                }
            case .chill:
                advanceChillAction(to: now)
                return
            case .appearance(_, let until) where until <= now:
                becomeHidden(at: until)
            case .hidden:
                guard let due = nextAppearance, due <= now, !isQuiet else { return }
                let isStale = now.timeIntervalSince(due) > config.actionDuration.upperBound
                if canAppearOnHisOwn && !isStale {
                    appear(at: now)
                } else {
                    nextAppearance = now.addingTimeInterval(random(config.randomAppearanceInterval))
                }
            default:
                return
            }
        }
    }

    private mutating func advanceChillAction(to now: Date) {
        if let action = chillAction {
            guard action.until <= now else { return }
            chillAction = nil
            nextChillAction = now.addingTimeInterval(random(config.chillActionInterval))
        } else if let due = nextChillAction, due <= now {
            if let name = pickAction() {
                chillAction = (name, now.addingTimeInterval(random(config.actionDuration)))
                nextChillAction = nil
            } else {
                nextChillAction = now.addingTimeInterval(random(config.chillActionInterval))
            }
        }
    }

    /// A random appearance: sometimes a visitor drops by, otherwise sometimes
    /// with the music invitation.
    private mutating func appear(at now: Date) {
        if !visitors.isEmpty, random(0...1) < config.visitorChance {
            let index = Int(random(0...Double(visitors.count - 1)).rounded())
            let name = visitors[min(max(index, 0), visitors.count - 1)]
            let length = (visitDurations[name] ?? 0) + config.visitorLinger
            setPresence(.appearance(action: Visitors.reaction(to: name), until: now.addingTimeInterval(length)), at: now)
            visitor = name
            return
        }
        var until = now.addingTimeInterval(random(config.actionDuration))
        if shouldInviteToMusic(at: now) {
            let bubbleUntil = now.addingTimeInterval(config.bubbleDuration)
            bubble = (.musicInvitation, bubbleUntil)
            lastInvitation = now
            until = max(until, bubbleUntil)  // stay out while the bubble is up
        }
        setPresence(.appearance(action: pickAction(), until: until), at: now)
    }

    private func shouldInviteToMusic(at now: Date) -> Bool {
        guard builtInMusicAvailable, playingSources.isEmpty, !isQuiet else { return false }
        if let lastInvitation, now.timeIntervalSince(lastInvitation) < config.musicInvitationCooldown { return false }
        return random(0...1) < config.musicInvitationChance
    }

    private func pickAction() -> String? {
        pick(availableActions)
    }

    /// One of `options` at random (nil if there are none).
    private func pick(_ options: [String]) -> String? {
        guard !options.isEmpty else { return nil }
        let index = Int(random(0...Double(options.count - 1)).rounded())
        return options[min(max(index, 0), options.count - 1)]
    }

    /// True with probability `p`. Counted from the top of the range, so the
    /// tests' "lowest value" randomness never triggers the extras.
    private func chance(_ p: Double) -> Bool {
        p > 0 && random(0...1) >= 1 - p
    }

    private mutating func refreshOutput() {
        let visual: PetVisual
        let allFading = !playingSources.isEmpty && playingSources.isSubset(of: fadingSources)
        if inCall && callPeekUntil != nil && !workMode {
            visual = .state(.peek)  // up for a moment after a click, then back down
        } else if workMode || inCall {
            visual = .submerged
        } else if inGame {
            visual = .action("game")
        } else if inGarden {
            visual = .state(.hidden)  // he's over in the garden
        } else if allFading || unplugUntil != nil {
            visual = .action("unplug")
        } else if holdingPaw {
            visual = .action("holdpaw")
        } else if let reaction {
            visual = .action(reaction.name)
        } else if !playingSources.isEmpty {
            visual = .state(.music)
        } else if isUserAway {
            visual = .state(.sleep)
        } else {
            switch presence {
            case .hidden: visual = .state(.hidden)
            case .peek: visual = .state(.peek)
            case .chill: visual = chillAction.map { .action($0.name) } ?? .state(.chill)
            case .appearance(let action, _): visual = action.map(PetVisual.action) ?? .state(.chill)
            }
        }
        var shown: Bubble?
        if suspendReasons.isEmpty, callPeekUntil != nil, let bubble, bubble.kind == .shh {
            shown = .shh
        } else if suspendReasons.isEmpty && !isQuiet {
            if let bubble, bubble.kind.showsOverMusic {
                shown = bubble.kind
            } else if playingSources.isEmpty, let bubble {
                shown = bubble.kind
            } else if isBuiltInPlaying, nowPlayingUntil != nil {
                shown = .nowPlaying
            }
        }
        output = BrainOutput(visual: visual, isSuspended: !suspendReasons.isEmpty, isWorkMode: workMode, bubble: shown,
                             bottle: bottleUntil != nil && suspendReasons.isEmpty && !isQuiet,
                             shootingStar: wishUntil != nil && suspendReasons.isEmpty && !isQuiet,
                             visitor: isQuiet || !suspendReasons.isEmpty ? nil : visitor)
    }
}
