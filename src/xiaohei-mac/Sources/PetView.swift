import AppKit

final class SpriteBank {
    struct Frame {
        let image: NSImage
        let bitmap: NSBitmapImageRep
        let end: Double
    }
    private let library:JointLibrary
    private let candidates:[JointSample]
    let grab:GrabAnimation
    private var approachDistances=[String:[Float]]()
    private var thumbnails=[String:[UInt8]]()
    var bridgeCount:Int {library.extra.count}
    private let folder:URL
    private var overlay:URL?
    func switchArt(_ dir:URL){
        overlay=dir
        cache.removeAllObjects();images.removeAllObjects();sheets.removeAllObjects()
        thumbnails.removeAll();approachDistances.removeAll()
    }
    private func imageFile(_ name:String)->NSBitmapImageRep{
        if let f=overlay?.appendingPathComponent(name),let data=try? Data(contentsOf:f),let image=NSBitmapImageRep(data:data),image.cgImage != nil {return image}
        return NSBitmapImageRep(data:try! Data(contentsOf:folder.appendingPathComponent(name)))!
    }
    private let eyes:[String:[[Double]]]
    func apertures(_ cel:CelAddress)->[Double]? {
        guard let rows=eyes[cel.clip],rows.indices.contains(cel.index),
              rows[cel.index].count==19 else {return nil}
        return rows[cel.index]
    }
    private let durations:[String:[Double]]
    private let marks:[String:[[[Double]]]]
    private let cache=NSCache<NSString,NSBitmapImageRep>()
    private let sheets=NSCache<NSString,NSBitmapImageRep>()
    private let images=NSCache<NSString,NSImage>()
    init(folder:URL,loadPreviews:Bool=true) throws {
        self.folder=folder
        grab=try GrabAnimation(folder:folder.appendingPathComponent("Grab"))
        let decoder=JSONDecoder()
        eyes=try decoder.decode([String:[[Double]]].self,from:Data(contentsOf:folder.appendingPathComponent("eyes.json")))
        library=try decoder.decode(JointLibrary.self,from:Data(contentsOf:folder.appendingPathComponent("Bridges/poses.json")))
        var all=[JointSample]()
        for name in library.clips.keys.sorted() {
            for (i,joints) in library.clips[name]!.enumerated() {
                all.append(JointSample(address:CelAddress(clip:name,index:i),joints:joints))
            }
        }
        for (i,joints) in library.extra.enumerated() {
            all.append(JointSample(address:CelAddress(clip:"Bridges",index:i),joints:joints))
        }
        candidates=all
        let spans=try decoder.decode([String:[Double]].self,from:Data(contentsOf:folder.appendingPathComponent("clips.json")))
        durations=spans.mapValues { values in
            var end=0.0
            return values.map { end += $0; return end }
        }
        let baseMarks=try decoder.decode([String:[[[Double]]]].self,from:Data(contentsOf:folder.appendingPathComponent("hits.json")))
        let steps=try decoder.decode([String:[[[Double]]]].self,from:Data(contentsOf:folder.appendingPathComponent("Tiptoe/hits.json")))
        marks=baseMarks.merging(steps) { _, new in new }
        cache.countLimit=80;images.countLimit=80;sheets.totalCostLimit=48*1024*1024
        let file=folder.appendingPathComponent("Bridges/previews.lzfse")
        if loadPreviews && FileManager.default.fileExists(atPath:file.path) {
            let packed=try NSData(contentsOf:file,options:.mappedIfSafe)
            let bytes=try packed.decompressed(using:.lzfse) as Data
            let keys=previewAddresses()
            guard bytes.count==keys.count*48*48*4 else {throw CocoaError(.fileReadCorruptFile)}
            var offset=0
            for c in keys {
                let end=offset+48*48*4
                thumbnails["\(c.clip)-\(c.index)"]=Array(bytes[offset..<end])
                offset=end
            }
        }
    }
    func duration(_ action:OriginalAction)->Double {
        clipDuration(action.clip)
    }
    func clipDuration(_ clip:String)->Double {
        durations[clip]!.last!
    }
    var clipNames:[String] {durations.keys.sorted()}
    func frameMidpoints(_ clip:String)->[Double] {
        var start=0.0
        return durations[clip]!.map {end in defer {start=end};return (start+end)/2}
    }
    func index(_ pose:Pose)->Int {
        guard pose.clip != "still",let boundaries=durations[pose.clip],let duration=boundaries.last else {return 0}
        let t=pose.loops ? pose.time.truncatingRemainder(dividingBy:duration):pose.time
        return boundaries.firstIndex(where:{$0>t}) ?? boundaries.count-1
    }
    func landmarks(_ pose:Pose)->[[Double]]? {marks[pose.clip]?[index(pose)]}
    func address(_ p:Pose)->CelAddress {
        let i=index(p)
        if (p.clip.hasPrefix("sniff") || p.clip.hasPrefix("startle")),i==0 || i==durations[p.clip]!.count-1 {
            return CelAddress(clip:"lick",index:0)
        }
        return CelAddress(clip:p.clip=="still" ? "lick":p.clip,index:i)
    }
    private func previewAddresses()->[CelAddress] {
        var addresses=clipNames.flatMap { name in
            (0..<durations[name]!.count).map {CelAddress(clip:name,index:$0)}
        }
        addresses += (0..<bridgeCount).map {CelAddress(clip:"Bridges",index:$0)}
        return addresses
    }
    func exportThumbnails() throws {
        var bytes=Data()
        for c in previewAddresses() {
            autoreleasepool {bytes.append(contentsOf:thumbnail(frame(c).bitmap))}
        }
        let packed=try (bytes as NSData).compressed(using:.lzfse)
        try packed.write(to:folder.appendingPathComponent("Bridges/previews.lzfse"),options:.atomic)
    }
    func thumbnail(_ c:CelAddress)->[UInt8] {
        let key="\(c.clip)-\(c.index)"
        if let small=thumbnails[key] {return small}
        let small=thumbnail(frame(c).bitmap);thumbnails[key]=small;return small
    }
    func thumbnail(_ bitmap:NSBitmapImageRep)->[UInt8] {
        let n=48
        var pixels=[UInt8](repeating:0,count:n*n*4)
        pixels.withUnsafeMutableBytes { b in
            let ctx=CGContext(data:b.baseAddress,width:n,height:n,bitsPerComponent:8,bytesPerRow:n*4,
                space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
            ctx.setFillColor(red:0.16,green:0.17,blue:0.19,alpha:1)
            ctx.fill(CGRect(x:0,y:0,width:n,height:n))
            ctx.interpolationQuality = .high
            ctx.draw(bitmap.cgImage!,in:CGRect(x:0,y:0,width:n,height:n))
        }
        return pixels
    }
    func approachCel(_ c:CelAddress,_ amount:Float)->CelAddress {
        let last=durations[c.clip]!.count-1
        let end=c.index<last/2 ? 0:last
        // The approach holds still, then moves the head quickly. Allocate
        // time by visible travel so returning from either side cannot jump
        // across several fast drawings after lingering on a held frame.
        if approachDistances[c.clip]==nil {
            var distances:[Float]=[0]
            let paws=marks[c.clip]!.map {$0[0]}
            var a=thumbnail(CelAddress(clip:c.clip,index:0))
            for i in 1...last {
                let b=thumbnail(CelAddress(clip:c.clip,index:i))
                var sum=0
                for j in a.indices {sum+=abs(Int(a[j])-Int(b[j]))}
                let travel=Float(sum)*4/(3*Float(a.count))
                // A paw can move 39px while the rest of the image is
                // stationary. Give that small region its own travel floor.
                let paw=Float(hypot(paws[i][0]-paws[i-1][0],paws[i][1]-paws[i-1][1]))
                distances.append(distances.last!+max(1,travel,paw))
                a=b
            }
            approachDistances[c.clip]=distances
        }
        let distances=approachDistances[c.clip]!
        let distance=distances[end]+amount*(distances[c.index]-distances[end])
        let range=min(c.index,end)...max(c.index,end)
        let nearest=range.min {abs(distances[$0]-distance)<abs(distances[$1]-distance)}!
        return CelAddress(clip:c.clip,index:nearest)
    }
    func landmarks(_ c:CelAddress)->[[Double]]? {
        c.clip=="Bridges" ? library.marks[c.index]:marks[c.clip]?[c.index]
    }
    func joints(_ c:CelAddress)->[Float]? {
        if c.clip=="Bridges" {return library.extra[c.index]}
        if let rows=library.clips[c.clip] {return rows[c.index]}
        if c.clip=="lick" {return library.clips["blink"]![0]}
        return nil
    }
    func closest(_ v:[Float],from a:CelAddress,to b:CelAddress)->CelAddress {
        var best=Float.infinity,match=a
        for sample in candidates {
            let c=sample.address
            // A companion or a visible paw pad must belong to the current gesture.
            guard c.clip==a.clip || c.clip==b.clip || c.clip=="Bridges" else {continue}
            var distance:Float=0
            for i in v.indices {
                let d=v[i]-sample.joints[i];distance+=d*d
                if distance>=best {break}
            }
            if distance<best {best=distance;match=c}
        }
        return match
    }
    func frame(_ pose:Pose)->Frame {frame(address(pose))}
    func frame(_ address:CelAddress)->Frame {
        let clip=address.clip,n=address.index
        let file="\(clip)-\(n).png"
        let key=file as NSString
        if let bitmap=cache.object(forKey:key),let image=images.object(forKey:key) {
            return Frame(image:image,bitmap:bitmap,end:0)
        }
        let bitmap:NSBitmapImageRep
        var region=grab.region(address)
        if clip.hasPrefix("tipLeft") || clip.hasPrefix("tipRight") {
            let columns = clip.last?.isNumber == true ? 8 : 6
            region=("Tiptoe/"+clip, CGRect(x:n%columns*240,y:n/columns*240,width:240,height:240))
        }
        if region==nil && (marks[clip] != nil || clip=="Bridges") {
            let sheet=clip=="Bridges" ? "Bridges/\(n/32)":clip
            let columns=clip=="Bridges" ? 8:4, cell=clip=="Bridges" ? n%32:n
            region=(sheet,CGRect(x:cell%columns*240,y:cell/columns*240,width:240,height:240))
        }
        if let (sheet,rect)=region {
            let atlas:NSBitmapImageRep
            if let cached=sheets.object(forKey:sheet as NSString) {atlas=cached}
            else {
                atlas=imageFile(sheet+".png")
                sheets.setObject(atlas,forKey:sheet as NSString,cost:atlas.pixelsWide*atlas.pixelsHigh*4)
            }
            bitmap=NSBitmapImageRep(cgImage:atlas.cgImage!.cropping(to:rect)!)
        } else {
            bitmap=imageFile(file)
        }
        let image=NSImage(size:NSSize(width:bitmap.pixelsWide,height:bitmap.pixelsHigh))
        image.addRepresentation(bitmap)
        cache.setObject(bitmap,forKey:key);images.setObject(image,forKey:key)
        return Frame(image:image,bitmap:bitmap,end:0)
    }
}

final class PetPanel: NSPanel {
    override var canBecomeKey:Bool {false}
    override var canBecomeMain:Bool {false}
}

final class PetView: NSView {
    weak var host:Companion?
    let bank:SpriteBank
    private var handoff:PoseHandoff?
    private var gaze=XHGaze()
    private let eyePlate=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:240,pixelsHigh:240,
        bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,
        bytesPerRow:240*4,bitsPerPixel:32)!
    func follow(_ point:CGPoint,at time:Double) {
        if xhAdvance(&gaze,point.x,point.y,time) != 0 {needsDisplay=true}
    }
    func resetEyes() {
        if gaze.weight>0 {needsDisplay=true}
        gaze=XHGaze()
    }
    private var displayed:StageDrawing?
    private(set) var paintedHold:CelAddress?
    func beginHoldDrawing() {paintedHold=nil}
    var rendered:StageDrawing {displayed ?? StageDrawing(cel:bank.address(pose))}
    func showDrawing(_ cel:CelAddress) {
        if handoff==nil, displayed?.cel==cel, displayed?.ink==nil {return}
        handoff=nil;displayed=StageDrawing(cel:cel);needsDisplay=true
    }
    var activeHandoffDuration:Double {handoff?.duration ?? 0}
    var pose=Pose(clip:"still") {
        didSet {handoff=nil;displayed=nil;needsDisplay=true}
    }
    func present(_ next:Pose,at t:Double) {
        let changed=next.clip != pose.clip || (next.time+0.001<pose.time && next.clip != "still")
        let target=bank.address(next)
        if !changed && bank.address(pose)==target && handoff==nil {return}
        var active=handoff
        if changed {
            let before=displayed ?? StageDrawing(cel:bank.address(pose))
            let same=before.ink==nil && before.cel==target
            active=same ? nil:PoseHandoff(from:before,to:target,at:t,bank:bank)
        }
        pose=next
        if let transition=active,t-transition.started<transition.duration {
            handoff=transition;displayed=transition.frame(to:target,at:t,bank:bank)
        }
    }
    init(bank:SpriteBank) { self.bank=bank;super.init(frame:NSRect(x:0,y:0,width:260,height:252)) }
    required init?(coder:NSCoder){fatalError()}
    override var isFlipped:Bool {true}
    override func acceptsFirstMouse(for event:NSEvent?)->Bool {true}
    func sourcePoint(_ viewPoint:CGPoint)->CGPoint { CGPoint(x:viewPoint.x-10,y:viewPoint.y) }
    func hitZone(_ point:CGPoint)->Zone {
        if host?.behavior.mood == .heixiu && CGRect(x:177,y:185,width:60,height:46).contains(point) { return .friend }
        guard point.x>=0,point.y>=0,point.x<240,point.y<288 else {return .air}
        let x=Int(point.x),y=Int(point.y)
        let cel=displayed?.cel ?? bank.address(pose)
        let bitmap=displayed?.ink?.bitmap ?? bank.frame(cel).bitmap
        guard y<bitmap.pixelsHigh,let c=bitmap.colorAt(x:x,y:y),c.alphaComponent>0.12 else {return .air}
        if cel.clip.hasPrefix("grab") && host?.isPlayingGrab==true {return .body}
        if pose.clip.hasPrefix("dsh-") {return .body}
        // Anchor additional tap targets to the moving head and planted forepaw.
        // Alpha was checked above so the space beside an ear stays click-through.
        let marks=bank.landmarks(cel)
        let headX=marks?[5][0] ?? 105, headY=marks?[5][1] ?? 85
        let dx=point.x-headX, dy=point.y-headY
        if dx < -25 && dy < -29 {return .darkEar}
        if dx > 43 && dy < 2 {return .greenEar}
        if let marks {
            func near(_ i:Int,_ radius:Double)->Bool {
                hypot(point.x-marks[i][0],point.y-marks[i][1]) <= radius
            }
            if near(0,17) || near(1,13) {return .paw}
            if near(2,17) {return .tail}
            if near(3,14) {return .chin}
            if near(4,21) {return .nose}
            if point.x > marks[1][0]+7 && point.y > marks[3][1]+2 {return .flank}
            return point.y < marks[3][1] ? .head:.body
        }
        if x>156 && y>157 {return .tail}
        if (x<103 && y>147 && y<201) || y>198 {return .paw}
        if x<86 && y>132 && host?.behavior.mood == .stretch { return .paw }
        if (84...145).contains(x) && (143...169).contains(y) {return .chin}
        if (73...128).contains(x) && (109...146).contains(y) {return .nose}
        if x>131 && y>155 {return .flank}
        return y<151 ? .head:.body
    }
    override func draw(_ dirtyRect:NSRect) {
        NSGraphicsContext.saveGraphicsState()
        defer {NSGraphicsContext.restoreGraphicsState()}
        NSColor.clear.setFill()
        dirtyRect.fill(using:.copy)
        guard let context=NSGraphicsContext.current else {return}
        context.imageInterpolation = .high

        let drawing=displayed ?? StageDrawing(cel:bank.address(pose))
        let image=drawing.ink?.image ?? bank.frame(drawing.cel).image
        let dest=CGRect(origin:CGPoint(x:10,y:0),size:image.size)
        image.draw(in:dest,from:.zero,operation:.sourceOver,
                                            fraction:1,respectFlipped:true,hints:nil)
        if gaze.weight>0, drawing.ink==nil, let eyes=bank.apertures(drawing.cel) {
            xhEyes(eyePlate.bitmapData,0,eyes,gaze)
            eyePlate.draw(in:dest,from:.zero,operation:.sourceOver,fraction:1,respectFlipped:true,hints:nil)
        }
        if drawing.cel.clip=="grabHold" {paintedHold=drawing.cel}
    }
    private func screenPoint(_ event:NSEvent)->CGPoint {
        window?.convertPoint(toScreen:event.locationInWindow) ?? NSEvent.mouseLocation
    }
    override func mouseDown(with event:NSEvent) {host?.press(screenPoint(event))}
    override func mouseDragged(with event:NSEvent) {host?.drag(screenPoint(event))}
    override func mouseUp(with event:NSEvent) {host?.release(screenPoint(event))}
    override func rightMouseDown(with event:NSEvent) {
        if let menu=host?.menu {NSMenu.popUpContextMenu(menu,with:event,for:self)}
    }
}
