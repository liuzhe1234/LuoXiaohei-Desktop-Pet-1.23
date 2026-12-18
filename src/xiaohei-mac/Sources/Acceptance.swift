import AppKit

final class Ledger {
    let dir:URL
    private var checks=[String:[String]]()
    init(_ dir:URL){self.dir=dir}
    func require(_ id:String,_ yes:Bool,_ evidence:String)throws {
        guard yes else {throw NSError(domain:"验收失败",code:1,userInfo:[NSLocalizedDescriptionKey:"\(id) · \(evidence)"])}
        checks[id,default:[]].append(evidence)
    }
    func save() throws {
        let data=try JSONSerialization.data(withJSONObject:checks,options:[.prettyPrinted,.sortedKeys,.withoutEscapingSlashes])
        try data.write(to:dir.appendingPathComponent("native.json"),options:.atomic)
    }
}

func acceptReactions(_ l:Ledger, bank:SpriteBank) throws {
    let b=Behavior(now:0,bank:bank)
    func fresh(_ mood:Mood,_ t:Double){b.enter(mood,at:t,for:10)}
    func pose(_ t:Double)->Pose { b.pose(at:t) }
    func moves(_ first:Double,_ last:Double,_ joint:Int,_ distance:Double)->Bool {
        guard let a=bank.landmarks(pose(first)),let b=bank.landmarks(pose(last)) else {return false}
        return hypot(a[joint][0]-b[joint][0],a[joint][1]-b[joint][1])>distance
    }
    func changed(_ p:Pose,_ q:Pose)->Bool {
        let first=bank.frame(p).bitmap,second=bank.frame(q).bitmap
        guard let a=first.bitmapData,let b=second.bitmapData else {return false}
        guard first.bytesPerRow==second.bytesPerRow else {return false}
        return memcmp(a,b,first.bytesPerRow*first.pixelsHigh) != 0
    }
    func point(_ x:Double,_ y:Double,_ z:Zone,_ t:Double){b.pointer(CGPoint(x:x,y:y),zone:z,at:t)}
    func stroke(_ z:Zone,_ y:Double,_ t:Double) {
        for i in 0..<12 {point(i%2==0 ? 98:110,y,z,t+Double(i)*0.07)}
    }
    point(240,126,.air,0);point(200,126,.air,0.20)
    try l.require("I01",b.mood == .sniff && pose(0.7).clip=="sniff","慢速靠近后探嗅")
    fresh(.sit,3);point(300,126,.air,3);point(193,126,.air,3.04)
    try l.require("I01",b.mood == .startle && pose(3.25).clip=="startle","快速掠过触发动耳")
    let interrupted=Behavior(now:0,bank:bank)
    interrupted.enter(.lick,at:0,for:4)
    interrupted.pointer(CGPoint(x:260,y:126),zone:.air,at:0.4)
    interrupted.pointer(CGPoint(x:195,y:126),zone:.air,at:0.6)
    let finish=interrupted.ends
    interrupted.update(finish)
    try l.require("I01",interrupted.mood == .lick && interrupted.pose(at:finish).fromSeated==1 &&
        interrupted.pose(at:finish+0.1).fromSeated>0.4 && interrupted.pose(at:finish+0.21).fromSeated==0,
        "靠近打断舔爪后从坐姿平滑接回原来的舔爪进度")
    fresh(.lick,7);b.touch(.head,at:7.42)
    try l.require("I02",pose(7.48).clip=="blink","从舔爪动作点头，出现闭眼帧")
    b.update(8.5)
    try l.require("I02",b.mood == .lick && abs(pose(8.5).time-0.42)<0.001,"打断后恢复到 0.42 秒的原动画时间")
    fresh(.sit,10);stroke(.head,95,10)
    try l.require("I02",b.mood == .rub && moves(10.77,11.10,5,2),"慢抚头部有蹭头位移")
    b.touch(.paw,at:13);try l.require("I03",pose(13.1).clip=="paw" && moves(13.3,13.91,0,25),"前爪依序收回、伸出")
    b.touch(.tail,at:16);try l.require("I03",pose(16.1).clip=="tail" && moves(16.0,16.35,2,20) && moves(16,16.85,5,5),"尾巴卷动、回头看")
    fresh(.sit,20);b.touch(.body,at:20)
    try l.require("I04",b.mood == .tilt && moves(20,20.5,5,8),"第一次戳歪头")
    b.touch(.body,at:20.22);try l.require("I04",b.mood == .shield && moves(20.22,20.63,0,30),"第二次抬前爪挡脸")
    b.touch(.body,at:20.5);try l.require("I04",b.mood == .shield && b.started==20.22,"第三下保持挡脸，不重播或转身")
    b.update(21.3);try l.require("I04",b.mood == .sit,"挡脸结束直接回坐，不接翻滚")
    fresh(.sleep,25);b.touch(.body,at:25.2)
    try l.require("I05",pose(25.5).clip=="peek" && changed(pose(25.2),pose(25.65)),"轻碰只睁一眼")
    b.update(27.1);try l.require("I05",b.mood == .sleep,"停止触碰重新入睡")
    b.touch(.body,at:28);b.touch(.body,at:28.3)
    try l.require("I05",b.mood == .wake && pose(28.5).clip=="wake" && moves(28.3,29.0,0,8),"再碰伸展醒来")
    fresh(.sit,32);point(100,131,.nose,32);point(102,244,.air,32.25)
    try l.require("I08",pose(32.4).clip=="hide" && moves(32.25,33.29,0,35),"追到窗沿下先低头后伸爪")
    point(160,145,.body,33.3);try l.require("I08",b.mood == .found && pose(33.85).clip=="found" && moves(33.31,33.85,5,10),"另一侧重新出现后看回来")
    fresh(.heixiu,36);b.touch(.friend,at:36.2)
    try l.require("I09",pose(36.4).clip=="chaseHei" && changed(pose(36.4),pose(37.2)) && moves(36.6,37.4,0,20),"小黑向相反方向找，黑咻位置随时间变化")
    fresh(.sit,41);point(100,116,.nose,41);point(100,116,.nose,41.05);point(100,116,.nose,41.65)
    try l.require("I10",b.mood != .gaze,"短暂停留不会立即对视")
    point(100,116,.nose,42.6)
    try l.require("I10",b.mood == .gaze && changed(pose(42.6),pose(43.58)) && moves(43.58,44.55,0,15),"持续对视后慢眨和放松")
    let sniffer=Behavior(now:0,bank:bank)
    for i in 0...18 {sniffer.pointer(CGPoint(x:91,y:146),zone:.chin,at:Double(i)/30)}
    try l.require("I01",sniffer.pose(at:0.6).clip=="sniff_left" && sniffer.noseStep == -1,
                  "鼻尖停留触发探嗅，鼻口和下巴交界也能识别")
    fresh(.sit,48);stroke(.chin,155,48)
    try l.require("I11",b.mood == .chin && pose(48.85).clip=="chin" && moves(b.started,b.started+0.60,3,10),"挠下巴抬头，使用独立下巴动作")
    let c=Behavior(now:52,bank:bank)
    var first=false,second=false
    for i in 0...92 {
        let a=2*Double.pi*Double(i)/30,t=52+Double(i)*0.04
        c.update(t);c.pointer(CGPoint(x:102+85*cos(a),y:126+85*sin(a)),zone:.air,at:t)
        if i<27 && c.mood == .watch {first=true}
        if i>=30 && i<60 && c.mood == .circle && c.pose(at:t).clip.hasPrefix("circle_") {second=true}
    }
    try l.require("I12",first && second && c.mood == .pounce,"三圈输入产生追视、转头、伸爪截击")
    let line=Behavior(now:0,bank:bank)
    for i in 0..<120 {line.pointer(CGPoint(x:i%2==0 ? 78:145,y:116),zone:.air,at:Double(i)*0.05)}
    try l.require("I12",line.mood != .pounce,"直线反复往返不触发截击")
    fresh(.stretch,60);b.touch(.paw,at:60.4);try l.require("I15",b.mood == .five && moves(60.4,60.72,0,14),"伸懒腰时点爪触发击掌")
    fresh(.sit,63);b.touch(.paw,at:63.2);try l.require("I15",b.mood == .paw,"同位置平时点只会缩爪")
    b.touch(.paw,at:63.4);b.touch(.paw,at:63.6)
    try l.require("I03",b.mood == .paw && pose(63.8).clip=="bat" && moves(63.76,64.09,1,28),"连续碰爪时两只爪先后轻拍，第二只爪有独立轨迹")
    for (first,next) in [(Mood.rub,OriginalAction.wiggle),(.five,.celebrate),(.chaseHei,.play)] {
        fresh(first,70);b.update(80.1)
        try l.require("M4",pose(80.1).clip==next.clip,"原交互结束后接上"+next.title)
    }
    for (first,next) in [(OriginalAction.eat,OriginalAction.wave),(.sneak,.wave),(.full,.wave),(.pillow,.wave),(.friend,.play),(.play,.friend),(.wave,.wave),(.wiggle,.roll),(.roll,.run),(.run,.wiggle),(.daze,.wave),(.bored,.wave)] {
        b.play(first,at:90);b.touch(.body,at:90.3)
        try l.require("M4",pose(90.4).clip==next.clip,first.title+"被点后接上"+next.title)
    }
    let auto=Behavior(now:0,bank:bank)
    var idleStarts=[Mood]()
    for tick in 0...3600 {
        let t=Double(tick)/10
        let before=auto.mood
        auto.update(t)
        if auto.mood != before && auto.mood != .sit {idleStarts.append(auto.mood)}
    }
    let repertoire=Set([Mood.yawn,.wash,.listen,.lick,.stretch,.heixiu,.sleep])
    try l.require("M4",idleStarts.first == .yawn && idleStarts.count>=21 &&
        (0..<3).allSatisfy({Set(idleStarts[$0*7..<$0*7+7])==repertoire}) &&
        zip(idleStarts,idleStarts.dropFirst()).allSatisfy({$0.0 != $0.1}),
        "模拟六分钟无人操作，启动先打哈欠，连续三轮各有七种动作，跨轮无连播")
    for m in [Mood.yawn,.wash,.listen] {
        auto.enter(m,at:400,for:3);auto.touch(.paw,at:401)
        try l.require("M4",auto.mood == .paw,"待机动作 "+m.rawValue+" 可被碰爪即时打断")
    }
}
