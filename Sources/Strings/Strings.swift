/// Every user-visible string in Tidepool lives here (CLAUDE.md Section 6):
/// short, a little otter-flavoured, with an emoji. No string literals for the
/// user anywhere else in the code. Every character must exist in the pixel
/// font (Tools/generate_sprites.py); a test checks this.
public enum Strings {
    public enum Menu {
        public static let music = "Music Time? 🎧"
        public static let stopMusic = "Tunes off 🐚"
        public static let tide = "Tide sounds 🌊"
        public static let tideOff = "Hush now 🫧"
        public static let games = "Game time 🎮"
        public static let garden = "Garden 🌷"
        public static let workMode = "Dive time 🫧"
        public static let quit = "Swim away 👋"
    }

    public enum Bubble {
        public static let musicInvitation = "Music Time? 🎧"
        public static let goodbye = "Swim ya later 👋"
        public static let napTime = "Kelp nap zzz"
        public static let brb = "Brb, diving 🫧"
        public static let snowCocoa = "Snow! Cocoa? ❄️"
        public static let wish = "Made a wish ✨"
        public static let gg = "GG! ✨"
        /// A click on Pibbo during a call: he peeks up and whispers.
        public static let shh = "Shh, quiet time 🫧"
        /// The end of a little tune on the toy keyboard (Paws on Keys).
        public static let taDa = "Ta-da! ♪"
        public static let oohLaLa = "Ooh la la 🌹"
        public static let soSmooth = "So smooth ✨"
    }

    /// The little games (`Game time 🎮`). Titles by `GameCatalog` id.
    public enum Games {
        public static let titles: [String: String] = [
            "shellCatch": "Shell Catch 🐚",
            "bubblePop": "Bubble Pop 🫧",
            "kelpHop": "Kelp Hop 🌿", "pebbleStack": "Pebble Stack 🪨",
            "garden": "Pibbo's garden 🌷",
        ]
        public static let clickToPlay = "Click to play 🎮"
        public static let escToClose = "Esc to close 👋"
        public static let paused = "Paused 🫧"
        public static let newBest = "New best! ✨"
        public static let timeUp = "Time's up! 🐚"
        /// Kelp Hop's how-to line.
        public static let hopHint = "Hop over the kelp 🌿"
        public static let stackHint = "Stack the pebbles 🪨"
        public static func timeLeft(_ seconds: Int) -> String { "\(seconds)s" }
        public static func score(_ value: Int) -> String { "Score \(value)" }
        public static func best(_ value: Int) -> String { "Best \(value)" }
    }

    /// Pibbo's garden (v2.3).
    public enum Garden {
        public static let hint = "Tap a plot 🌷"
        public static let pickSeed = "Pick a seed 🌷"
        public static let splash = "Splash! 🫧"
        public static let planted = "Planted! 🌷"
        public static let forThePool = "For the pool 🌷"
        /// The frog in the pond, when you tap it (v2.5).
        public static let ribbit = "Ribbit! 🐸"
        /// Each flower's name, shown in the seed picker over its packet. A new
        /// kind needs one here (a test checks).
        public static let flowerNames: [String: String] = [
            "tulip": "Tulip 🌷", "daisy": "Daisy 🌷", "sunflower": "Sunflower 🌷",
            "lavender": "Lavender 🌷", "poppy": "Poppy 🌷", "bluebell": "Bluebell 🌷",
            "rose": "Rose 🌹", "daffodil": "Daffodil 🌷", "snowdrop": "Snowdrop ❄️",
            "cosmos": "Cosmos 🌸", "marigold": "Marigold 🌷", "forgetmenot": "Forget-me-not 🌷",
        ]
        static let all = [hint, pickSeed, splash, planted, forThePool, ribbit] + flowerNames.values.sorted()
    }

    /// When Pibbo notices you (v1.4).
    public enum Greetings {
        public static let hello = "Hi, I'm Pibbo 🦦"
        public static let morning = "Good morning 🐚"
        public static let morningSunny = "Morning! Sunny ☀️"
        public static let morningCloudy = "Morning! Cozy ☁️"
        public static let morningRainy = "Morning! Rainy 🌧️"
        public static let morningSnow = "Morning! Snow ❄️"
        public static let saturday = "Lazy Saturday? 🐚"
        public static let sunday = "Lazy Sunday? 🐚"
        public static let welcomeBack = "Welcome back 🐚"
        public static let nightOwl = "Night owl? 🌙"
        public static let spring = "Spring's here 🌸"
        public static let summer = "Summer's here ☀️"
        public static let autumn = "Autumn's here 🍂"
        public static let winter = "Winter's here ❄️"
        public static let firstSnow = "First snow! ❄️"
        public static let hundredDays = "100 days together 🐚"
        public static let oneYear = "A year together 🐚"
        public static func years(_ n: Int) -> String { "\(n) years together 🐚" }
        static let all = [hello, morning, morningSunny, morningCloudy, morningRainy, morningSnow, saturday, sunday, welcomeBack, nightOwl,
                          spring, summer, autumn, winter, firstSnow, hundredDays, oneYear, years(1_234_567_890)]
    }

    /// Notes found in a message in a bottle; one is picked at random.
    public static let bottleNotes: [String] = [
        "The sea says hi 🌊",
        "Float on, friend 🫧",
        "Tea break? ☕",
        "Someone far away waves 👋",
        "Found a nice shell 🐚",
        "Tides come, tides go 🌊",
        "Hum a little tune ♪",
        "No rush today 🫧",
        "The kelp says hello 🐚",
        "Stretch your paws 👋",
        "It's snowing somewhere ❄️",
        "You float nicely 🫧",
        "Rest is good too ☕",
        "A wave, just for you 🌊",
        "Keep it slow 🐚",
        "Listen to the water ♪",
        "Cocoa later? ☕",
        "Hello from the deep 🫧",
    ]

    /// Dream bubbles: what Pibbo dreams of, by memory token. Icons only (a
    /// dream has no words), each after a thought bubble.
    public static let dreams: [String: String] = [
        "crab": "💭 🦀", "seagull": "💭 🐦", "fish": "💭 🐟", "friend": "💭 🦦",
        "turtle": "💭 🐢", "jelly": "💭 🪼", "ducks": "💭 🦆",
        "penguin": "💭 🐧", "puffin": "💭 🐦", "octopus": "💭 🐙", "whale": "💭 🐋",
        "bottle": "💭 🍾", "star": "💭 ✨", "music": "💭 🎧",
        "shell": "💭 🐚", "flower": "💭 🌷", "bubbles": "💭 🫧",
    ]
    /// What he dreams of before he has seen anything.
    public static let everydayDreams = ["shell", "flower", "bubbles"]

    /// The note for Brain's `pick` (0..<1).
    public static func bottleNote(pick: Double) -> String {
        let index = Int(pick * Double(bottleNotes.count))
        return bottleNotes[min(max(index, 0), bottleNotes.count - 1)]
    }

    /// Everything above that is drawn in pixel text.
    public static let allPixelText: [String] = [
        Menu.music, Menu.stopMusic, Menu.tide, Menu.tideOff, Menu.games, Menu.garden, Menu.workMode, Menu.quit,
        Games.clickToPlay, Games.escToClose, Games.hopHint, Games.stackHint, Games.paused, Games.newBest, Games.timeUp, Games.timeLeft(60), Games.score(1_234_567_890), Games.best(1_234_567_890),
        Bubble.musicInvitation, Bubble.goodbye, Bubble.napTime, Bubble.brb, Bubble.snowCocoa, Bubble.wish, Bubble.gg, Bubble.shh, Bubble.taDa, Bubble.oohLaLa, Bubble.soSmooth,
    ] + bottleNotes + dreams.values.sorted() + Games.titles.values.sorted() + Greetings.all + Garden.all

    public enum Errors {
        /// Shown in the log only (the app has no error UI).
        public static let skinFailedToLoad = "pibbo couldn't find his skin :("
    }
}
