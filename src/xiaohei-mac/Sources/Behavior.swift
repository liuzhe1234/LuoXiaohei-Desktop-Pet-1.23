import Foundation

enum Mood: String, CaseIterable {
    case yawn, wash, listen, original, sit, lick, sleep, heixiu, stretch, sniff, startle, watch, blink, rub, chin
    case paw, tail, tilt, shield, turn, peek, wake, lifted, brace, inspect
    case hide, found, chaseHei, gaze, circle, pounce, walk, jump, fall, land, highLand, five
}

enum Zone { case head, nose, chin, paw, tail, friend, body, air, darkEar, greenEar, flank }

struct Pose: Equatable {
    var clip: String
    var time: Double = 0
    var loops = false
    var fromSeated = 0.0
}

final class Behavior {
    private(set) var mood: Mood = .sit
    private(set) var started: Double = 0
    private(set) var ends: Double = .infinity
    private var resume: (Mood, Double, Double)?
    private var previousTap = -100.0, tapCount = 0
    private var batting = false
    var look = "right"
    private static let idleActions: [(Mood, Double)] = [
        (.yawn,2.9),(.wash,2.5),(.listen,2.25),(.lick,4),(.stretch,4),(.heixiu,6),(.sleep,10)
    ]
    private var idleBag: [(Mood, Double)] = []
    private var lastIdle: Mood?
    private var nextIdle = 5.0
    private var previousPoint: CGPoint?
    private var previousTime = 0.0
    private var gazeSince: Double?
    private var snout=XHSnout()
    private(set) var noseStep=0
    func cancelSniff() {
        snout.waiting=0; noseStep=0; gazeSince=nil
    }
    private var faceSeen = -100.0
    private var previousAngle: Double?, arc = 0.0
    private var brush=XHBrush()
    private var strokes = 0.0
    private var lastStroke = -100.0
    private var strokeChin = false
    private var previousFace = false
    private var nextGesture = 0.0
    private let bank: SpriteBank
    private var approachClip="sniff"
    private var returningToLick:Double?
    private var routine:XHRoutine
    private static let scheduled:[OriginalAction] = [.eat,.sneak,.full,.pillow,.bored,.daze]
    func notice(at now:Double) { xhNotice(&routine,now) }
    private var original = OriginalAction.wave
    init(now: Double, bank: SpriteBank) {
        routine=xhRoutineStart(now);self.bank=bank; started=now; nextIdle=now+5
    }

    func play(_ action: OriginalAction, at now: Double) {
        original=action
        tapCount=0; previousTap = -100; strokes=0; arc=0; previousAngle=nil; gazeSince=nil
        let cycle=bank.duration(action)
        let repeats=max(1,ceil(3.0/cycle))
        enter(.original,at:now,for:repeats*cycle)
    }

    func enter(_ new: Mood, at now: Double, for seconds: Double, keep: Bool = false) {
        if new != .sniff {cancelSniff()}
        routine.playing=0
        returningToLick=nil
        if keep && mood == .lick {
            resume = (.lick, now-started, max(0.4, ends-now))
        } else if !keep { resume = nil }
        if new == .sniff || new == .startle {approachClip=new.rawValue}
        batting = new == .paw && mood == .paw && now < ends
        mood = new; started = now; ends = now + seconds
        nextIdle = ends.isFinite ? ends + 3.5 : now + 5
    }

    // Tests can run the normal idle bag without depending on the host clock.
    func update(_ now: Double, localHour:Int? = nil) {
        if let hour=localHour, xhWindow(&routine,Int32(hour),now) != 0 {
            enter(.sit,at:now,for:.infinity)
        }
        if now >= ends {
            if let saved = resume {
                let approached=mood == .sniff || mood == .startle
                resume = nil; enter(saved.0, at: now-saved.1, for: saved.1+saved.2)
                if approached {returningToLick=now}
                return
            }
            switch mood {
            case .rub: play(.wiggle,at:now); return
            case .five: play(.celebrate,at:now); return
            case .chaseHei: play(.play,at:now); return
            default: break
            }
            if mood == .peek { enter(.sleep, at: now, for: 9); return }
            enter(.sit, at: now, for: .infinity)
            nextIdle=now+Double.random(in:6...10)
        }
        if mood == .sit, localHour != nil {
            let choice=xhIdleChoice(&routine,now)
            if choice != 0 {
                play(Self.scheduled[Int(choice)-1],at:now)
                if choice==4 {ends=now+12*bank.duration(.pillow)}
                xhScheduled(&routine,choice,now,ends)
                return
            }
        }
        if mood == .sit && now >= nextIdle {
            if idleBag.isEmpty {
                idleBag=Self.idleActions.shuffled()
                if lastIdle == nil {
                    // Let a new launch introduce the yawn before shuffling subsequent actions.
                    let first=idleBag.firstIndex(where:{$0.0 == .yawn})!
                    idleBag.swapAt(first,idleBag.count-1)
                } else if idleBag.last?.0 == lastIdle {
                    idleBag.swapAt(0,idleBag.count-1)
                }
            }
            let action=idleBag.removeLast()
            lastIdle=action.0
            enter(action.0,at:now,for:action.1)
        }
    }

    func touch(_ zone: Zone, at now: Double) {
        guard zone != .air else {return}
        notice(at:now)
        if mood == .original {
            switch original {
            case .friend: play(.play,at:now)
            case .play: play(.friend,at:now)
            case .wiggle: play(.roll,at:now)
            case .roll: play(.run,at:now)
            case .run: play(.wiggle,at:now)
            default: play(.wave,at:now)
            }
            return
        }
        if zone == .friend && mood == .heixiu { enter(.chaseHei,at:now,for:2.8); return }
        if mood == .stretch && zone == .paw { enter(.five,at:now,for:1.2); return }
        if mood == .sleep { enter(.peek,at:now,for:1.8); return }
        if mood == .peek { enter(.wake,at:now,for:1.7); return }
        switch zone {
        case .darkEar: play(.wave,at:now); return
        case .greenEar: play(.friend,at:now); return
        case .nose: play(.wave,at:now); return
        case .flank: play(.wiggle,at:now); return
        default: break
        }
        if zone == .paw || zone == .tail || zone == .chin {
            tapCount=0; previousTap = -100
        } else {
            tapCount = now-previousTap < 1.05 ? tapCount+1 : 1; previousTap=now
        }
        if tapCount >= 2 {
            if mood != .shield || now>=ends { enter(.shield,at:now,for:1.0,keep:true) }
            return
        }
        switch zone {
        case .head,.nose: enter(.blink,at:now,for:0.95,keep:true)
        case .chin: enter(.chin,at:now,for:1.5,keep:true)
        case .paw: enter(.paw,at:now,for:1.3,keep:true)
        case .tail: enter(.tail,at:now,for:1.45,keep:true)
        default: enter(.tilt,at:now,for:1.05,keep:true)
        }
    }

    func resetPointer() {
        previousPoint=nil; previousAngle=nil; arc=0; strokes=0; cancelSniff()
        faceSeen = -100; previousFace=false; lastStroke = -100
    }

    // A point in the source GIF coordinate system; y grows downward.
    func pointer(_ point: CGPoint, zone: Zone, at now: Double) {
        let onFace=zone == .head || zone == .chin || zone == .nose
        defer { previousPoint=point; previousTime=now; previousFace=onFace }
        guard let old=previousPoint else {
            // Keep the approach side when the very next sample lands at the center.
            _ = xhSnoutVisit(&snout,point.x,point.y,0,now,0)
            return
        }
        let dist=hypot(point.x-old.x,point.y-old.y)
        if dist>0.5 && zone != .air {
            notice(at:now)
            nextIdle=max(nextIdle,now+1)
            if routine.playing != 0 {enter(.sit,at:now,for:.infinity)}
        }
        let dt=max(0.012,min(0.3,now-previousTime))
        let speed=dist/dt
        let passive=[Mood.sit,.watch,.listen,.wash,.lick,.yawn].contains(mood)
        let muzzle=xhAtSnout(point.x,point.y) != 0
        let nose=xhSnoutVisit(&snout,point.x,point.y,speed,now,
            zone != .air && (passive || mood == .sniff) ? 1:0)
        if nose != 0 {
            notice(at:now)
            noseStep=Int(nose)
            if mood != .sniff {
                let clip=nose<0 ? "sniff_left":"sniff"
                enter(.sniff,at:now,for:bank.clipDuration(clip),keep:true)
                approachClip=clip
                arc=0; previousAngle=nil; strokes=0; gazeSince=nil
                nextGesture=ends
            }
            return
        }
        if noseStep != 0 && xhNearMuzzle(point.x,point.y)==0 {noseStep=0}
        let dx=point.x-102, dy=point.y-126
        let radius=hypot(dx,dy)
        let oldX=old.x-102,oldY=old.y-126
        if hypot(oldX,oldY)>=110 && dist>0 && now-previousTime<=0.30 &&
            now>=nextGesture && passive && !muzzle {
            // A fast cursor can enter and leave the zone between two display ticks.
            let fraction=min(1,max(0,-(oldX*(point.x-old.x)+oldY*(point.y-old.y))/(dist*dist)))
            if hypot(oldX+fraction*(point.x-old.x),oldY+fraction*(point.y-old.y))<110 {
                let reaction:Mood = speed>620 ? .startle:.sniff
                let clip=reaction.rawValue+(oldX<0 ? "_left":"")
                enter(reaction,at:now,for:bank.clipDuration(clip),keep:true)
                approachClip=clip
                arc=0;previousAngle=nil;strokes=0;gazeSince=nil
                nextGesture=ends
                return
            }
        }
        if xhOrbitRadius(radius) != 0 && dist>0.8 {
            let angle=atan2(dy,dx)
            if let a=previousAngle {
                let delta=atan2(sin(angle-a),cos(angle-a))
                if abs(delta)<1.7 {
                    if delta*arc<0 && abs(delta)>0.12 { arc=0 }
                    arc += delta
                }
            }
            previousAngle=angle
        } else if radius>184 || radius<70 { arc=0; previousAngle=nil }
        // A deliberate stroke can interrupt an approach after the initial
        // flinch. A nose crossing is part of the cheek path, but a tap or
        // dwell remains independent. Never count the travel into the face.
        let approach=mood == .sniff || mood == .startle
        let canStroke=approach || [.sit,.yawn,.wash,.listen,.lick,.watch,.gaze].contains(mood)
        let chin=zone == .chin
        if !canStroke || !onFace || !previousFace || now-previousTime>0.18 ||
           (strokes>0 && (strokeChin != chin || now-lastStroke>0.24)) || speed>=430 {
            strokes=0
        }
        if canStroke && onFace && previousFace && now-previousTime<=0.18 &&
            speed>5 && speed<430 && dist>0.5 && (!approach || now-started>=0.13) {
            strokeChin=chin
            let deliberate=xhBrushSegment(&brush,strokes,old.x,old.y,point.x,point.y,chin ? 1:0) != 0
            strokes+=dist;lastStroke=now
            if deliberate && strokes>40 && abs(arc)<1.6*Double.pi && (approach || now>=nextGesture) {
                let saved=resume
                enter(chin ? .chin:.rub,at:now,for:chin ? 1.5:1.3,keep:true)
                if approach {resume=saved}
                strokes=0;arc=0;previousAngle=nil;gazeSince=nil;nextGesture=ends
                return
            }
        }
        if mood == .sniff || mood == .startle {
            if abs(arc)>=1.8*Double.pi && dist>0.8 {
                enter(.circle,at:now,for:1.0);nextGesture=now+0.65
            }
            return
        }
        guard [.sit,.yawn,.wash,.listen,.lick,.watch,.circle,.hide,.rub,.chin,.gaze].contains(mood) else {
            gazeSince=nil; strokes=0; return
        }
        if abs(arc) >= 5.6 * Double.pi {
            enter(.pounce,at:now,for:1.2); arc=0; return
        }
        if abs(arc)>0.55 && abs(arc)<1.8*Double.pi && dist>0.8 && mood == .sit {
            enter(.watch,at:now,for:0.85,keep:true)
        }
        if abs(arc) >= 1.8 * Double.pi && dist>0.8 && now>=nextGesture {
            enter(.circle,at:now,for:1.0); nextGesture=now+0.65
        }
        if dist>0.9 && radius>=70 && radius<175 { look = abs(dx)>abs(dy) ? (dx<0 ? "left":"right") : (dy<0 ? "up":"down") }
        if mood == .hide && point.y<195 && (point.x<95 || point.x>146) && dist>1.5 {
            enter(.found,at:now,for:1.0);return
        }
        if point.y>223 && point.y<332 && abs(dx)<120 && now-faceSeen<1.9 && mood != .hide {
            enter(.hide,at:now,for:2.4);faceSeen = -100;return
        }
        if zone == .nose || zone == .head || zone == .chin { faceSeen=now }
        if zone == .nose && xhEyeBridge(point.x,point.y) != 0 && speed<40 {
            if gazeSince==nil { gazeSince=now }
            if now-(gazeSince ?? now)>1.35 && mood != .gaze {
                enter(.gaze,at:now,for:2.7);gazeSince=now+3;return
            }
        } else { gazeSince=nil }

    }

    func pose(at now: Double) -> Pose {
        let t=max(0,now-started)
        switch mood {
        case .sniff,.startle: return Pose(clip:approachClip,time:t)
        case .original: return Pose(clip:original.clip,time:t,loops:true)
        case .paw where batting: return Pose(clip:"bat",time:t)
        case .sit: return Pose(clip:"still")
        case .lick:
            guard let returned=returningToLick else {return Pose(clip:"lick",time:t,loops:true)}
            let phase=min(1,max(0,(now-returned)/0.20))
            return Pose(clip:"lick",time:t,loops:true,fromSeated:1-phase*phase*(3-2*phase))
        case .heixiu,.walk,.sleep: return Pose(clip:mood.rawValue,time:t,loops:true)
        case .circle,.watch: return Pose(clip:mood.rawValue+"_"+look,time:t)
        case .highLand where t>=0.42: return Pose(clip:"lick",time:t-0.42,loops:true)
        default: return Pose(clip:mood.rawValue,time:t)
        }
    }
}
