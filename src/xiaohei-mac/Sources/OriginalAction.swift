import Foundation

enum OriginalAction: String, CaseIterable {
    case wiggle = "main-wiggle", roll = "main-roll", wave = "main-wave"
    case run = "main-run", celebrate = "main-celebrate", eat = "main-eat"
    case sneak = "main-sneak-eat", full = "main-full", pillow = "main-pillow"
    case play = "main-play-heixiu", friend = "heixiu", daze = "main-daze", bored = "main-bored"

    var clip: String { "dsh-" + rawValue }

    var title: String {
        switch self {
        case .wiggle: return "挠痒痒 · 趴地扭动"
        case .roll: return "打个滚"
        case .wave: return "打招呼"
        case .run: return "跑一跑"
        case .celebrate: return "庆祝一下"
        case .eat: return "喂鸡腿"
        case .sneak: return "放下零食 · 偷吃"
        case .full: return "吃撑了"
        case .pillow: return "递个软垫"
        case .play: return "和黑咻玩"
        case .friend: return "叫黑咻出来蹦一蹦"
        case .daze: return "发呆"
        case .bored: return "无聊"
        }
    }
}
