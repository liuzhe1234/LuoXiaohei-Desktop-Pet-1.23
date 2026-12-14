import AppKit

// Every intermediate pose is a drawing from the 09 rig. The distance is in
// model space, so changing an expression never stretches the bitmap of a leg.
struct JointLibrary: Decodable {
    let clips:[String:[[Float]]]
    let extra:[[Float]]
    let marks:[[[Double]]]
}

struct CelAddress:Equatable {
    let clip:String
    let index:Int
    var isApproach:Bool {clip.hasPrefix("sniff") || clip.hasPrefix("startle")}
}

struct StageDrawing {
    let cel:CelAddress
    var ink:ShadowImage?
}

struct JointSample {
    let address:CelAddress
    let joints:[Float]
}

struct PoseHandoff {
    let source:StageDrawing,started:Double
    private var shadow:ShadowTurn?
    private var flightEnd:Int?
    private var matched=false
    private var drawnApproach=false
    var duration:Double {drawnApproach ? 0.30 : (shadow==nil ? 0.20 : 0.22)}
    init(from source:StageDrawing,to target:CelAddress,at now:Double,bank:SpriteBank) {
        self.source=source;started=now
        // A drop and its landing share the same contact drawing. If a handoff
        // starts before that point, finish retracting the paws along the
        // authored strip before advancing into the weight-bearing drawings.
        if source.ink==nil,
           (source.cel.clip=="highFall" && target.clip=="highLand") ||
           (source.cel.clip=="fall" && target.clip=="land") {
            flightEnd=bank.index(Pose(clip:source.cel.clip,time:bank.clipDuration(source.cel.clip)))
            return
        }
        let imported=(!source.cel.isApproach && bank.joints(source.cel)==nil) || (!target.isApproach && bank.joints(target)==nil)
        // Both approach tracks have a drawn return to the seated pose.
        // A moving forepaw can exceed the thumbnail threshold even when
        // the entire path exists. Never black out a face for that case.
        if source.ink==nil && !imported && (source.cel.isApproach || target.isApproach) {
            drawnApproach=true
            return
        }
        // Cursor turns can change direction faster than a transition lasts.
        // Stay on the drawn rig instead of feeding a half-finished composite
        // back into the next direction change.
        func tracking(_ c:CelAddress)->Bool {
            c.clip.hasPrefix("watch_") || c.clip.hasPrefix("circle_")
        }
        if source.ink==nil && !imported && (tracking(source.cel) && tracking(target)) {
            return
        }
        let before=source.ink.map {bank.thumbnail($0.bitmap)} ?? bank.thumbnail(source.cel)
        let last=bank.thumbnail(target)
        let delta=Self.difference(before,last)
        var needsTurn=source.ink != nil || imported
        if !needsTurn {
            var previous=before
            // Check every pose change on the way, using cached miniature
            // drawings. An interrupt can request a joint combination that the
            // authored library does not contain.
            for i in 1...24 {
                let next=bank.thumbnail(jointFrame(to:target,phase:Double(i)/24,bank:bank).cel)
                if Self.difference(previous,next)>min(11,max(4,delta*0.55)) {needsTurn=true;break}
                previous=next
            }
        }
        if needsTurn {
            matched=delta<15 && !imported && source.ink==nil
            shadow=ShadowTurn(source.ink ?? ShadowImage(bank.frame(source.cel).bitmap))
        }
    }
    func frame(to target:CelAddress,at now:Double,bank:SpriteBank)->StageDrawing {
        let t=min(1,max(0,(now-started)/duration))
        if t<=0 {return source}
        if t>=1 {return StageDrawing(cel:target)}
        if let end=flightEnd {
            let remaining=end-source.cel.index
            let progress=1-(1-t)*(1-t)
            let offset=Int((Double(remaining+target.index)*progress).rounded())
            let cel=offset<=remaining
                ? CelAddress(clip:source.cel.clip,index:source.cel.index+offset)
                : CelAddress(clip:target.clip,index:offset-remaining)
            return StageDrawing(cel:cel)
        }
        if let shadow {
            return StageDrawing(cel:t<0.5 ? source.cel:target,ink:shadow.sample(bank.frame(target).bitmap,t,matched:matched))
        }
        return jointFrame(to:target,phase:t,bank:bank)
    }
    private static func difference(_ a:[UInt8],_ b:[UInt8])->Double {
        var sum=0
        for i in a.indices {sum+=abs(Int(a[i])-Int(b[i]))}
        return Double(sum)/Double(a.count)
    }
    private func jointFrame(to target:CelAddress,phase t:Double,bank:SpriteBank)->StageDrawing {
        func ease(_ value:Double)->Double {value*value*(3-2*value)}
        let neutral=CelAddress(clip:"lick",index:0)
        if source.cel.isApproach || target.isApproach {
            let leaving=t<0.5, ref=leaving ? source.cel:target
            let amount=Float(leaving ? 1-ease(2*t):ease(2*t-1))
            if ref.isApproach {
                let travel=Float(leaving ? 1-2*t:2*t-1)
                return StageDrawing(cel:bank.approachCel(ref,0.75*travel+0.25*amount))
            }
            if amount>0.93 {return StageDrawing(cel:ref)}
            if amount<0.07 {return StageDrawing(cel:neutral)}
            if let vector=bank.joints(ref) {
                return StageDrawing(cel:bank.closest(vector.map {$0*amount},from:ref,to:neutral))
            }
        }
        guard let a=bank.joints(source.cel),let b=bank.joints(target) else {return StageDrawing(cel:target)}
        let u=Float(ease(t))
        if u<0.07 {return source}
        if u>0.93 {return StageDrawing(cel:target)}
        let desired=zip(a,b).map {$0+($1-$0)*u}
        return StageDrawing(cel:bank.closest(desired,from:source.cel,to:target))
    }
}
