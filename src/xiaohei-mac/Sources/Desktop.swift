import AppKit
import CoreGraphics

struct Ledge {
    let id:CGWindowID
    let rect:CGRect
    let windowX:CGFloat
    init(id:CGWindowID,rect:CGRect,windowX:CGFloat?=nil) {
        self.id=id;self.rect=rect;self.windowX=windowX ?? rect.minX
    }
    var top:CGFloat {rect.maxY}
    func supports(_ x:CGFloat,margin:CGFloat)->Bool {
        x >= rect.minX+margin && x <= rect.maxX-margin
    }
}

private func isDockScreenOverlay(owner:Int32,dockPID:Int32?,layer:Int,frame:CGRect,screens:[CGRect])->Bool {
    owner==dockPID && layer==20 && screens.contains(where:{$0.equalTo(frame)})
}

func visibleLedges() -> [Ledge] {
    let opts:CGWindowListOption = [.optionOnScreenOnly,.excludeDesktopElements]
    guard let rows=CGWindowListCopyWindowInfo(opts,kCGNullWindowID) as? [[String:Any]],
          let main=NSScreen.screens.first else {return []}
    let own=ProcessInfo.processInfo.processIdentifier
    let screens=NSScreen.screens.map(\.frame)
    let dockPID=NSRunningApplication.runningApplications(withBundleIdentifier:"com.apple.dock").first?.processIdentifier
    // WindowServer lists front windows first. Keep their bounds even when
    // the windows themselves are too small or too high to be used as ledges.
    var foreground=[CGRect](), result=[Ledge]()
    for info in rows {
        guard let layer=info[kCGWindowLayer as String] as? Int, layer>=0,
              let pid=info[kCGWindowOwnerPID as String] as? Int32, pid != own,
              let id=info[kCGWindowNumber as String] as? UInt32,
              let dict=info[kCGWindowBounds as String] as? NSDictionary,
              let rect=CGRect(dictionaryRepresentation:dict),
              (info[kCGWindowAlpha as String] as? Double ?? 1)>0.1 else {continue}
        let frame=CGRect(x:rect.minX,y:main.frame.maxY-rect.maxY,width:rect.width,height:rect.height)
        if isDockScreenOverlay(owner:pid,dockPID:dockPID,layer:layer,frame:frame,screens:screens) {continue}
        defer {foreground.append(frame)}
        guard layer==0,frame.width>=140,frame.height>=55 else {continue}
        // Sample just inside the top border so coincident top edges are resolved by z-order.
        let edgeY=frame.maxY-1
        var spans=[frame.minX...frame.maxX]
        for cover in foreground where cover.minY<=edgeY && edgeY<cover.maxY {
            spans=spans.flatMap { span -> [ClosedRange<CGFloat>] in
                if cover.maxX<=span.lowerBound || cover.minX>=span.upperBound {return [span]}
                var exposed=[ClosedRange<CGFloat>]()
                if cover.minX>span.lowerBound {exposed.append(span.lowerBound...cover.minX)}
                if cover.maxX<span.upperBound {exposed.append(cover.maxX...span.upperBound)}
                return exposed
            }
            if spans.isEmpty {break}
        }
        for span in spans {
            let strip=CGRect(x:span.lowerBound,y:frame.minY,width:span.upperBound-span.lowerBound,height:frame.height)
            result.append(Ledge(id:id,rect:strip,windowX:frame.minX))
        }
    }
    return result
}

struct Trip {
    let from:CGPoint
    var to:CGPoint
    let start:Double, duration:Double, arc:CGFloat
    let landing:Mood, target:CGWindowID?, fall:Bool
    var heldIndex:Int? = nil
    func point(_ now:Double)->(CGPoint,Bool) {
        let t=min(1,max(0,(now-start)/duration))
        let f=t*t*(3-2*t)
        return (CGPoint(x:from.x+(to.x-from.x)*f,y:from.y+(to.y-from.y)*f+4*arc*t*(1-t)),t>=1)
    }
}

final class Companion:NSObject,NSApplicationDelegate {
    let behavior:Behavior
    let panel:PetPanel, view:PetView, menu=NSMenu()
    var status:NSStatusItem!
    private lazy var updates=PetUpdates(defaults:defaults)
    private var scale=0.64
    private var timer:Timer?, globalClick:Any?, localClick:Any?
    private var ledges=[Ledge](), support:Ledge?, nextScan=0.0
    private var base=CGPoint.zero, trip:Trip?
    private var down:CGPoint?, startBase=CGPoint.zero, pressedZone=Zone.air
    private var dragging=false, previousClick:(Double,CGPoint)?
    private var pressedAt=0.0, displayLift=0.0
    private var lowersPawBeforeHold=false
    private let holdDelay=0.20
    var isPlayingGrab:Bool {dragging || trip?.fall==true}
    private var lastFastMove:Double?
    private let defaults: UserDefaults
    private var launchProof:URL?
    private var hidden=false, guide:NSWindow?
    private var nextWander=Double.infinity
    private var steps:Tiptoe?
    private var visit=SideVisit()
    private var wasNearby=false
    private func quietPause() -> Double {
        xhPause(updates.pause ?? 9, Double.random(in:0...1))
    }
    private var wanderRight=false
    private var monitorObserver:NSObjectProtocol?
    var now:Double {ProcessInfo.processInfo.systemUptime}
    private var screen:NSScreen {NSScreen.screens.first(where:{$0.frame.contains(base)}) ?? NSScreen.main ?? NSScreen.screens[0]}

    init(bank:SpriteBank, defaults:UserDefaults = .standard) {
        behavior=Behavior(now:ProcessInfo.processInfo.systemUptime,bank:bank)
        self.defaults=defaults
        view=PetView(bank:bank)
        panel=PetPanel(contentRect:.zero,styleMask:[.borderless,.nonactivatingPanel],backing:.buffered,defer:false)
        super.init()
        view.host=self;panel.contentView=view
        panel.backgroundColor = .clear;panel.isOpaque=false;panel.hasShadow=false
        panel.level = .floating;panel.hidesOnDeactivate=false;panel.isReleasedWhenClosed=false
        panel.collectionBehavior=[.canJoinAllSpaces,.fullScreenAuxiliary,.stationary,.ignoresCycle]
        panel.isMovableByWindowBackground=false;panel.ignoresMouseEvents=true
        panel.animationBehavior = .none
    }

    func applicationDidFinishLaunching(_ notification:Notification) {
        guard !NSScreen.screens.isEmpty else {NSApp.terminate(nil);return}
        makeMenu()
        let stored=defaults.double(forKey:"petScale")
        if (0.4...1.1).contains(stored) {scale=stored}
        placeInitial()
        if !CommandLine.arguments.contains("--launch-check") {
            updates.restart={ [weak self] in
                guard let self else{return}
                self.defaults.set(NSStringFromPoint(self.base),forKey:"resumePoint")
                self.defaults.synchronize();NSApp.terminate(nil)
            }
            if let saved=defaults.string(forKey:"resumePoint"){
                defaults.removeObject(forKey:"resumePoint")
                let pt=NSPointFromString(saved),box=screenFor(pt).visibleFrame
                if let edge=ledges.first(where:{abs($0.top-pt.y)<2 && $0.supports(pt.x,margin:14)}){support=edge;base=pt}
                else if box.contains(pt){support=nil;base=CGPoint(x:pt.x,y:box.minY)}
                layout()
            }
            updates.start()
            if let i=CommandLine.arguments.firstIndex(of:"--updated"),i+1<CommandLine.arguments.count{
                let file=URL(fileURLWithPath:CommandLine.arguments[i+1])
                if file.lastPathComponent=="ready" && file.deletingLastPathComponent().lastPathComponent.hasPrefix(".xh-stage-"){
                    DispatchQueue.main.asyncAfter(deadline:.now()+1){try? Data("ok".utf8).write(to:file,options:.withoutOverwriting)}
                }
            }
        }
        panel.orderFrontRegardless()
        // Mouse clicks only. No keyboard monitor or accessibility tap.
        globalClick=NSEvent.addGlobalMonitorForEvents(matching:.leftMouseDown){[weak self] _ in self?.ledgeClick(NSEvent.mouseLocation)}
        localClick=NSEvent.addLocalMonitorForEvents(matching:.leftMouseDown){[weak self] e in
            if e.window !== self?.panel {self?.ledgeClick(NSEvent.mouseLocation)}
            return e
        }
        monitorObserver=NotificationCenter.default.addObserver(forName:NSApplication.didChangeScreenParametersNotification,object:nil,queue:.main){[weak self] _ in self?.placeInitial()}
        let clock=Timer(timeInterval:1.0/30,repeats:true){[weak self] _ in self?.tick()}
        clock.tolerance=0.005;RunLoop.main.add(clock,forMode:.common);timer=clock
        tick()
        if let i=CommandLine.arguments.firstIndex(of:"--launch-check"), i+1<CommandLine.arguments.count {
            let dir=URL(fileURLWithPath:CommandLine.arguments[i+1])
            Timer.scheduledTimer(withTimeInterval:3.2,repeats:false){[weak self] _ in
                guard let self else {return}
                let rows=CGWindowListCopyWindowInfo([.optionOnScreenOnly,.excludeDesktopElements],kCGNullWindowID) as? [[String:Any]] ?? []
                let visible=rows.contains{($0[kCGWindowNumber as String] as? Int)==self.panel.windowNumber}
                if self.panel.isVisible && visible && self.timer?.isValid==true && self.status.button != nil {
                    self.launchProof=dir.appendingPathComponent("launch.txt")
                }
                if let idx=self.menu.items.firstIndex(where:{$0.action == #selector(self.quit)}) {self.menu.performActionForItem(at:idx)}
            }
        }
    }
    func applicationWillTerminate(_ notification:Notification) {
        if let launchProof { try? "LaunchServices 正常打开；3.2 秒后浮窗仍在 WindowServer 列表中、菜单栏及计时器可用；菜单退出触发 applicationWillTerminate。".write(to:launchProof,atomically:true,encoding:.utf8) }
        timer?.invalidate()
        if let m=globalClick {NSEvent.removeMonitor(m)}
        if let m=localClick {NSEvent.removeMonitor(m)}
        if let o=monitorObserver {NotificationCenter.default.removeObserver(o)}
    }

    private func clamp(_ x:Double,_ lo:Double,_ hi:Double)->Double {min(max(x,lo),max(lo,hi))}
    private func screenFor(_ p:CGPoint)->NSScreen {
        NSScreen.screens.first(where:{$0.frame.contains(p)}) ?? screen
    }
    private func fits(_ l:Ledge,_ s:NSScreen)->Bool {
        l.top > s.visibleFrame.minY && l.top <= s.visibleFrame.maxY - 192*scale
    }
    private func placeInitial() {
        stopWalking(at:now)
        visit=SideVisit()
        nextWander=now+quietPause()
        wanderRight=false
        wasNearby=false
        let s=screenFor(NSEvent.mouseLocation),v=s.visibleFrame
        ledges=visibleLedges()
        support=nil
        base=CGPoint(x:v.maxX-115*scale,y:v.minY)
        for edge in ledges where fits(edge,s) {
            let lo=max(v.minX+95*scale,edge.rect.minX+14)
            let hi=min(v.maxX-95*scale,edge.rect.maxX-14)
            guard lo<=hi else {continue}
            support=edge;base=CGPoint(x:clamp(edge.rect.maxX-115*scale,lo,hi),y:edge.top)
            break
        }
        if dragging || trip?.fall==true {
            behavior.enter(.sit,at:now,for:.infinity);view.pose=Pose(clip:"still")
        }
        trip=nil;down=nil;dragging=false;displayLift=0;layout()
    }
    private func layout() {
        let height:CGFloat=isPlayingGrab ? 288:252
        let top=base.y+displayLift+224*scale
        let frame=CGRect(x:base.x-120*scale,y:top-height*scale,width:260*scale,height:height*scale)
        if panel.frame != frame {panel.setFrame(frame,display:false)}
        let bounds=CGRect(x:0,y:0,width:260,height:height)
        if view.bounds != bounds {view.bounds=bounds}
    }
    private func local(_ p:CGPoint)->CGPoint {
        let v=CGPoint(x:(p.x-panel.frame.minX)/scale,y:(panel.frame.maxY-p.y)/scale)
        return view.sourcePoint(v)
    }
    func press(_ point:CGPoint) {
        let z=view.hitZone(local(point))
        guard down==nil,z != .air else {return}
        stopWalking(at:now)
        nextWander=now+quietPause()
        visit.cancel()
        behavior.cancelSniff()
        pressedAt=now;behavior.notice(at:pressedAt)
        lowersPawBeforeHold = view.rendered.cel==view.bank.address(Pose(clip:"still"))
        down=point;startBase=base;pressedZone=z;dragging=false
    }
    private func beginHold(at t:Double) {
        guard down != nil,!dragging else {return}
        dragging=true;support=nil;trip=nil;displayLift=0
        behavior.enter(.lifted,at:t,for:.infinity)
        view.beginHoldDrawing()
        showHold(at:t)
    }
    private func showHold(at t:Double) {
        let art=view.bank.grab,elapsed=max(0,t-behavior.started)
        let sample=art.hold(at:elapsed)
        let s=screenFor(base)
        let surface=ledges.filter{fits($0,s) && $0.supports(base.x,margin:14) && $0.top<=base.y+1}
            .map(\.top).max() ?? s.visibleFrame.minY
        let rise=min(1,elapsed/0.16)
        let comfort=max(18,art.tallestBottom-art.baseline)*rise*rise*(3-2*rise)
        let clearance=max(comfort,sample.bottom-art.baseline)*scale
        displayLift=max(0,surface+clearance-base.y)
        layout();view.showDrawing(sample.cel)
    }
    func drag(_ point:CGPoint) {
        guard let origin=down else {return}
        let x=point.x-origin.x,y=point.y-origin.y
        if !dragging && hypot(x,y)>5 {
            beginHold(at:now)
        }
        if dragging {
            let screen=screenFor(point).visibleFrame
            base=CGPoint(x:clamp(startBase.x+x,screen.minX+95*scale,screen.maxX-95*scale),
                         y:clamp(startBase.y+y,screen.minY,screen.maxY-200*scale))
            showHold(at:now)
        }
    }
    func release(_ point:CGPoint) {
        guard let origin=down else {return}
        // Tracking events can be coalesced. Apply the final displacement, but
        // use the last displayed struggle drawing as the first release drawing.
        let t=now
        if !dragging && (hypot(point.x-origin.x,point.y-origin.y)>5 || (t-pressedAt>=holdDelay)) {
            beginHold(at:t)
        }
        if dragging {
            let held=view.paintedHold ?? view.rendered.cel
            if held.clip=="grabHold" {
                let s=screenFor(point).visibleFrame
                base=CGPoint(x:clamp(startBase.x+point.x-origin.x,s.minX+95*scale,s.maxX-95*scale),
                             y:clamp(startBase.y+point.y-origin.y,s.minY,s.maxY-200*scale))
                drop(at:t,releasedAt:point,heldIndex:held.index)
            }
        }
        else {behavior.touch(pressedZone,at:now)}
        down=nil;dragging=false;tick(at:t)
    }

    private func drop(at t:Double,releasedAt hand:CGPoint?=nil,heldIndex:Int?=nil) {
        stopWalking(at:t)
        nextWander=t+quietPause()
        ledges=visibleLedges()
        let s=screenFor(base),floor=s.visibleFrame.minY
        // A head or body grab can put the feet below the intended edge.
        // Assist only the explicit release, never an unsupported cat in free fall.
        if let hand,let ledge=ledges.filter({edge in
            fits(edge,s) && edge.top>base.y+5 && edge.top<=hand.y+10 &&
            edge.supports(hand.x,margin:0) &&
            max(edge.rect.minX+14,s.visibleFrame.minX+95*scale)<=min(edge.rect.maxX-14,s.visibleFrame.maxX-95*scale)
        }).min(by:{abs($0.top-hand.y)<abs($1.top-hand.y)}) {
            let x=clamp(base.x,max(ledge.rect.minX+14,s.visibleFrame.minX+95*scale),
                        min(ledge.rect.maxX-14,s.visibleFrame.maxX-95*scale))
            let end=CGPoint(x:x,y:ledge.top)
            beginRelease(to:end,id:ledge.id,heldIndex:heldIndex,high:false,at:t)
            return
        }
        let target=ledges.filter{fits($0,s) && $0.supports(base.x,margin:14) && $0.top<=base.y+5}.max(by:{$0.top<$1.top})
        let end=CGPoint(x:base.x,y:target?.top ?? floor)
        let distance=max(0,base.y-end.y)
        beginRelease(to:end,id:target?.id,heldIndex:heldIndex,high:distance>85*scale,at:t)
    }

    private func beginRelease(to end:CGPoint,id:CGWindowID?,heldIndex:Int?,high:Bool,at t:Double) {
        var end=end
        if !high {
            let screen=screenFor(end).visibleFrame
            let strip=ledges.first(where:{$0.id==id && $0.supports(end.x,margin:14)})?.rect ?? screen
            end.x=xhMatLandingX(end.x,scale,screen.minX,screen.maxX,strip.minX,strip.maxX)
        }
        let start=CGPoint(x:base.x,y:base.y+displayLift)
        let duration=view.bank.grab.duration(from:heldIndex,high:high)
        trip=Trip(from:start,to:end,start:t,duration:duration,arc:0,landing:high ? .highLand:.land,
                  target:id,fall:true,heldIndex:heldIndex)
        displayLift=0;support=nil
        behavior.enter(.fall,at:t,for:duration+0.2)
    }
    private func beginTrip(_ p:CGPoint,arc:CGFloat,duration:Double,motion:Mood,landing:Mood,id:CGWindowID?,at t:Double) {
        stopWalking(at:t)
        nextWander=t+quietPause()
        visit.cancel()
        trip=Trip(from:base,to:p,start:t,duration:duration,arc:arc,landing:landing,target:id,fall:false)
        support=nil;behavior.enter(motion,at:t,for:duration+0.2)
    }

    func ledgeClick(_ point:CGPoint) {
        guard !hidden,!dragging,down==nil,trip==nil else {return}
        if panel.frame.contains(point) && view.hitZone(local(point)) != .air {return}
        let t=now
        defer {previousClick=(t,point)}
        guard let last=previousClick,t-last.0<=NSEvent.doubleClickInterval,
              hypot(last.1.x-point.x,last.1.y-point.y)<9 else {return}
        let s=screenFor(point),v=s.visibleFrame
        let x=clamp(point.x,v.minX+95*scale,v.maxX-95*scale)
        ledges=visibleLedges()
        let target=ledges.first(where: {fits($0,s) && abs($0.top-point.y)<13 && $0.supports(x,margin:14) && $0.supports(point.x,margin:0)})
        guard target != nil || abs(v.minY-point.y)<16 else {return}
        let p=CGPoint(x:x,y:target?.top ?? v.minY)
        let far=hypot(p.x-base.x,p.y-base.y)>100*scale
        behavior.notice(at:t)
        beginTrip(p,arc:far ? 48*scale:0,duration:far ? 0.65:0.5,motion:far ? .jump:.walk,landing:.land,id:target?.id,at:t)
    }

    private func scan(_ t:Double) {
        ledges=visibleLedges()
        guard !dragging,down==nil else {return}
        if var moving=trip, moving.fall, let id=moving.target {
            // Airborne feet keep their horizontal aim. Once contact has been
            // made, the drawn paw anchors translate with the supporting window.
            let dest=moving.to
            guard let edge=ledges.first(where:{ edge in
                let x=dest.x+(support.map {edge.windowX-$0.windowX} ?? 0)
                return edge.id==id && fits(edge,screenFor(dest)) && edge.supports(x,margin:14)
            }) else {
                support=nil;drop(at:t);return
            }
            if let old=support {moving.to.x+=edge.windowX-old.windowX;support=edge}
            if moving.landing == .land {
                let screen=screenFor(moving.to).visibleFrame
                moving.to.x=xhMatLandingX(moving.to.x,scale,screen.minX,screen.maxX,edge.rect.minX,edge.rect.maxX)
            }
            moving.to.y=edge.top;trip=moving;return
        }
        guard trip==nil,let old=support else {return}
        guard let new=ledges.first(where: { edge in
            let footX=base.x+edge.windowX-old.windowX
            return edge.id==old.id && edge.supports(footX,margin:14) && fits(edge,screenFor(CGPoint(x:footX,y:edge.top)))
        }) else {
            support=nil;drop(at:t);return
        }
        let dx=new.windowX-old.windowX,dy=new.top-old.top
        let s=screenFor(CGPoint(x:new.rect.midX,y:new.top)).visibleFrame
        let lo=max(s.minX+90*scale,new.rect.minX+14),hi=min(s.maxX-90*scale,new.rect.maxX-14)
        let nextX=clamp(base.x+dx,lo,hi)
        if hypot(dx,dy)>22 {lastFastMove=t;behavior.enter(.brace,at:t,for:0.55)}
        if hypot(dx,dy)>0.1 || abs(nextX-base.x)>0.1 {base=CGPoint(x:nextX,y:new.top);layout()}
        if let last=lastFastMove,t-last>0.26 {lastFastMove=nil;behavior.enter(.inspect,at:t,for:0.9)}
        support=new
    }
    private var walkLimits: ClosedRange<CGFloat>? {
        Tiptoe.bounds(screen:screen.visibleFrame,ledge:support?.rect,scale:scale)
    }

    private func stopWalking(at t:Double) {
        guard steps != nil else {return}
        steps=nil
        behavior.resetPointer()
        if behavior.mood == .walk {behavior.enter(.sit,at:t,for:.infinity)}
        // showDrawing bypasses normal pose transitions while feet are in motion.
        // Reset both caches so a still target can never leave a walking cel stuck.
        view.pose=Pose(clip:"still")
        nextWander=t+quietPause()
    }

    private func stroll(at t:Double, mouse:CGPoint) -> Bool {
        var invite=visit.observe(mouse:mouse,base:base,scale:scale,time:t)
        guard trip==nil,down==nil,let limits=walkLimits else {
            stopWalking(at:t)
            return false
        }
        let point=local(mouse)
        let nearby=xhNearby(point.x,point.y) != 0
        if wasNearby && !nearby {nextWander=max(nextWander,t+Double.random(in:4...9))}
        wasNearby=nearby
        if steps==nil {
            let ready=behavior.mood == .sniff && xhSniffReady(t-behavior.started) != 0
            if ready && behavior.noseStep != 0 && xhNearMuzzle(point.x,point.y) != 0 {
                invite=CGFloat(behavior.noseStep)
            }
            guard (ready && invite != nil) || (behavior.mood == .sit && t-behavior.started>=0.12) else {return false}
            let invited=invite != nil
            if invited {
                behavior.notice(at:t)
                visit.accept()
            } else {
                guard t>=nextWander, !visit.restingHere, !nearby else {return false}
                if base.x<=limits.lowerBound+0.5 {wanderRight=true}
                if base.x>=limits.upperBound-0.5 {wanderRight=false}
            }
            let direction=invite ?? (wanderRight ? 1.0 : -1.0)
            guard let path=Tiptoe(x:base.x,limits:limits,scale:scale,direction:direction,
                                 invited:invited,start:t,steps:Int.random(in:0..<4)==0 ? 2:1,fromSniff:ready) else {
                behavior.cancelSniff();nextWander=t+quietPause();return false
            }
            if ready {view.pose=Pose(clip:"still")}
            steps=path
            behavior.enter(.walk,at:t,for:.infinity)
        }
        guard var path=steps else {return false}
        guard behavior.mood == .walk else {stopWalking(at:t);return false}
        if !path.invited && nearby && visit.lastMotion>=path.start {path.finishStride(at:t)}
        let (x,cel)=path.advance(at:t,x:base.x,limits:limits)
        base.x=x
        layout()
        if t>=path.start+path.duration {
            let endpoint=path.direction>0 ? limits.upperBound : limits.lowerBound
            let reached=abs(x-endpoint)<0.5
            stopWalking(at:t)
            if !path.invited {
                if reached {wanderRight=path.direction<0}
                if reached {nextWander+=Double.random(in:8...16)}
            }
            return false
        }
        steps=path
        view.showDrawing(cel)
        trackHit(view.hitZone(local(mouse)))
        return true
    }

    func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows flag:Bool)->Bool {
        hidden=false
        menu.items.first(where:{$0.action == #selector(toggle(_:))})?.title="暂时藏起来"
        placeInitial();panel.orderFrontRegardless();return false
    }
    private func trackHit(_ z:Zone) {
        let ignore=down==nil && z == .air
        if panel.ignoresMouseEvents != ignore { panel.ignoresMouseEvents=ignore }
    }
    func tick() {tick(at:now)}
    private func tick(at t:Double, mouse:CGPoint=NSEvent.mouseLocation, hour:Int = Calendar.autoupdatingCurrent.component(.hour,from:Date())) {
        guard !hidden else {return}
        defer {
            if dragging || trip != nil || down != nil {view.resetEyes()}
            else {view.follow(local(mouse),at:t)}
        }
        if updates.pending != nil && trip==nil && down==nil && steps==nil && !dragging && behavior.mood == .sit && view.activeHandoffDuration==0 {
            updates.activate(bank:view.bank);view.needsDisplay=true
            nextWander=t+quietPause()
        }
        if t>=nextScan {scan(t);nextScan=t+(support != nil || trip?.target != nil ? 0.10:0.55)}
        if down != nil && !dragging && t-pressedAt>=holdDelay {beginHold(at:t)}
        if dragging {showHold(at:t);trackHit(.body);return}
        if down != nil && lowersPawBeforeHold && t-pressedAt>0.08 {
            // The native resting pose licks its raised paw. On a stationary
            // press use the existing hand-drawn lowering poses before pickup.
            let u=min(1,(t-pressedAt-0.08)/(holdDelay-0.08))
            view.showDrawing(CelAddress(clip:"sniff",index:Int((10*u).rounded())))
            trackHit(.body);return
        }
        if let moving=trip {
            let done:Bool
            if moving.fall {
                let sample=view.bank.grab.release(from:moving.heldIndex,high:moving.landing == .highLand,at:t-moving.start)
                let fraction=sample.heightFraction
                base.x=moving.to.x+(moving.from.x-moving.to.x)*fraction
                base.y=moving.to.y+(moving.from.y-moving.to.y)*fraction
                // A release below a window lip approaches from below. For
                // normal falls, keep long tail drawings above the actual ledge.
                displayLift=moving.from.y>=moving.to.y ? max(0,moving.to.y+(sample.bottom-view.bank.grab.baseline)*scale-base.y):0
                done=t>=moving.start+moving.duration
                if sample.heightFraction<=0, let target=moving.target, support==nil {
                    support=ledges.first(where:{$0.id==target && $0.supports(base.x,margin:14)})
                }
                view.showDrawing(sample.cel)
            } else {
                let (p,finished)=moving.point(t);base=p;done=finished
            }
            layout()
            if done {
                trip=nil;base=moving.to;displayLift=0;layout()
                // Falling paws already acquired their ledge on first contact;
                // keep that same anchor when shrinking the panel after rebound.
                // The regular support scan follows any subsequent window change.
                if !moving.fall || support?.id != moving.target {
                    if moving.target != nil {ledges=visibleLedges()}
                    support=ledges.first(where:{$0.id==moving.target && $0.supports(base.x,margin:14) && fits($0,screenFor(base))})
                }
                if let ledge=support {base.y=ledge.top;layout()}
                if moving.fall {
                    let seated=view.rendered.cel
                    view.pose=Pose(clip:"still");view.showDrawing(seated)
                }
                if moving.target != nil && support == nil {drop(at:t);tick(at:t);return}
                else if moving.fall {
                    behavior.enter(.sit,at:t,for:.infinity)
                    trackHit(view.hitZone(local(NSEvent.mouseLocation)));return
                }
                else {behavior.enter(moving.landing,at:t,for:moving.landing == .highLand ? 1.65:0.5)}
            } else if moving.fall {
                trackHit(view.hitZone(local(NSEvent.mouseLocation)));return
            }
        }
        behavior.update(t,localHour:hour)
        if stroll(at:t,mouse:mouse) {return}
        let p=local(mouse),z=view.hitZone(p)
        trackHit(z)
        if down==nil && trip==nil {behavior.pointer(p,zone:z,at:t)}
        view.present(behavior.pose(at:t),at:t)
    }

    private func add(_ title:String,_ selector:Selector,menu target:NSMenu,tag:Int=0) {
        let item=NSMenuItem(title:title,action:selector,keyEquivalent:"");item.target=self;item.tag=tag;target.addItem(item)
    }
    private func makeMenu() {
        status=NSStatusBar.system.statusItem(withLength:NSStatusItem.squareLength)
        status.button?.image=NSImage(systemSymbolName:"pawprint.fill",accessibilityDescription:"罗小黑桌宠")
        status.button?.toolTip="罗小黑桌宠";status.menu=menu
        add("和小黑怎么玩",#selector(showGuide),menu:menu)
        let originals=NSMenu(title:"原版互动")
        for action in OriginalAction.allCases {
            let entry=NSMenuItem(title:action.title,action:#selector(originalAction(_:)),keyEquivalent:"")
            entry.target=self;entry.representedObject=action.rawValue;originals.addItem(entry)
        }
        let originalItem=NSMenuItem(title:originals.title,action:nil,keyEquivalent:"")
        menu.addItem(originalItem);originalItem.submenu=originals
        add("让黑咻出来",#selector(showFriend),menu:menu)
        add("伸个懒腰 · 试试击掌",#selector(stretch),menu:menu)
        add("在附近窗口落脚",#selector(perch),menu:menu)
        let sizes=NSMenu(title:"大小")
        for (tag,title) in [(50,"小"),(64,"标准"),(85,"大")] {add(title,#selector(size(_:)),menu:sizes,tag:tag)}
        let item=NSMenuItem(title:"小黑的大小",action:nil,keyEquivalent:"");menu.addItem(item);item.submenu=sizes
        add("暂时藏起来",#selector(toggle(_:)),menu:menu)
        updates.menu(menu,panel:panel)
        menu.addItem(.separator());add("退出罗小黑",#selector(quit),menu:menu)
    }
    @objc func originalAction(_ sender:NSMenuItem) {
        guard let key=sender.representedObject as? String,let action=OriginalAction(rawValue:key) else {return}
        if hidden {toggle(sender)}
        if trip != nil {placeInitial()}
        behavior.notice(at:now);behavior.play(action,at:now);tick()
    }
    @objc func showFriend(){if !hidden {behavior.notice(at:now);behavior.enter(.heixiu,at:now,for:8)}}
    @objc func stretch(){if !hidden {behavior.notice(at:now);behavior.enter(.stretch,at:now,for:6)}}
    @objc func perch(){placeInitial()}
    @objc func size(_ item:NSMenuItem){scale=Double(item.tag)/100;defaults.set(scale,forKey:"petScale");placeInitial()}
    @objc func toggle(_ item:NSMenuItem){hidden.toggle();item.title=hidden ? "叫小黑回来":"暂时藏起来";if hidden {stopWalking(at:now);if down != nil {placeInitial()};panel.orderOut(nil)} else {panel.orderFrontRegardless();tick()}}
    @objc func quit(){NSApp.terminate(nil)}
    @objc func showGuide() {
        if guide==nil {
            let guideText="""
            待机    小黑会自己打哈欠、抹脸、侧耳听动静，也会舔爪、伸懒腰、玩黑咻和打盹。点它就能接着玩。
            原版点击玩法    在坐姿下直接点以下部位。想接着玩，就在动作结束前再点一下画面里的小黑或黑咻。
            黑耳朵    点画面左上方的黑耳打招呼。
            绿耳朵    点画面右上方的绿耳叫出黑咻；再点它俩中的一个，就会一起玩。
            鼻口    点两眼之间偏下的位置，小黑会挥爪打招呼。
            饭点    每天 12:00–13:00 和 18:00–19:00，闲下来会吃鸡腿、偷吃、吃撑、趴软垫，休息一会再来。
            等你    约 3 分钟没逗它会无聊，约 8 分钟会发呆。之后每隔约 5 分钟轮换一次。
            身体侧面    点前爪和尾巴之间的腰侧，小黑会趴地扭动；再点翻滚，再点奔跑。跑动中再点又会趴下扭动。
            悄悄散步    光标移开后，它偶尔会偷偷挪一两步。再靠近时，它会停下来，眼睛跟着光标转。
            靠你一步    把光标停在脸旁边，等它挪过来。停着只挪一步，移远再靠近可以再逗它。
            嗅一嗅    光标在鼻尖附近停一小会儿，小黑会放下前爪，闭眼探头嗅两下，睁眼后朝你挪一步。快速划过会缩头动耳。
            摸摸头    轻点眨眼，慢慢来回摸会蹭。舔爪时被打断，还会接着舔。
            爪和尾    点前爪会先缩再伸，紧接着再碰，会换两只爪来拍。点尾尖会卷尾回头。
            连续戳    点胸口会歪头，一秒内再点会举爪挡脸。
            打盹    睡着时点一下只睁一只眼，再碰才醒。
            拎起来    在小黑身上按住约 0.2 秒，它就会挣扎。拖动可以换位置，松手时它会先收爪，再落到露出的窗沿或桌面底边。轻点仍是摸它。
            移窗沿    拖动它坐着的普通窗口，快一点，它会扒住边缘。
            躲猫猫    在脸前晃一下，藏到脚下，再从另一边探出来。
            逗黑咻    黑咻出现时点它；也可以用爪印菜单叫它出来。
            对视    光标轻轻停在两眼之间、鼻尖上方约两秒。
            挠下巴    在两眼下方慢慢来回划。
            转圈    围着它的脸连续画三圈，它会伸爪截住你。
            叫过来    在可落脚的窗顶边外侧或桌面底边轻点两下。
            接它落地    让小黑坐在露出的窗沿上。稍稍提起再松手，它会摊成一张猫毯，趴一会儿再抬眼坐好。提起约一只小黑高，它会仰头展爪，落地时低下头。
            击掌    伸懒腰时点伸出的前爪，击掌成功后会高兴得跳起来。菜单里也能叫它伸懒腰。
            """
            let w=NSWindow(contentRect:NSRect(x:0,y:0,width:530,height:455),styleMask:[.titled,.closable,.resizable],backing:.buffered,defer:false)
            w.title="和小黑怎么玩";w.isReleasedWhenClosed=false
            let scroll=NSScrollView(frame:w.contentView!.bounds);scroll.autoresizingMask=[.width,.height];scroll.hasVerticalScroller=true
            let text=NSTextView(frame:scroll.bounds);text.isEditable=false;text.isSelectable=true;text.textContainerInset=NSSize(width:16,height:14)
            let ps=NSMutableParagraphStyle();ps.paragraphSpacing=8
            text.textStorage?.setAttributedString(NSAttributedString(string:guideText,attributes:[.font:NSFont.systemFont(ofSize:14),.foregroundColor:NSColor.labelColor,.paragraphStyle:ps]))
            text.autoresizingMask=[.width];text.isVerticallyResizable=true;text.textContainer?.widthTracksTextView=true
            scroll.documentView=text;w.contentView=scroll;w.center();guide=w
        }
        NSApp.activate(ignoringOtherApps:true);guide?.makeKeyAndOrderFront(nil)
    }
}

extension Companion {
    // Exercise the production window scan and pointer entry points on a real Mac.
    // A short-lived test window from a helper process provides a known foreign ledge.
    func verifyDesktop() throws {
        func check(_ ok:Bool,_ name:String)throws {
            if !ok {throw NSError(domain:"Desktop integration",code:1,userInfo:[NSLocalizedDescriptionKey:name])}
        }
        let v=screen.visibleFrame
        base=CGPoint(x:v.midX,y:v.minY);layout()
        let point=CGPoint(x:panel.frame.minX+110*scale,y:panel.frame.maxY-85*scale)
        press(point);drag(CGPoint(x:point.x+35,y:point.y+100))
        try check(dragging && behavior.mood == .lifted && view.rendered.cel.clip=="grabHold","native press and drag shows struggle")
        release(CGPoint(x:point.x+35,y:point.y+100))
        try check(trip?.heldIndex==view.rendered.cel.index && view.rendered.cel.clip=="grabHold" && behavior.mood == .fall,"native drop begins on the displayed struggle drawing")
        let target=CGPoint(x:v.midX-180,y:v.minY+3)
        trip=nil;ledgeClick(target);ledgeClick(target)
        try check(trip != nil && behavior.mood == .jump,"double-click call across desktop")
        if let raw=ProcessInfo.processInfo.environment["XIAOHEI_TEST_WINDOW"],let n=UInt32(raw) {
            let t=now
            guard let real=visibleLedges().first(where:{$0.id==n}) else {
                throw NSError(domain:"Desktop integration",code:2,userInfo:[NSLocalizedDescriptionKey:"No foreign test window"])
            }
            trip=nil;support=Ledge(id:n,rect:real.rect.offsetBy(dx:-55,dy:-12))
            base=CGPoint(x:real.rect.midX-55,y:real.top-12);layout();scan(t)
            try check(abs(base.y-real.top)<0.1 && abs(base.x-real.rect.midX)<0.1 && behavior.mood == .brace,"moving real window")
            scan(t+0.35);try check(behavior.mood == .inspect,"look down when window settles")
            support=Ledge(id:CGWindowID.max,rect:real.rect);scan(t+0.7)
            try check(behavior.mood == .fall,"missing support falls")
        }
    }
}

extension Companion {
    // Drive the system cursor, then sample the same tick and view used on the desktop.
    func acceptApproach(_ l:Ledger) throws {
        let display=NSScreen.screens[0],v=display.visibleFrame
        let original=NSEvent.mouseLocation
        var lastTarget:CGPoint?
        func moveCursor(_ point:CGPoint) throws {
            let q=CGPoint(x:point.x,y:display.frame.maxY-point.y)
            lastTarget=point
            guard CGWarpMouseCursorPosition(q) == .success else {throw NSError(domain:"桌面光标定位",code:1)}
        }
        defer {
            if let target=lastTarget,hypot(target.x-NSEvent.mouseLocation.x,target.y-NSEvent.mouseLocation.y)<3 {
                try? moveCursor(original)
            }
            panel.orderOut(nil)
        }
        scale=0.5;base=CGPoint(x:v.midX,y:v.midY);layout();panel.orderFrontRegardless()
        nextWander=now+60
        let dir=l.dir.appendingPathComponent("drawings/cursor")
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
        func atX(_ x:Double)->CGPoint {
            CGPoint(x:panel.frame.minX+(10+x)*scale,y:panel.frame.maxY-126*scale)
        }
        for (name,first,last,steps) in [("sniff",280.0,193.0,18),("startle_left",-52.0,228.0,1)] {
            behavior.enter(.sleep,at:now,for:8)
            try moveCursor(atX(first));Thread.sleep(forTimeInterval:0.05);tick()
            behavior.enter(.sit,at:now,for:10);view.pose=Pose(clip:"still");tick()
            var phases=[Double?]()
            var samples=[(Double,Data)](),indexes=Set<Int>(),seen=false,returned=false
            let start=now
            for step in 0..<155 {
                let deadline=start+Double(step)/30
                if deadline>now {Thread.sleep(forTimeInterval:deadline-now)}
                if (1...steps).contains(step) {
                    let target=atX(first+(last-first)*Double(step)/Double(steps))
                    try moveCursor(target)
                    let actual=NSEvent.mouseLocation
                    guard hypot(actual.x-target.x,actual.y-target.y)<3 else {throw NSError(domain:"I01 系统鼠标未到达测试点",code:1)}
                }
                if step>steps,let target=lastTarget,hypot(target.x-NSEvent.mouseLocation.x,target.y-NSEvent.mouseLocation.y)>3 {
                    throw NSError(domain:"I01 实机光标提前离开测试位置",code:1)
                }
                tick()
                if view.pose.clip==name {
                    seen=true;indexes.insert(view.bank.index(view.pose))
                } else if seen {
                    let fromSniff=self.steps?.fromSniff==true && view.rendered.cel.clip.hasSuffix("Ready")
                    try l.require("I01",name=="sniff" ? fromSniff : view.pose.clip=="still","嗅完直接接双爪着地的迈步准备，动耳后正常回坐")
                    returned=true
                }
                guard let bitmap=view.bitmapImageRepForCachingDisplay(in:view.bounds) else {throw NSError(domain:"I01 截帧",code:1)}
                view.cacheDisplay(in:view.bounds,to:bitmap)
                phases.append(view.pose.clip==name ? view.pose.time:nil)
                samples.append((now-start,bitmap.representation(using:.png,properties:[:])!))
                if returned {break}
            }
            try l.require("I01",seen && returned && indexes.count>=20,"小尺寸实机系统鼠标移动触发 "+name+"，连续显示 "+String(indexes.count)+" 个动作帧并衔接下一姿势")
            if name=="sniff" {
                let startX=base.x
                var positions=[Double]()
                for _ in 0..<70 {
                    Thread.sleep(forTimeInterval:1.0/30)
                    if let target=lastTarget,hypot(target.x-NSEvent.mouseLocation.x,target.y-NSEvent.mouseLocation.y)>3 {
                        throw NSError(domain:"I17 实机光标提前离开测试位置",code:1)
                    }
                    tick()
                    positions.append(base.x)
                    guard let bitmap=view.bitmapImageRepForCachingDisplay(in:view.bounds) else {throw NSError(domain:"I17 截帧",code:1)}
                    view.cacheDisplay(in:view.bounds,to:bitmap)
                    phases.append(nil)
                    samples.append((now-start,bitmap.representation(using:.png,properties:[:])!))
                }
                try l.require("I17",abs(base.x-startX-32*scale)<0.1 && self.steps==nil &&
                    zip(positions,positions.dropFirst()).allSatisfy { $0 <= $1+0.001 },
                    "小号真实系统光标停在右脸旁，探头后水平靠近 16 点并停住")
            }
            for (i,sample) in samples.enumerated() {
                try sample.1.write(to:dir.appendingPathComponent(String(format:"%@-%03d.png",name,i)))
            }
            try JSONEncoder().encode(phases).write(to:dir.appendingPathComponent(name+"-phase.json"))
            try JSONEncoder().encode(samples.map{$0.0}).write(to:dir.appendingPathComponent(name+".json"))
        }
    }

    func acceptDesktop(_ l:Ledger) throws {
        let s=NSScreen.main!,visible=s.visibleFrame,t=now
        scale=1;base=CGPoint(x:visible.midX,y:visible.minY+35);layout()
        panel.orderFrontRegardless();defer {panel.orderOut(nil);guide?.close()}
        view.pose=Pose(clip:"still")
        view.resetEyes()
        // Capture only the app's own view; no screenshot of the user's desktop.
        let rep=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:260,pixelsHigh:252,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        rep.size=view.bounds.size
        view.cacheDisplay(in:view.bounds,to:rep)
        try rep.representation(using:.png,properties:[:])!.write(to:l.dir.appendingPathComponent("native-sit.png"))
        func deliverMouse(_ type:NSEvent.EventType,_ screenPoint:CGPoint) {
            let local=panel.convertPoint(fromScreen:screenPoint)
            let e=NSEvent.mouseEvent(with:type,location:local,modifierFlags:[],timestamp:now,windowNumber:panel.windowNumber,context:nil,eventNumber:1,clickCount:1,pressure:1)!
            switch type {
            case .leftMouseDown:view.mouseDown(with:e)
            case .leftMouseUp:view.mouseUp(with:e)
            case .leftMouseDragged:view.mouseDragged(with:e)
            default:break
            }
        }
        func sourceOnScreen(_ x:CGFloat,_ y:CGFloat)->CGPoint {
            CGPoint(x:panel.frame.minX+(x+10)*scale,y:panel.frame.maxY-y*scale)
        }
        let drops=l.dir.appendingPathComponent("drawings/drop")
        try FileManager.default.createDirectory(at:drops,withIntermediateDirectories:true)
        func captureGrab(_ scenario:String,_ elapsed:Double,targetY:CGFloat,records:inout [[String:Any]]) throws {
            let cel=view.rendered.cel,file="\(scenario)-\(records.count).png"
            guard let bitmap=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:260,pixelsHigh:Int(view.bounds.height.rounded()),
                    bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,
                    bytesPerRow:0,bitsPerPixel:0) else {throw NSError(domain:"抓持截帧",code:1)}
            bitmap.size=view.bounds.size
            view.cacheDisplay(in:view.bounds,to:bitmap)
            try bitmap.representation(using:.png,properties:[:])!.write(to:drops.appendingPathComponent(file))
            let displayY=panel.frame.maxY-224*scale
            records.append(["scenario":scenario,"clip":cel.clip,"index":cel.index,"shadow":view.rendered.ink != nil,
                            "file":file,"elapsed":elapsed,"scale":scale,"canvasHeight":view.bounds.height,
                            "baseX":base.x,"baseY":base.y,"displayBaseY":displayY,"targetY":targetY,"height":displayY-targetY,
                            "windowTarget":trip?.target ?? 0,"windowSupport":support?.id ?? 0])
        }
        let nose=sourceOnScreen(100,75),dest=CGPoint(x:nose.x+35,y:nose.y+98)
        deliverMouse(.leftMouseDown,nose);deliverMouse(.leftMouseDragged,dest)
        try l.require("I06",dragging && behavior.mood == .lifted && abs(base.x-visible.midX-35)<0.1 && abs(base.y-visible.minY-133)<0.1,"原生 mouseDown/Dragged 路径使宠物跟随 35×98 点位移")
        let firstHeld=view.rendered.cel
        try l.require("I06",firstHeld.clip=="grabHold" && view.bounds.height==288,"拖动立即显示抓持图集并容纳垂下的长尾")
        deliverMouse(.leftMouseUp,dest);try l.require("I06",down==nil && !dragging && trip?.heldIndex==firstHeld.index && view.rendered.cel==firstHeld,"mouseUp 先保留松手时的实际抓持画格")
        trip=nil;displayLift=0;base=CGPoint(x:visible.midX,y:visible.minY);layout()
        behavior.enter(.sit,at:now,for:20);view.pose=Pose(clip:"still")
        let stationary=sourceOnScreen(100,75)
        deliverMouse(.leftMouseDown,stationary)
        tick(at:pressedAt+holdDelay/2)
        try l.require("I06",!dragging && view.rendered.cel.clip != "grabHold","普通轻点留有独立响应时间")
        Thread.sleep(forTimeInterval:holdDelay+0.015);tick()
        let heldStart=behavior.started
        try l.require("I06",dragging && view.rendered.cel==CelAddress(clip:"grabHold",index:0),"未拖动的真实按住也从坐姿开始挣扎")
        var heldRecords=[[String:Any]](),heldIndices=[Int]()
        for frame in 0...80 {
            let elapsed=Double(frame)/25+0.001
            tick(at:heldStart+elapsed)
            heldIndices.append(view.rendered.cel.index)
            try captureGrab("hold",elapsed,targetY:visible.minY,records:&heldRecords)
        }
        try JSONSerialization.data(withJSONObject:heldRecords).write(to:drops.appendingPathComponent("hold.json"))
        try l.require("I06",heldIndices==Array(0...78)+[8,9],"原生视图连续显示79张抓持画格，下一轮接第8、9格")
        deliverMouse(.leftMouseUp,stationary)
        try l.require("I06",trip?.heldIndex==9 && view.rendered.cel==CelAddress(clip:"grabHold",index:9),"循环中松手从屏幕上最后一格衔接")
        trip=nil;scale=0.64
        let windowID=try String(contentsOf:l.dir.appendingPathComponent("test-window"),encoding:.utf8)
        func moveHelper(_ cmd:String)throws {
            try cmd.write(to:l.dir.appendingPathComponent("command"),atomically:true,encoding:.utf8)
            let deadline=Date().addingTimeInterval(3)
            while Date()<deadline {
                if (try? String(contentsOf:l.dir.appendingPathComponent("ack"),encoding:.utf8))==cmd {Thread.sleep(forTimeInterval:0.08);return}
                Thread.sleep(forTimeInterval:0.03)
            }
            throw NSError(domain:"fixture",code:1,userInfo:[NSLocalizedDescriptionKey:"测试窗口未响应 "+cmd])
        }
        func finishTrip() {
            guard let tr=trip else {return}
            trip=Trip(from:tr.from,to:tr.to,start:now-tr.duration-0.1,duration:tr.duration,arc:tr.arc,landing:tr.landing,target:tr.target,fall:tr.fall,heldIndex:tr.heldIndex)
            tick()
        }
        try moveHelper("show")
        guard let id=UInt32(windowID),let real=visibleLedges().first(where:{$0.id==id}) else {throw NSError(domain:"验收",code:1,userInfo:[NSLocalizedDescriptionKey:"独立测试窗口不可见"])}
        try Companion(bank:view.bank,defaults:defaults).acceptSteps(l,on:real,move:moveHelper)
        try moveHelper("show")
        guard let refreshed=visibleLedges().filter({$0.id==id}).max(by:{$0.rect.width<$1.rect.width}) else {
            throw NSError(domain:"I07 复测前独立窗口不可见",code:1)
        }
        support=refreshed;base=CGPoint(x:refreshed.rect.midX,y:refreshed.top);layout();let before=base
        try moveHelper("slow");scan(t+2)
        try l.require("I07",abs(base.x-before.x-6)<1 && abs(base.y-before.y-2)<1 && behavior.mood != .brace,"独立窗口实际平移 (6,2)，宠物同移")
        try moveHelper("fast");scan(t+3)
        try l.require("I07",abs(base.x-before.x-70)<1 && abs(base.y-before.y-19)<1 && behavior.mood == .brace,"独立窗口再移 (64,17)，宠物同步并扒稳")
        scan(t+3.5);try l.require("I07",behavior.mood == .inspect,"支撑窗口停稳后探头")
        let ledge=support!
        try l.require("M3",
            isDockScreenOverlay(owner:42,dockPID:42,layer:20,frame:s.frame,screens:[s.frame]) &&
            !isDockScreenOverlay(owner:43,dockPID:42,layer:20,frame:s.frame,screens:[s.frame]) &&
            !isDockScreenOverlay(owner:42,dockPID:42,layer:20,frame:ledge.rect,screens:[s.frame]),
            "仅忽略程序坞的整屏 20 层，其他应用的全屏遮挡和实际程序坞区域仍参与计算")
        func dragHeadTo(_ point:CGPoint) {
            trip=nil;support=nil;behavior.enter(.sit,at:now,for:20);view.pose=Pose(clip:"still")
            base=CGPoint(x:ledge.rect.midX,y:visible.minY);layout()
            let head=sourceOnScreen(100,75)
            deliverMouse(.leftMouseDown,head)
            deliverMouse(.leftMouseDragged,CGPoint(x:point.x-6,y:point.y-18))
            deliverMouse(.leftMouseUp,point)
        }
        for point in [CGPoint(x:ledge.rect.midX,y:ledge.top+32),
                      CGPoint(x:ledge.rect.maxX-4,y:ledge.top-4)] {
            dragHeadTo(point)
            try l.require("I14",base.y<ledge.top-5 && trip?.target==id,"抓头在可见窗沿上方或右端附近松手，脚已低于窗沿也能落在上面")
            finishTrip()
            try l.require("I14",support?.id==id && abs(base.y-ledge.top)<1 && ledge.supports(base.x,margin:14),"松手后双脚稳落在露出的窗沿内")
        }
        dragHeadTo(CGPoint(x:ledge.rect.midX,y:ledge.top-65))
        try l.require("I14",trip?.fall==true && trip?.target != id,"在窗内深处松手会自然下落")
        trip=nil
        // Release through the actual mouse event path, and record each native
        // view together with its height above the real supporting window.
        for (h,expected) in [(8.0,Mood.land),(100.0,Mood.highLand)] {
            trip=nil;support=ledge;base=CGPoint(x:ledge.rect.midX,y:ledge.top);layout()
            behavior.enter(.sit,at:now,for:20);view.pose=Pose(clip:"still")
            let head=sourceOnScreen(100,75),hand=CGPoint(x:head.x,y:head.y+h)
            deliverMouse(.leftMouseDown,head);deliverMouse(.leftMouseDragged,hand)
            let heldUntil=now+(expected == .highLand ? 1.53:1.18)
            while now<heldUntil {tick();Thread.sleep(forTimeInterval:1/30)}
            var records=[[String:Any]]()
            try captureGrab(expected.rawValue,-0.001,targetY:ledge.top,records:&records)
            deliverMouse(.leftMouseUp,hand)
            guard let tr=trip else {throw NSError(domain:"fall",code:1)}
            try l.require("I14",tr.fall && tr.target==id && tr.landing==expected && abs(tr.to.y-ledge.top)<1,
                          "距窗沿 \(Int(h)) 点经原生拖放松手，锁定原窗顶")
            try captureGrab(expected.rawValue,0,targetY:ledge.top,records:&records)
            repeat {
                let sampleTime=now
                tick(at:sampleTime)
                try captureGrab(expected.rawValue,sampleTime-tr.start,targetY:ledge.top,records:&records)
                Thread.sleep(forTimeInterval:0.009)
            } while trip != nil && now<tr.start+tr.duration+1
            try JSONSerialization.data(withJSONObject:records).write(to:drops.appendingPathComponent(expected.rawValue+".json"))
            let seated=view.bank.grab.release(from:tr.heldIndex,high:expected == .highLand,at:tr.duration).cel
            let stable=trip==nil && support?.id==id && behavior.mood == .sit && view.pose.clip=="still" && view.rendered.cel==seated && abs(base.y-ledge.top)<1
            if !stable {
                let rows=CGWindowListCopyWindowInfo([.optionOnScreenOnly,.excludeDesktopElements],kCGNullWindowID) as? [[String:Any]] ?? []
                let q=CGPoint(x:ledge.rect.midX,y:NSScreen.screens[0].frame.maxY-ledge.top+1)
                let hits=rows.compactMap { info -> String? in
                    guard let bounds=info[kCGWindowBounds as String] as? NSDictionary,let r=CGRect(dictionaryRepresentation:bounds),r.contains(q) else {return nil}
                    return "\(info[kCGWindowNumber as String] ?? 0)/level\(info[kCGWindowLayer as String] ?? 0)"
                }
                throw NSError(domain:"I14落稳",code:1,userInfo:[NSLocalizedDescriptionKey:"target=\(id),support=\(support?.id ?? 0),trip=\(trip?.target ?? 0),cel=\(view.rendered.cel),point=\(base),edge=\(ledge.top),windows=\(hits)"])
            }
            try l.require("I14",stable,"完整收爪、下落、搭稳后双前爪在窗顶坐定，恢复坐姿互动")
        }
        for (delta,expected) in [(34.0,Mood.walk),(-110.0,Mood.jump)] {
            base=CGPoint(x:ledge.rect.midX,y:ledge.top);layout();previousClick=nil
            let p=CGPoint(x:base.x+delta,y:ledge.top+2)
            // Click the empty ledge (near the pet's feet but outside its silhouette).
            ledgeClick(p);let single=trip==nil
            ledgeClick(p)
            try l.require("I13",single && trip?.target==id && behavior.mood==expected,"单点不召唤，双击距小黑 \(Int(abs(delta))) 点时选择走或跳")
            finishTrip();try l.require("I13",abs(base.x-p.x)<1 && abs(base.y-ledge.top)<1,"到达所点窗沿")
        }
        // A foreground window masks the right half, then the entire supporting ledge.
        try moveHelper("coverHalf")
        let left=ledge.rect.minX+48, right=ledge.rect.maxX-48
        var pieces=[Ledge]()
        let coverDeadline=Date().addingTimeInterval(2)
        repeat {
            pieces=visibleLedges().filter{$0.id==id}
            if pieces.contains(where:{$0.supports(left,margin:14)}) && !pieces.contains(where:{$0.supports(right,margin:14)}) {break}
            Thread.sleep(forTimeInterval:0.03)
        } while Date()<coverDeadline
        try l.require("M3",pieces.contains{$0.supports(left,margin:14)} && !pieces.contains{$0.supports(right,margin:14)},"真实前窗遮住右半段：左侧窗沿可用，右侧不可用")
        support=ledge;base=CGPoint(x:right,y:ledge.top);trip=nil;scan(now)
        try l.require("M3",support==nil && trip?.fall==true && trip?.target != id,"坐着的落点被遮住后自动下落，不会再次落到同一条隐藏窗沿")
        try moveHelper("coverAll")
        try l.require("M3",!visibleLedges().contains{$0.id==id},"后窗仍开着但顶边被前窗完全覆盖，所有落点被排除")
        dragHeadTo(CGPoint(x:right,y:ledge.top+10))
        try l.require("M3",trip?.target != id,"拖到被真实前窗遮住的顶边附近松手，不吸附到隐藏窗沿")
        try moveHelper("uncover")
        var restored:Ledge?
        let restoreDeadline=Date().addingTimeInterval(2)
        repeat {
            restored=visibleLedges().first(where:{$0.id==id && $0.supports(left,margin:14) && $0.supports(right,margin:14)})
            if restored != nil {break}
            Thread.sleep(forTimeInterval:0.05)
        } while Date()<restoreDeadline
        try l.require("M3",restored != nil,"前窗移开后，原窗沿左右两侧均恢复可用")
        guard let exposed=restored else {throw NSError(domain:"窗沿重新露出",code:1)}
        trip=nil;support=exposed;base=CGPoint(x:left,y:exposed.top);displayLift=0;layout()
        behavior.enter(.sit,at:now,for:20);view.pose=Pose(clip:"still")
        let pick=sourceOnScreen(100,75),lift=CGPoint(x:pick.x,y:pick.y+18)
        deliverMouse(.leftMouseDown,pick);deliverMouse(.leftMouseDragged,lift);deliverMouse(.leftMouseUp,lift)
        guard let settling=trip,settling.target==id else {throw NSError(domain:"窗沿缓冲",code:1)}
        let impact=settling.start+view.bank.grab.contactTime(from:settling.heldIndex,high:false)+0.002
        tick(at:impact)
        let touched=base
        try l.require("I14",trip != nil && support?.id==id && abs(touched.y-exposed.top)<1,"前爪初次接地时即附着到实际窗沿")
        try moveHelper("slow");scan(impact+0.05);tick(at:impact+0.05)
        try l.require("I14",trip != nil && support?.id==id && abs(base.x-touched.x-6)<1 && abs(base.y-touched.y-2)<1,
                      "身体回弹期间移动真实窗口，脚掌随窗沿同步平移")
        finishTrip()
        try moveHelper("close")
        // orderOut acknowledgement can precede WindowServer retiring the window.
        let closeDeadline=Date().addingTimeInterval(2)
        repeat {
            scan(now)
            if support==nil && trip?.fall==true {break}
            Thread.sleep(forTimeInterval:0.05)
        } while Date()<closeDeadline
        guard let passive=trip else {throw NSError(domain:"支撑消失",code:1)}
        try l.require("M3",support==nil && passive.fall && passive.heldIndex==nil && behavior.mood == .fall,"独立窗口关闭后自动下落")
        var passiveRecords=[[String:Any]]()
        tick(at:passive.start)
        try captureGrab("passive",0,targetY:passive.to.y,records:&passiveRecords)
        while trip != nil && now<passive.start+passive.duration+1 {
            let sampleTime=now
            tick(at:sampleTime)
            try captureGrab("passive",sampleTime-passive.start,targetY:passive.to.y,records:&passiveRecords)
            Thread.sleep(forTimeInterval:0.009)
        }
        try JSONSerialization.data(withJSONObject:passiveRecords).write(to:drops.appendingPathComponent("passive.json"))
        let passiveClip=passive.landing == .highLand ? "grabHigh":"grabLow"
        try l.require("M3",trip==nil && passiveRecords.allSatisfy { $0["clip"] as? String == passiveClip } &&
                      abs(base.y-passive.to.y)<1 && behavior.mood == .sit,"窗沿消失直接使用新版展开四肢、贴地缓冲和坐稳全段")
        trip=nil;base=CGPoint(x:visible.midX,y:visible.minY+1);drop(at:now);finishTrip()
        try l.require("M3",abs(base.y-visible.minY)<1,"桌面可用区域底边可以落脚")
        view.pose=Pose(clip:"still")
        let zones:[(CGPoint,Zone)]=[(CGPoint(x:90,y:72),.head),(CGPoint(x:80,y:172),.paw),(CGPoint(x:172,y:189),.tail),(CGPoint(x:15,y:10),.air)]
        for (pt,z) in zones {try l.require("M2",view.hitZone(pt)==z,"原始坐标 \(Int(pt.x)),\(Int(pt.y)) 命中 \(z)")}
        behavior.enter(.heixiu,at:now,for:4);view.pose=behavior.pose(at:now)
        try l.require("M2",view.hitZone(CGPoint(x:205,y:206)) == .friend,"黑咻独立命中")
        trackHit(.air);let air=panel.ignoresMouseEvents;trackHit(.head)
        try l.require("M2",air && !panel.ignoresMouseEvents && !panel.isOpaque && panel.backgroundColor == .clear && !panel.canBecomeKey && !panel.canBecomeMain,"透明区放行，角色能接收点击，面板不抢焦点")
        behavior.enter(.sit,at:now,for:20)
        // Place on the side opposite the pointer for the autonomous walking case.
        base=CGPoint(x:NSEvent.mouseLocation.x>visible.midX ? visible.minX+110:visible.maxX-110,y:visible.minY);layout()
        nextWander=0
        wasNearby=false
        let started=stroll(at:now+0.2,mouse:NSEvent.mouseLocation)
        try l.require("M4",started && steps != nil && behavior.mood == .walk,"无人打扰时主动挪步")
        stopWalking(at:now);makeMenu()
        func invoke(_ selector:Selector,_ target:NSMenu) throws {
            guard let i=target.items.firstIndex(where:{$0.action==selector}) else {throw NSError(domain:"menu",code:1)}
            target.performActionForItem(at:i)
        }
        try invoke(#selector(showFriend),menu);try l.require("M4",behavior.mood == .heixiu,"点击菜单召唤黑咻")
        try invoke(#selector(stretch),menu);try l.require("M4",behavior.mood == .stretch,"点击菜单伸懒腰")
        guard let originals=menu.items.first(where:{$0.title=="原版互动"})?.submenu else {
            throw NSError(domain:"原版动作菜单",code:1)
        }
        try l.require("M4",originals.items.count==13,"11 段原动图与 2 张静态表情均有独立入口")
        // Capture source fidelity at the asset's native size on every display.
        let interactionScale=scale
        scale=1;layout()
        for (index,action) in OriginalAction.allCases.enumerated() {
            originals.performActionForItem(at:index)
            let start=behavior.started
            let first=behavior.pose(at:start)
            let middle=behavior.pose(at:start+view.bank.duration(action)*0.5)
            let bitmap=view.bank.frame(middle).bitmap
            try l.require("M4",first.clip==action.clip && bitmap.pixelsWide==240 &&
                (action == .daze || action == .bored || view.bank.index(middle)>view.bank.index(first)),
                action.title+"：从原生菜单触发，并渲染原素材")
            view.pose=middle
            guard let capture=view.bitmapImageRepForCachingDisplay(in:view.bounds) else { throw NSError(domain:"动作截图",code:1) }
            view.cacheDisplay(in:view.bounds,to:capture)
            try capture.representation(using:.png,properties:[:])!.write(to:l.dir.appendingPathComponent(action.clip+".png"))
            behavior.update(behavior.ends+0.01)
            try l.require("M4",behavior.mood == .sit,action.title+"：播放结束回坐姿")
        }
        scale=interactionScale;layout()
        behavior.enter(.sit,at:now,for:10);view.pose=Pose(clip:"still")
        let nosePoint=sourceOnScreen(98,141)
        press(nosePoint);release(nosePoint)
        try l.require("M4",behavior.pose(at:now).clip==OriginalAction.wave.clip,"鼻口轻点只打招呼")
        func startSeated() {
            behavior.enter(.sit,at:now,for:20)
            view.pose=Pose(clip:"still")
        }
        func tapOriginal(_ x:CGFloat,_ y:CGFloat,_ action:OriginalAction) throws {
            if view.pose.clip.hasPrefix("dsh-") {
                for _ in 0..<6 {Thread.sleep(forTimeInterval:1/30);tick()}
            }
            var pt=sourceOnScreen(x,y)
            if view.pose.clip.hasPrefix("dsh-") && view.hitZone(local(pt)) == .air {
                // The animated recipient may have moved since its first frame.
                let candidates=(-24...24).flatMap { dy in (-24...24).map { dx in
                    CGPoint(x:x+Double(dx),y:y+Double(dy))
                }}
                let nearby=candidates.filter { p in
                    hypot(p.x-x,p.y-y)<=24 && (action != .play || p.x>=190) && view.hitZone(p) != .air
                }.min { hypot($0.x-x,$0.y-y)<hypot($1.x-x,$1.y-y) }
                if let p=nearby {pt=sourceOnScreen(p.x,p.y)}
            }
            deliverMouse(.leftMouseDown,pt);deliverMouse(.leftMouseUp,pt)
            try l.require("M4",view.pose.clip==action.clip,"普通左键点击可见角色 ("+String(Int(x))+","+String(Int(y))+")，显示"+action.title)
        }
        startSeated()
        try tapOriginal(63,40,.wave);try tapOriginal(120,110,.wave)
        startSeated()
        try tapOriginal(177,62,.friend);try tapOriginal(203,197,.play)
        startSeated()
        try tapOriginal(98,141,.wave);try tapOriginal(110,110,.wave)
        startSeated()
        try tapOriginal(145,188,.wiggle);try tapOriginal(120,170,.roll);try tapOriginal(133,150,.run)
        try tapOriginal(122,120,.wiggle)
        let sub=menu.items.first(where:{$0.title=="小黑的大小"})!.submenu!;sub.performActionForItem(at:2)
        try l.require("M4",abs(panel.frame.width-260*0.85)<1,"大小菜单改变实际浮窗宽度")
        try invoke(#selector(toggle(_:)),menu);let wasHidden=hidden && !panel.isVisible
        try invoke(#selector(toggle(_:)),menu);try l.require("M4",wasHidden && !hidden && panel.isVisible,"菜单隐藏与唤回")
        try invoke(#selector(showGuide),menu);try l.require("M4",guide?.isVisible == true,"玩法说明窗口可见")
    }
}

extension Companion {
    // Capture the actual native view from the unpacked application. Samples
    // span the anticipation, contact and settling phases of each reaction.
    func captureArt(_ l:Ledger) throws {
        let dir=l.dir.appendingPathComponent("drawings")
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
        let samples:[(String,Mood,[Double])] = [
            ("idleyawn",.yawn,[0,0.76,1.38,2.25]),("idlewash",.wash,[0,0.75,1.07,1.66]),
            ("idlelisten",.listen,[0,0.31,0.81,1.61]),("01",.sniff,[0,0.22,0.53,0.76]),("01b",.startle,[0,0.10,0.24,0.44]),
            ("02",.rub,[0,0.24,0.48,0.98]),("02b",.blink,[0,0.17,0.42,0.74]),
            ("03",.paw,[0,0.32,0.72,1.01]),("03b",.tail,[0,0.32,0.72,1.03]),
            ("04",.turn,[0.02,0.65,1.43,2.15]),("04b",.shield,[0,0.18,0.39,0.69]),
            ("05",.peek,[0,0.22,0.39,1.08]),("05b",.wake,[0,0.33,0.7,1.65]),
            ("06",.lifted,[0,0.16,0.36,0.68]),("07",.brace,[0,0.12,0.28,0.53]),
            ("08",.hide,[0,0.31,0.66,1.10]),("09",.chaseHei,[0,0.74,1.15,2.08]),
            ("10",.gaze,[0,0.83,0.98,1.97]),("11",.chin,[0,0.23,0.61,1.20]),
            ("12",.pounce,[0,0.23,0.4,0.68]),("13",.walk,[0,0.18,0.36,0.53]),
            ("13b",.jump,[0,0.18,0.38,0.6]),("14",.highLand,[0,0.16,0.32,0.71]),
            ("15",.five,[0,0.16,0.33,0.8])]
        scale=1;layout();panel.orderFrontRegardless()
        defer {panel.orderOut(nil)}
        for (id,mood,times) in samples {
            behavior.enter(mood,at:0,for:4)
            for (i,t) in times.enumerated() {
                view.pose=behavior.pose(at:t)
                let bitmap=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:260,pixelsHigh:252,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
                bitmap.size=view.bounds.size
                view.cacheDisplay(in:view.bounds,to:bitmap)
                try bitmap.representation(using:.png,properties:[:])!.write(to:dir.appendingPathComponent("\(id)-\(i).png"))
            }
        }
        behavior.enter(.stretch,at:0,for:4);view.pose=behavior.pose(at:1.0)
        let paw=view.bank.landmarks(view.pose)![0]
        try l.require("I15",view.hitZone(CGPoint(x:paw[0],y:paw[1])) == .paw,"伸爪后命中点跟随抬起的掌心")
    }
}

extension Companion {
    func captureMotionCatalogue(_ ledger:Ledger) throws {
        let dir=ledger.dir.appendingPathComponent("drawings/catalogue")
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
        scale=1;layout();panel.orderFrontRegardless()
        defer {panel.orderOut(nil)}
        let w=130,h=126
        func pixels()->NSBitmapImageRep {
            let pic=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:w,pixelsHigh:h,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:w*4,bitsPerPixel:32)!
            pic.size=view.bounds.size;view.cacheDisplay(in:view.bounds,to:pic);return pic
        }
        func sheet(_ count:Int)->NSBitmapImageRep {
            NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:w*8,pixelsHigh:h*((count+7)/8),bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:w*8*4,bitsPerPixel:32)!
        }
        func paste(_ i:Int,into atlas:NSBitmapImageRep) {
            let tile=pixels()
            for y in 0..<h {
                let dst=(h*(i/8)+y)*atlas.bytesPerRow+(i%8)*w*4
                memcpy(atlas.bitmapData!+dst,tile.bitmapData!+y*tile.bytesPerRow,w*4)
            }
        }
        let sit=Pose(clip:"still")
        var frames=0
        let names=view.bank.clipNames
        for (ordinal,clip) in names.enumerated() {
            try autoreleasepool {
                let times=view.bank.frameMidpoints(clip),atlas=sheet(times.count)
                for (i,t) in times.enumerated() {
                    view.pose=Pose(clip:clip,time:t);paste(i,into:atlas)
                }
                try atlas.representation(using:.png,properties:[:])!.write(to:dir.appendingPathComponent(clip+".png"))
                let middle=Pose(clip:clip,time:times[times.count/2])
                let neighbor=names[(ordinal+1)%names.count]
                let neighborTimes=view.bank.frameMidpoints(neighbor)
                let other=Pose(clip:neighbor,time:neighborTimes[neighborTimes.count/2])
                let strip=sheet(100)
                var model=[[String:Any]]()
                // Record the complete 60 Hz sequence, including the midpoint and
                // a second command while the first transition is still moving.
                view.pose=sit
                for (j,pair) in [(middle,0.0),(sit,1.0),(middle,2.0),(other,3.0)].enumerated() {
                    view.present(pair.0,at:pair.1)
                    let span=max(0.2,view.activeHandoffDuration)+0.012
                    for k in 0..<25 {
                        if j != 2 || k<=9 {view.present(pair.0,at:pair.1+span*Double(k)/24)}
                        paste(j*25+k,into:strip)
                        let drawing=view.rendered
                        model.append(["clip":drawing.cel.clip,"index":drawing.cel.index,"shadow":drawing.ink != nil])
                    }
                }
                try JSONSerialization.data(withJSONObject:model).write(to:dir.appendingPathComponent(clip+"-edges.json"))
                try strip.representation(using:.png,properties:[:])!.write(to:dir.appendingPathComponent(clip+"-edges.png"))
                frames+=times.count
            }
        }
        let chains=[["sleep","peek","wake","still"],["peek","sleep"],["lifted","fall","land","still"],
                    ["lifted","highFall","highLand","lick"],["brace","inspect","still"],["walk","land"],["jump","land"],
                    ["stretch","five","dsh-main-celebrate","dsh-main-wave"],["rub","dsh-main-wiggle","dsh-main-roll","dsh-main-run","dsh-main-bored","dsh-main-daze","dsh-main-run"],
                    ["turn","dsh-main-roll"],["heixiu","chaseHei","dsh-main-play-heixiu","dsh-heixiu","dsh-main-play-heixiu"],
                    ["dsh-main-eat","dsh-main-sneak-eat","dsh-main-full","dsh-main-pillow","dsh-main-wave","dsh-main-celebrate"],
                    ["hide","found"],["paw","bat"],["watch_left","circle_left","pounce"],["blink","lick"]]
        for start in stride(from:0,to:view.bank.bridgeCount,by:32) {
            let count=min(32,view.bank.bridgeCount-start),atlas=sheet(count)
            for k in 0..<count {view.showDrawing(CelAddress(clip:"Bridges",index:start+k));paste(k,into:atlas)}
            try atlas.representation(using:.png,properties:[:])!.write(to:dir.appendingPathComponent("bridge-\(start/32).png"))
        }
        let routes=dir.appendingPathComponent("routes")
        try FileManager.default.createDirectory(at:routes,withIntermediateDirectories:true)
        for chain in chains {
            for (source,destination) in zip(chain,chain.dropFirst()) {
                let start=Pose(clip:source,time:view.bank.clipDuration(source)*0.7)
                let strip=sheet(8)
                view.pose=start;paste(0,into:strip)
                view.present(Pose(clip:destination,time:0),at:0)
                let span=max(0.2,view.activeHandoffDuration)+0.012
                for (i,phase) in [0.0,0.2,0.4,0.6,0.8,1.0].enumerated() {
                    view.present(Pose(clip:destination,time:span*phase),at:span*phase);paste(i+1,into:strip)
                }
                view.pose=Pose(clip:destination,time:span);paste(7,into:strip)
                try strip.representation(using:.png,properties:[:])!.write(to:routes.appendingPathComponent(source+"--"+destination+".png"))
            }
        }
        try ledger.require("M4",names.count==59 && frames>1600,"最终安装包原生视图逐帧采集 "+String(names.count)+" 段、"+String(frames)+" 帧，并采集进入、恢复及途中打断")
    }
}

extension Companion {
    // Exercise the production scheduler against the independent test window.
    // Advance the clock between ticks so both ends and the pauses are covered.
    private func acceptSteps(_ ledger:Ledger, on edge:Ledge, move:(String)throws->Void) throws {
        let folder=ledger.dir.appendingPathComponent("drawings/steps")
        try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
        panel.orderFrontRegardless()
        defer {panel.orderOut(nil)}
        var time=now
        let far=CGPoint(x:edge.rect.midX,y:edge.top+300)
        var recorded=Set<String>()
        var trace=[[String:Any]]()
        func sample(_ point:CGPoint, _ name:String) throws {
            tick(at:time,mouse:point)
            let cel=view.rendered.cel
            let file="\(cel.clip)-\(cel.index)"
            if cel.clip.hasPrefix("tip"),recorded.insert(file).inserted {
                let rep=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:130,pixelsHigh:126,bitsPerSample:8,
                    samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
                rep.size=view.bounds.size
                view.cacheDisplay(in:view.bounds,to:rep)
                try rep.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(file+".png"))
            }
            trace.append(["test":name,"time":time,"x":base.x,"y":base.y,"panel":panel.frame.minX,
                          "clip":cel.clip,"index":cel.index,"scale":scale,"mouseX":point.x])
            time+=1.0/60
        }
        func reset(_ size:CGFloat) {
            stopWalking(at:time)
            scale=size;support=edge;base=CGPoint(x:edge.rect.midX,y:edge.top)
            layout();behavior.resetPointer();behavior.enter(.sit,at:time-0.3,for:100)
            view.pose=Pose(clip:"still")
            nextScan=time
            nextWander=time+1;visit=SideVisit();wanderRight=false;wasNearby=false
        }
        reset(0.5)
        guard let bounds=walkLimits else {throw NSError(domain:"窗沿宽度不足",code:1)}
        let middle=base.x
        for _ in 0..<50 {try sample(far,"patrol")}
        try ledger.require("I16",base.x==middle && steps==nil,"启动等待期静止")
        var direction:CGFloat = -1
        var legs=0, pauses=0
        for _ in 0..<18000 {
            let previous=base.x
            let walking=steps != nil
            try sample(far,"patrol")
            guard abs(base.y-edge.top)<0.01, support?.id==edge.id, bounds.contains(base.x),
                  (base.x-previous)*direction >= -0.001, abs(base.x-previous)<2 else {
                throw NSError(domain:"I16 途中反向、越界或脚底离开窗沿",code:1)
            }
            if walking && steps==nil {
                let end=direction<0 ? bounds.lowerBound : bounds.upperBound
                if abs(base.x-end)<0.01 {legs+=1;direction = -direction}
                if legs==2 {break}
                let stopped=base
                for _ in 0..<90 {try sample(far,"patrol")}
                guard base==stopped else {throw NSError(domain:"I16 停顿期间漂移",code:1)}
                // Sample the real pause, then skip its uneventful middle.
                try ledger.require("I16",nextWander-time>=28 && nextWander-time<76,"偷走后留足安静间隔")
                time=nextWander-0.1
                behavior.enter(.sit,at:time-0.3,for:100)
                pauses+=1
            }
        }
        try ledger.require("I16",legs==2 && pauses>=4 && recorded.filter({$0.hasPrefix("tipLeft-") || $0.hasPrefix("tipRight-")}).count==92,
            "小号在真实窗沿分段走至左右两端，途中停顿 \(pauses) 次，基线水平且无提前反向，原生采集左右各 46 格")
        for size in [0.5,0.64,0.85] {
            for sign in [-1.0,1.0] {
                reset(size);nextWander=time+1
                let origin=base
                let outside=CGPoint(x:base.x+sign*200*scale,y:base.y+100*scale)
                let near=CGPoint(x:base.x+sign*94*scale,y:base.y+100*scale)
                let name="invite-\(size)-\(sign)"
                try sample(outside,name)
                var starts=0
                for _ in 0..<1080 {
                    let was=steps != nil
                    try sample(near,name)
                    if !was && steps != nil {starts+=1}
                }
                try ledger.require("I17",starts==1 && steps==nil && abs(base.x-origin.x-sign*32*size)<0.01 && base.y==origin.y,
                    "\(size) 倍向\(sign<0 ? "左":"右")近停一次，只走一步 \(32*size) 点，持续悬停 18 秒没有追逐或自行走开")
            }
        }
        reset(0.64);nextWander=time+60
        let rightLimit=walkLimits!.upperBound
        base.x=rightLimit-4;layout()
        let byEdge=CGPoint(x:rightLimit+90*scale,y:base.y+100*scale)
        try sample(far,"limit")
        for _ in 0..<325 {try sample(byEdge,"limit")}
        try ledger.require("I17",abs(base.x-rightLimit)<0.01 && steps==nil,
                           "离边界只余 4 点时缩短步幅，停到边上")
        try sample(far,"limit")
        for _ in 0..<325 {try sample(byEdge,"limit")}
        try ledger.require("I17",abs(base.x-rightLimit)<0.01 && steps==nil,
                           "已到尽头时再次靠近，保持原位")
        for size in [0.5,0.64,0.85] {
            for sign in [-1.0,1.0] {
                for length in 0..<8 {
                    reset(size)
                    nextWander=time+60
                    // Use a stable window for the fixed-remainder matrix. The
                    // moving/occluded-window cases below exercise live rescans.
                    nextScan=time+3
                    let end=sign<0 ? walkLimits!.lowerBound : walkLimits!.upperBound
                    base.x=end-sign*(Double(length)*4+1.5)*scale
                    layout()
                    let side=CGPoint(x:base.x+sign*96*scale,y:base.y+100*scale)
                    let name="short-\(size)-\(sign)-\(length)"
                    // Start inside the visit zone to isolate the movement
                    // from the separate, already tested approach reaction.
                    try sample(CGPoint(x:side.x-sign*2*scale,y:side.y),name)
                    for _ in 0..<125 {try sample(side,name)}
                    guard abs(base.x-end)<0.01,steps==nil else {
                        throw NSError(domain:"I17 短步未按可见空间收脚 "+name+" 目标 \(end) 实际 \(base.x) 状态 \(behavior.mood)",code:1)
                    }
                }
            }
        }
        try ledger.require("I17",recorded.filter{!$0.contains("Ready")}.count==348,
                           "左右各 8 种短步，三档大小共 48 次贴边，完整采集 256 张短步画格")
        for sign in [-1.0,1.0] {
            reset(0.5);nextWander=time+60
            let origin=base
            let nose=CGPoint(x:panel.frame.minX+(110+11*sign)*scale,y:panel.frame.maxY-141*scale)
            try sample(far,"smell")
            for _ in 0..<268 {try sample(nose,"smell")}
            try ledger.require("I17",abs(base.x-origin.x-32*sign*scale)<0.01 && base.y==origin.y && steps==nil,
                               "鼻尖停留，闭眼嗅完后沿水平方向走一步")
        }
        try ledger.require("I17",recorded.filter{$0.contains("Ready")}.count==24,
                           "左右两侧各 12 张从双爪落地开始的迈步准备画格")
        reset(0.64);nextWander=time+60
        let center=base
        try sample(far,"pass")
        try sample(CGPoint(x:base.x-95*scale,y:base.y+100*scale),"pass")
        for _ in 0..<200 {try sample(far,"pass")}
        for _ in 0..<160 {try sample(CGPoint(x:base.x,y:base.y+100*scale),"center")}
        try ledger.require("I17",base==center && steps==nil,"快速掠过和正中停留均未横移")
        reset(0.64)
        nextWander=time
        for _ in 0..<48 {try sample(far,"interrupt")}
        let atPress=base
        press(CGPoint(x:base.x,y:base.y+115*scale))
        try ledger.require("I16",down != nil && steps==nil && base==atPress,"走到半步可直接按住，立即停步")
        down=nil
        reset(0.64);nextWander=time
        for _ in 0..<52 {try sample(far,"cover")}
        let foot=base
        try move("nudge");scan(time)
        try ledger.require("I16",abs(base.x-foot.x-5)<0.1 && abs(base.y-foot.y-2)<0.1 && steps != nil,
                           "走动时支撑窗移动 5、2 点，双脚随窗沿同移")
        try move("restore");scan(time)
        try move("coverAll");scan(time)
        try ledger.require("I16",steps==nil && trip?.fall==true && support==nil,"行走中窗沿被完全遮住，立即结束行走并走正常下落路径")
        try move("uncover")
        try JSONSerialization.data(withJSONObject:trace).write(to:folder.appendingPathComponent("trace.json"))
    }
}
