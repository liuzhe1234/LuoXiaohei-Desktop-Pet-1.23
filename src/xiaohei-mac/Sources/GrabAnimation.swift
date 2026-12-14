import Foundation

struct GrabSample {
    let cel: CelAddress
    let bottom: Double
    let heightFraction: Double
    let label: String
}

struct GrabAnimation {
    private struct HeldFrame: Decodable {
        let i, recoverStart: Int
        let label: String
        let bottom: Double
        let recoverBottoms: [Double]
    }

    private struct HoldSheet: Decodable {
        let size, columns, cellHeight, loopStart, loopEnd, recoverSteps: Int
        let fps: Double
        let frames: [HeldFrame]
    }

    private struct FallFrame: Decodable {
        let i: Int
        let t, h: Double
        let label: String
    }

    private struct FallClip: Decodable {
        let duration, contact: Double
        let frames: [FallFrame]
    }

    private struct FallSheets: Decodable {
        let size, columns: Int
        let footBaseline: Double?
        let clips: [String: FallClip]
    }

    private let sheet: HoldSheet
    private let fallColumns: Int
    private let highFall, lowFall: FallClip
    let baseline, tallestBottom: Double

    init(folder: URL) throws {
        let decoder = JSONDecoder()
        let held = try decoder.decode(HoldSheet.self, from: Data(contentsOf: folder.appendingPathComponent("hold.json")))
        let falls = try decoder.decode(FallSheets.self, from: Data(contentsOf: folder.appendingPathComponent("motion.json")))
        guard held.size == falls.size, held.size > 0, held.cellHeight >= held.size, held.fps > 0,
              held.columns > 0, falls.columns > 0, held.recoverSteps > 0,
              held.loopStart >= 0, held.loopEnd >= held.loopStart, held.loopEnd < held.frames.count,
              let high = falls.clips["high"], let low = falls.clips["low"] else {
            throw CocoaError(.fileReadCorruptFile)
        }
        for (i, frame) in held.frames.enumerated() {
            guard frame.i == i, frame.recoverStart >= 0, frame.recoverStart % held.recoverSteps == 0,
                  frame.recoverBottoms.count == held.recoverSteps,
                  ([frame.bottom] + frame.recoverBottoms).allSatisfy({ (0...Double(held.cellHeight)).contains($0) }) else {
                throw CocoaError(.fileReadCorruptFile)
            }
        }
        for clip in [high, low] {
            guard clip.frames.first?.t == 0, clip.frames.last?.t == clip.duration, clip.contact > 0, clip.contact < clip.duration,
                  let contact = clip.frames.first(where: { $0.h == 0 }), abs(contact.t - clip.contact) < 0.00002 else {
                throw CocoaError(.fileReadCorruptFile)
            }
            for (i, frame) in clip.frames.enumerated() {
                guard frame.i == i, (0...1).contains(frame.h), i == 0 || clip.frames[i-1].t < frame.t else {
                    throw CocoaError(.fileReadCorruptFile)
                }
            }
        }
        sheet = held
        highFall = high
        lowFall = low
        fallColumns = falls.columns
        baseline = falls.footBaseline ?? 224
        // Reserve the tail's path before releasing close to a surface. A
        // recovery drawing can extend lower than its matching struggle pose.
        let lead = Double(held.recoverSteps + 1) / Self.recoveryFPS
        let earliestContact = lead + min(low.contact, high.contact)
        var clearance = held.frames.map { $0.bottom - (falls.footBaseline ?? 224) }.max()!
        for pose in held.frames {
            for (step, bottom) in pose.recoverBottoms.enumerated() {
                let t = Double(step + 2) / Self.recoveryFPS
                let remaining = Self.heightFraction(at:t,contact:earliestContact)
                clearance = max(clearance, (bottom - baseline) / remaining)
            }
        }
        tallestBottom = baseline + clearance
    }

    func hold(at seconds: Double) -> GrabSample {
        let beat = Int(floor(max(0, seconds) * sheet.fps + 0.000001))
        let span = sheet.loopEnd - sheet.loopStart + 1
        let index = beat <= sheet.loopEnd ? beat : sheet.loopStart + (beat - sheet.loopStart) % span
        let frame = sheet.frames[index]
        return GrabSample(cel: CelAddress(clip: "grabHold", index: index), bottom: frame.bottom,
                          heightFraction: 1, label: frame.label)
    }

    // Each recovery exposure lasts one desktop paint. The source hold uses
    // its own 25 fps clock, and both painted fall clips have independent times.
    private static let recoveryFPS = 30.0
    private func lead(_ heldIndex: Int?) -> Double {
        heldIndex == nil ? 0 : Double(sheet.recoverSteps + 1) / Self.recoveryFPS
    }

    private static func heightFraction(at t: Double, contact: Double) -> Double {
        let progress = min(1, max(0, t / contact))
        return 1 - progress * progress
    }

    func duration(from heldIndex: Int?, high: Bool) -> Double {
        lead(heldIndex) + (high ? highFall : lowFall).duration
    }

    func contactTime(from heldIndex: Int?, high: Bool) -> Double {
        lead(heldIndex) + (high ? highFall : lowFall).contact
    }

    func release(from heldIndex: Int?, high: Bool, at seconds: Double) -> GrabSample {
        let t = max(0, seconds)
        let fall = high ? highFall : lowFall
        let leadTime = lead(heldIndex)
        // Begin accelerating on release and maintain the same velocity across
        // the last recovery drawing and the first spread drawing.
        let height = Self.heightFraction(at:t,contact:leadTime + fall.contact)
        if let heldIndex, t + 0.000001 < leadTime {
            let held = sheet.frames[heldIndex]
            let beat = min(sheet.recoverSteps, Int(floor((t + 0.000001) * Self.recoveryFPS)))
            let cel = beat == 0 ? CelAddress(clip:"grabHold",index:heldIndex)
                                : CelAddress(clip:"grabRecover",index:held.recoverStart + beat - 1)
            return GrabSample(cel:cel,bottom:beat == 0 ? held.bottom : held.recoverBottoms[beat-1],
                              heightFraction:height,label:"松手收爪")
        }
        let elapsed = t - leadTime
        let index = fall.frames.lastIndex(where: { $0.t <= elapsed + 0.000001 }) ?? 0
        let frame = fall.frames[index]
        return GrabSample(cel:CelAddress(clip:high ? "grabHigh" : "grabLow",index:frame.i),
                          bottom:baseline,heightFraction:height,label:frame.label)
    }

    // CoreGraphics crops from the top-left, just as the artist's sheet is numbered.
    func region(_ address: CelAddress) -> (sheet: String, rect: CGRect)? {
        let name: String
        let index: Int, columns: Int, height: Int
        switch address.clip {
        case "grabHold":
            name = "hold"; index = address.index; columns = sheet.columns; height = sheet.cellHeight
        case "grabRecover":
            name = "recover-\(address.index / sheet.recoverSteps)"
            index = address.index % sheet.recoverSteps; columns = sheet.recoverSteps; height = sheet.cellHeight
        case "grabHigh", "grabLow":
            name = address.clip == "grabHigh" ? "high" : "low"
            index = address.index; columns = fallColumns; height = sheet.size
        default:
            return nil
        }
        return ("Grab/" + name, CGRect(x: index % columns * sheet.size, y: index / columns * height,
                                       width: sheet.size, height: height))
    }
}
