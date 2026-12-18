import Foundation

/// A stride is two paw placements. Keep the base on the window for the entire
/// sequence so moving, occluding or closing that window still runs the normal scan.
struct Tiptoe {
    let start: Double
    let direction: CGFloat
    let stride: CGFloat
    let invited: Bool
    let fromSniff: Bool
    let reachIndex: Int
    var count: Int
    var traveled: CGFloat = 0

    static let anticipation = 0.4
    static let period = 16.0 / 30
    static let settle = 0.6
    var duration: Double { Self.anticipation + Double(count) * Self.period + Self.settle }
    var clip: String { direction < 0 ? "tipLeft" : "tipRight" }

    static func bounds(screen: CGRect, ledge: CGRect?, scale: CGFloat) -> ClosedRange<CGFloat>? {
        // Both paw centres and the outside of the planted palm stay on the lip.
        let margin = max(14, 46 * scale)
        let lo = max(screen.minX + 106 * scale, (ledge?.minX ?? screen.minX) + margin)
        let hi = min(screen.maxX - 106 * scale, (ledge?.maxX ?? screen.maxX) - margin)
        return lo <= hi ? lo...hi : nil
    }

    init?(x: CGFloat, limits: ClosedRange<CGFloat>, scale: CGFloat, direction: CGFloat,
          invited: Bool, start: Double, steps: Int = 1, fromSniff: Bool = false) {
        let room = direction > 0 ? limits.upperBound - x : x - limits.lowerBound
        guard room > 0.5 else { return nil }
        self.start = start
        self.direction = direction
        self.invited = invited
        self.fromSniff = fromSniff
        let unit = 32 * scale
        let distance = min(room, CGFloat(invited ? 1 : min(2,max(1,steps))) * unit)
        // A long stride cannot be drawn with the normal paw separation.
        count = max(1, min(2, Int(ceil(distance / unit - 0.00001))))
        stride = distance / CGFloat(count)
        reachIndex = min(8, Int((stride / (4 * scale)).rounded()))
    }

    mutating func advance(at time: Double, x: CGFloat, limits: ClosedRange<CGFloat>) -> (CGFloat, CelAddress) {
        let elapsed = max(0, time - start)
        // Advance the window on the same 30 Hz clock as the drawn paws.
        // Fractional timer ticks between two cels must not drag the planted paw.
        let frame = max(0, Int(elapsed * 30 + 0.00001))
        let walkingFrame = max(0, frame - 12)
        let whole = min(count, walkingFrame / 16)
        let local = walkingFrame % 16
        var cel: CelAddress
        var distance = CGFloat(whole) * stride
        if frame < 12 {
            cel = CelAddress(clip:fromSniff ? clip+"Ready":clip, index:frame)
        } else if whole < count {
            let u = CGFloat(local % 8) / 8
            distance += stride * (CGFloat(local / 8) + u * u * (3 - 2 * u)) / 2
            if reachIndex == 8 {
                cel = CelAddress(clip:clip, index:12 + local)
            } else {
                cel = CelAddress(clip:clip + String(reachIndex / 4), index:(reachIndex % 4) * 16 + local)
            }
        } else {
            cel = CelAddress(clip:clip, index:28 + min(17, walkingFrame - count * 16))
        }
        let delta = max(0, distance - traveled)
        traveled = distance
        let room = direction > 0 ? limits.upperBound - x : x - limits.lowerBound
        if room < delta - 0.001 {
            // A new foreground window has cut the visible ledge short.
            count = whole
            cel = CelAddress(clip:clip, index:28)
        }
        return (x + direction * min(max(0, room), delta), cel)
    }

    mutating func finishStride(at t: Double) {
        let begun = Int(ceil((t - start - Self.anticipation) / Self.period))
        count = min(count, max(1, begun))
    }
}

/// Only a real cursor visit can invite a step. The pet moving underneath a
/// parked pointer, a window translation, or one long hover cannot repeat it.
struct SideVisit {
    private var previous: CGPoint?
    private var side: CGFloat?
    private var since = 0.0
    private var consumed = false
    private(set) var restingHere = false
    private(set) var lastMotion = -Double.infinity

    mutating func cancel() { side = nil; consumed = true }
    mutating func accept() { cancel(); restingHere = true }

    mutating func observe(mouse: CGPoint, base: CGPoint, scale: CGFloat, time: Double) -> CGFloat? {
        let moved = previous.map { hypot(mouse.x - $0.x, mouse.y - $0.y) >= 0.5 } ?? false
        previous = mouse
        if moved { lastMotion = time }
        let dx = (mouse.x - base.x) / scale
        let height = (mouse.y - base.y) / scale
        if abs(dx) > 155 || height < 0 || height > 215 {
            restingHere = false
            if moved { consumed = false }
        }
        guard (70...124).contains(abs(dx)), (25...172).contains(height) else {
            side = nil
            return nil
        }
        let sign: CGFloat = dx < 0 ? -1 : 1
        if moved && side != sign && !consumed {
            side = sign
            since = time
        }
        guard !consumed, side == sign, time - since >= 0.32, time - since < 4 else { return nil }
        return sign
    }
}
