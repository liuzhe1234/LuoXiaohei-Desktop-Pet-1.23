import AppKit

// Keep a single contour for poses which have no joint path. Carry the
// actual ink, eyes and ear colours through the transition, including when
// a new gesture interrupts one which is already in progress.
final class ShadowImage {
    static let side=240
    let bytes:[UInt8]
    private(set) lazy var bitmap:NSBitmapImageRep = {
        let n=Self.side
        let provider=CGDataProvider(data:Data(bytes) as CFData)!
        let cg=CGImage(width:n,height:n,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:4*n,space:CGColorSpaceCreateDeviceRGB(),
            bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.premultipliedLast.rawValue),provider:provider,decode:nil,shouldInterpolate:true,intent:.defaultIntent)!
        return NSBitmapImageRep(cgImage:cg)
    }()
    private(set) lazy var image:NSImage = {
        let im=NSImage(size:NSSize(width:Self.side,height:Self.side))
        im.addRepresentation(bitmap);return im
    }()
    init(_ frame:NSBitmapImageRep) {
        let n=Self.side
        var pix=[UInt8](repeating:0,count:n*n*4)
        pix.withUnsafeMutableBytes { buffer in
            let ctx=CGContext(data:buffer.baseAddress,width:n,height:n,bitsPerComponent:8,bytesPerRow:n*4,
               space:CGColorSpaceCreateDeviceRGB(),bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)!
            ctx.draw(frame.cgImage!,in:CGRect(x:0,y:0,width:n,height:n))
        }
        bytes=pix
    }
    init(bytes:[UInt8]) {self.bytes=bytes}
}

private struct OutlineDistance {
    let values:[Float]
    let cx:Int,cy:Int
    init(_ drawing:ShadowImage) {
        let n=ShadowImage.side,b=drawing.bytes
        var d=[Float](repeating:160,count:n*n)
        var sx=0,sy=0,count=0
        for y in 1..<(n-1) {for x in 1..<(n-1) {
            let i=y*n+x,inside=b[i*4+3]>=128
            if inside {sx+=x;sy+=y;count+=1}
            if (b[(i-1)*4+3]>=128) != inside || (b[(i+1)*4+3]>=128) != inside ||
               (b[(i-n)*4+3]>=128) != inside || (b[(i+n)*4+3]>=128) != inside {d[i]=0.5}
        }}
        for y in 1..<n {for x in 1..<(n-1) {
            let i=y*n+x;d[i]=min(d[i],min(d[i-1],d[i-n])+1,min(d[i-n-1],d[i-n+1])+1.414)
        }}
        for y in (0..<(n-1)).reversed() {for x in (1..<(n-1)).reversed() {
            let i=y*n+x;d[i]=min(d[i],min(d[i+1],d[i+n])+1,min(d[i+n+1],d[i+n-1])+1.414)
        }}
        for i in d.indices where b[i*4+3]<128 {d[i] = -d[i]}
        values=d;cx=sx/max(1,count);cy=sy/max(1,count)
    }
}

final class ShadowTurn {
    private let source:ShadowImage,start:OutlineDistance
    private var last:NSBitmapImageRep?,target:ShadowImage?,end:OutlineDistance?
    init(_ source:ShadowImage) {self.source=source;start=OutlineDistance(source)}
    func sample(_ frame:NSBitmapImageRep,_ time:Double,matched:Bool)->ShadowImage {
        if frame !== last {
            let im=ShadowImage(frame);target=im;end=OutlineDistance(im);last=frame
        }
        let dest=target!,finish=end!,n=ShadowImage.side
        func smooth(_ value:Double)->Float {
            let t=Float(min(1,max(0,value)));return t*t*(3-2*t)
        }
        let u=Float(time),v=1-u
        // Shorter feature overlap for unrelated artwork. Coverage is never
        // faded. Use aligned colour samples, in premultiplied space.
        let blend=matched ? smooth(time):smooth((time-0.20)/0.60)
        let a=source.bytes,b=dest.bytes
        let dx=finish.cx-start.cx,dy=finish.cy-start.cy
        let ax=Int((u*Float(dx)).rounded()),ay=Int((u*Float(dy)).rounded())
        let bx=Int((v*Float(dx)).rounded()),by=Int((v*Float(dy)).rounded())
        var output=[UInt8](repeating:0,count:n*n*4)
        for y in 0..<n {
            let arow=min(n-1,max(0,y-ay))*n,brow=min(n-1,max(0,y+by))*n
            for x in 0..<n {
                let k=(y*n+x)*4
                let ai=arow+min(n-1,max(0,x-ax)),bi=brow+min(n-1,max(0,x+bx))
                let da=start.values[ai],db=finish.values[bi]
                let d=v*da+u*db
                if d < -1.5 {continue}
                let ia=4*ai, ib=4*bi
                let aa=Float(a[ia+3])/255, ab=Float(b[ib+3])/255
                let mask=min(1,max(0,d+0.5))
                let edge=max(0,1-min(u,v)/0.09)
                let coverage=mask+edge*((u<0.5 ? aa:ab)-mask)
                if coverage<=0 {continue}
                // Discard the old white rim when it moves into the interior.
                // Only the interpolated *outer* edge may carry that rim.
                let wa=(1-blend)*min(1,max(0,(da-1.6)*0.8))
                let wb=blend*min(1,max(0,(db-1.6)*0.8))
                let norm=wa*aa+wb*ab
                let rim=min(1,max(0,2.1-d))
                let line=min(1,max(0,4-d))
                for c in 0..<3 {
                    let outline:Float=c==0 ? 83:(c==1 ? 53:34)
                    let color=norm>0.001 ? (wa*Float(a[ia+c])+wb*Float(b[ib+c]))/norm : outline
                    let interior=color+(outline-color)*line
                    let texel=interior+(255-interior)*rim
                    let endpoint=Float(u<0.5 ? a[ia+c]:b[ib+c])
                    output[k+c]=UInt8(clamping:Int((texel*coverage*(1-edge)+endpoint*edge).rounded()))
                }
                output[k+3]=UInt8(min(255,max(0,255*coverage)))
            }
        }
        return ShadowImage(bytes:output)
    }
}
