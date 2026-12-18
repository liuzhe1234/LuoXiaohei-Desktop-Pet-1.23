import AppKit

func verify(bank:SpriteBank) throws {
    var passed=[String]()
    func expect(_ value:Bool,_ name:String) throws {
        guard value else {throw NSError(domain:"Xiaohei verification",code:1,userInfo:[NSLocalizedDescriptionKey:name])}
        passed.append(name)
    }
    let b=Behavior(now:0,bank:bank)
    func reset(_ mood:Mood,_ now:Double){b.enter(mood,at:now,for:10)}
    func pointer(_ x:Double,_ y:Double,_ z:Zone,_ t:Double){b.pointer(CGPoint(x:x,y:y),zone:z,at:t)}
    pointer(250,125,.air,0);pointer(195,125,.air,0.2)
    try expect(b.mood == .sniff,"slow approach")
    reset(.lick,1);b.touch(.head,at:1.36);try expect(b.mood == .blink,"head")
    b.update(2.4);try expect(b.mood == .lick && abs(b.pose(at:2.4).time-0.36)<0.001,"resume exact lick phase")
    b.touch(.paw,at:4);try expect(b.mood == .paw,"paw")
    b.touch(.tail,at:6);try expect(b.mood == .tail,"tail")
    reset(.sit,7.9);b.touch(.body,at:8);b.touch(.body,at:8.25);try expect(b.mood == .shield,"second poke")
    b.touch(.body,at:8.50);try expect(b.mood == .shield && b.started == 8.25,"third poke stays shielded")
    b.update(9.4);try expect(b.mood == .sit,"no turn or roll after poking")
    b.touch(.nose,at:9.5);b.touch(.body,at:9.7)
    try expect(b.pose(at:9.8).clip==OriginalAction.wave.clip,"nose keeps waving")
    for hour in [12,18] {
        let food=Behavior(now:0,bank:bank)
        food.update(0,localHour:hour-1)
        food.update(1,localHour:hour)
        try expect(food.mood == .sit,"meal waits until idle")
        var t=6.0
        for item in [OriginalAction.eat,.sneak,.full,.pillow] {
            food.update(t,localHour:hour)
            try expect(food.pose(at:t).clip==item.clip,"meal order " + item.title)
            t=food.ends
        }
        food.update(t,localHour:hour)
        try expect(food.mood == .sit,"rest after meal")
        food.update(t+40,localHour:hour)
        try expect(food.pose(at:t+40).clip==OriginalAction.eat.clip,"meal repeats")
        food.update(t+41,localHour:hour+1)
        try expect(food.mood == .sit,"meal cutoff")
        let interrupt=Behavior(now:0,bank:bank)
        interrupt.update(0,localHour:hour);interrupt.update(5,localHour:hour)
        interrupt.touch(.body,at:6)
        try expect(interrupt.pose(at:6).clip==OriginalAction.wave.clip,"interrupt meal")
        interrupt.update(10,localHour:hour);interrupt.update(14,localHour:hour)
        try expect(interrupt.pose(at:14).clip==OriginalAction.sneak.clip,"resume next course")
    }
    let quiet=Behavior(now:0,bank:bank)
    quiet.enter(.sit,at:0,for:1000)
    quiet.update(179.99,localHour:10)
    try expect(quiet.mood == .sit,"quiet wait")
    for (t,item) in [(180.0,OriginalAction.bored),(480.0,.daze),(780.0,.bored)] {
        quiet.update(t,localHour:10)
        try expect(quiet.pose(at:t).clip==item.clip,"quiet alternation")
    }
    quiet.touch(.body,at:781)
    quiet.update(800,localHour:10)
    quiet.enter(.sit,at:800,for:1000)
    quiet.update(960,localHour:10)
    try expect(quiet.mood == .sit,"attention resets clock")
    quiet.update(961,localHour:10)
    try expect(quiet.pose(at:961).clip==OriginalAction.bored.clip,"attention restarts at bored")
    let play=Behavior(now:0,bank:bank)
    play.touch(.flank,at:0)
    for (i,item) in [OriginalAction.wiggle,.roll,.run,.wiggle].enumerated() {
        let t=Double(i)*0.25
        if i>0 {play.touch(.body,at:t)}
        try expect(play.pose(at:t).clip==item.clip,"short play chain")
    }
    play.enter(.stretch,at:2,for:5);play.touch(.paw,at:2.1);play.update(3.4,localHour:10)
    try expect(play.pose(at:3.4).clip==OriginalAction.celebrate.clip,"celebrate after high five")
    reset(.sleep,10);b.touch(.body,at:10.2);try expect(b.mood == .peek,"sleep first tap")
    b.touch(.body,at:10.5);try expect(b.mood == .wake,"sleep second tap")
    reset(.sit,12);pointer(102,131,.nose,12);pointer(99,249,.air,12.25)
    try expect(b.mood == .hide,"hide below");pointer(160,151,.body,12.48);try expect(b.mood == .found,"reappear")
    reset(.heixiu,15);b.touch(.friend,at:15.3);try expect(b.mood == .chaseHei && b.pose(at:16).clip == "chaseHei","heixiu chase")
    reset(.sit,18);pointer(101,116,.nose,18);pointer(101,116,.nose,18.1);pointer(101,116,.nose,19.55);try expect(b.mood == .gaze,"eye contact")
    reset(.sit,22)
    for i in 0...12 {pointer(i%2==0 ? 101:109,155,.chin,22+Double(i)*0.09)}
    try expect(b.mood == .chin,"chin strokes")
    let circle=Behavior(now:30,bank:bank)
    for i in 0...90 {
        let a=2*Double.pi*Double(i)/30
        circle.pointer(CGPoint(x:102+85*cos(a),y:126+85*sin(a)),zone:.air,at:30+Double(i)*0.04)
    }
    try expect(circle.mood == .pounce,"three pointer circles")
    reset(.stretch,40);b.touch(.paw,at:40.5);try expect(b.mood == .five,"high five")
    let trip=Trip(from:.zero,to:CGPoint(x:150,y:0),start:0,duration:1,arc:40,landing:.land,target:nil,fall:false)
    try expect(trip.point(0.5).0 == CGPoint(x:75,y:40) && trip.point(1).1,"jump arc and landing")
    let panel=Companion(bank:bank)
    try expect(panel.view.hitZone(CGPoint(x:98,y:74)) == .head,"bitmap hit head")
    try expect(panel.view.hitZone(CGPoint(x:79,y:172)) == .paw,"bitmap hit paw")
    try expect(panel.view.hitZone(CGPoint(x:174,y:189)) == .tail,"bitmap hit tail")
    try expect(panel.view.hitZone(CGPoint(x:10,y:10)) == .air,"transparent hit pass-through")
    try expect(panel.panel.styleMask.contains(.nonactivatingPanel) && !panel.panel.canBecomeKey,"nonactivating native panel")
    for m in Mood.allCases {
        b.enter(m,at:50,for:3)
        for dt in [0.0,0.35,1.25,2.15] {
            let p=b.pose(at:50+dt)
            try expect(bank.frame(p).bitmap.pixelsWide==240,"asset \(m) @ \(dt)")
        }
    }
    try panel.verifyDesktop()
    print("PASS \(passed.count) behavior, sprite and geometry checks; native panel and window-follow checks passed.")
}
