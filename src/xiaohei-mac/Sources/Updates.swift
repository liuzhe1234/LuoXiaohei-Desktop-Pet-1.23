import AppKit

struct UpdateResult: Decodable {
    struct Release: Decodable {
        let Seq:Int, Version:String, Notes:String
    }
    let Status:String, Assets:Release?, Program:Release?, Directory:String, Pause:Double
}

final class PetUpdates: NSObject {
    let defaults:UserDefaults
    private var busy=false
    private var popup:NSPanel?
    private var dialogPendingOrVisible=false
    private var scheduled:Timer?
    private var history:[String] { defaults.stringArray(forKey:"updateHistory") ?? [] }
    private var automatic:Bool { !defaults.bool(forKey:"noAutomaticUpdates") }
    private var waiting:UpdateResult.Release?
    var pending:UpdateResult?
    var pause:Double?
    var restart:(()->Void)?
    private let title=NSMenuItem()
    private let autoItem=NSMenuItem()
    private let checkItem=NSMenuItem()
    private weak var panel:NSPanel?
    init(defaults:UserDefaults){self.defaults=defaults;super.init()}
    func menu(_ menu:NSMenu,panel:NSPanel){
        self.panel=panel
        let sub=NSMenu(title:"更新")
        let container=NSMenuItem(title:"版本与更新",action:nil,keyEquivalent:"")
        menu.addItem(container);container.submenu=sub
        sub.addItem(title);title.title="罗小黑桌宠 1.24.1"
        sub.addItem(.separator())
        checkItem.title="检查更新…";checkItem.action = #selector(check);checkItem.target=self;sub.addItem(checkItem)
        autoItem.title="自动检查并更新素材";autoItem.action = #selector(toggle);autoItem.target=self
        autoItem.state=automatic ? .on:.off;sub.addItem(autoItem)
        sub.addItem(withTitle:"导入更新包…",action:#selector(pick),keyEquivalent:"").target=self
        sub.addItem(withTitle:"更新记录",action:#selector(log),keyEquivalent:"").target=self
    }
    func start(){
        run(["load"],manual:false)
        scheduled=Timer.scheduledTimer(withTimeInterval:6*3600,repeats:true){[weak self] _ in self?.poll()}
    }
    func poll(){if automatic && !busy && waiting==nil {run(["check"],manual:false)}}
    @objc private func toggle(){
        defaults.set(automatic,forKey:"noAutomaticUpdates")
        autoItem.state=automatic ? .on:.off
        if automatic {poll()}
    }
    @objc private func pick(){
        presentDialog { updates in
            let p=NSOpenPanel();p.title="选择小黑的签名更新包";p.allowedFileTypes=["xh"];p.allowsMultipleSelection=false
            NSApp.activate(ignoringOtherApps:true)
            if p.runModal() == .OK,let f=p.url{updates.run(["import",f.path],manual:true)}
        }
    }
    @objc private func log(){
        message("小黑的更新记录",(history+["1.24.1 · Mac 更新窗口在菜单关闭后弹出，可按 Esc 稍后更新\n1.24 · 低处松手摊成猫毯，鼻尖左右都能闭眼探嗅\n1.23 · 修复眼周移动时的闪烁和动作切换黑影\n1.22 · 饭点开饭，久等会无聊发呆，简化点击互动\n1.21 · 眼睛会跟着光标转，安静时偶尔偷偷挪步\n1.20 · 修复前爪轮廓、动作衔接和摸脸反馈\n1.19 · 加入素材热更新与程序更新提醒"]).joined(separator:"\n\n"))
    }
    @objc private func check(){
        if busy {bubble("正在检查，请稍等一下");return}
        if let item=waiting {confirm(item)} else {run(["check"],manual:true)}
    }
    private func presentDialog(_ show:@escaping (PetUpdates)->Void){
        guard !dialogPendingOrVisible else{return}
        dialogPendingOrVisible=true
        // The main dispatch queue is also serviced while AppKit tracks a menu.
        // Enter the app-modal loop only after returning to the default mode.
        RunLoop.main.perform(inModes:[.default]){[weak self] in
            guard let self else{return}
            defer {self.dialogPendingOrVisible=false}
            show(self)
        }
    }
    private func message(_ text:String,_ info:String){
        presentDialog { _ in
            let a=NSAlert();a.messageText=text;a.informativeText=info;a.addButton(withTitle:"知道了")
            NSApp.activate(ignoringOtherApps:true);a.runModal()
        }
    }
    private func bubble(_ text:String){
        guard let panel else{return}
        popup?.orderOut(nil)
        let label=NSTextField(labelWithString:text);label.font = .systemFont(ofSize:13,weight:.medium)
        label.textColor=NSColor(calibratedRed:0.1,green:0.26,blue:0.18,alpha:1)
        label.sizeToFit();label.setFrameOrigin(NSPoint(x:14,y:9))
        let width=label.frame.width+28,screen=panel.screen?.visibleFrame ?? panel.frame
        let frame=NSRect(x:max(screen.minX,min(screen.maxX-width,panel.frame.midX-width/2)),y:min(screen.maxY-36,panel.frame.maxY-8),width:width,height:36)
        let p=NSPanel(contentRect:frame,styleMask:[.borderless,.nonactivatingPanel],backing:.buffered,defer:false)
        p.isOpaque=false;p.backgroundColor = .clear;p.level = .floating;p.ignoresMouseEvents=true
        p.contentView?.wantsLayer=true;p.contentView?.layer?.cornerRadius=17
        p.contentView?.layer?.backgroundColor=NSColor(calibratedRed:0.91,green:0.96,blue:0.83,alpha:1).cgColor
        p.contentView?.addSubview(label);p.orderFrontRegardless();popup=p
        DispatchQueue.main.asyncAfter(deadline:.now()+4){[weak p] in p?.orderOut(nil)}
    }
    private func confirm(_ item:UpdateResult.Release){
        presentDialog { updates in
            let a=NSAlert();a.messageText="小黑准备好更新到 "+item.Version+" 了"
            a.informativeText=item.Notes+"\n\n更新时只会重启桌宠。"
            a.addButton(withTitle:"立即更新")
            a.addButton(withTitle:"稍后").keyEquivalent="\u{1b}"
            NSApp.activate(ignoringOtherApps:true)
            if a.runModal() == .alertFirstButtonReturn {updates.run(["apply",String(item.Seq)],manual:true)}
        }
    }
    func activate(bank:SpriteBank){
        guard let r=pending,let item=r.Assets else{return}
        bank.switchArt(URL(fileURLWithPath:r.Directory))
        pause=r.Pause>0 ? r.Pause:nil;pending=nil
        title.title="程序 1.24.1 · 素材 "+item.Version
        if r.Status != "current"{
            defaults.set(Array((["素材 "+item.Version+" · "+item.Notes]+history).prefix(12)),forKey:"updateHistory")
            bubble("喵，换好啦！  "+item.Version)
        }
    }
    private func run(_ args:[String],manual:Bool){
        if busy{if manual{bubble("正在检查，请稍等一下")};return}
        busy=true
        let url=Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/Update")
        DispatchQueue.global(qos:.utility).async{
            let task=Process(),pipe=Pipe()
            task.executableURL=url;task.arguments=args;task.standardOutput=pipe
            var data=Data()
            do{try task.run();data=pipe.fileHandleForReading.readDataToEndOfFile()}catch{}
            let result=try? JSONDecoder().decode(UpdateResult.self,from:data)
            let ready=data==Data("READY\n".utf8)
            DispatchQueue.main.async{
                self.busy=false
                if ready && args[0]=="apply"{self.restart?();return}
                if let r=result {
                    if r.Assets != nil {self.pending=r}
                    if let m=r.Program {
                        self.waiting=m;self.checkItem.title="安装 "+m.Version+"…"
                        if manual{self.confirm(m)}else{self.bubble("有新版本啦，右键看看吧")}
                    }else if manual {
                        switch r.Status {
                        case "assets":self.bubble("等我做完这个动作就换好")
                        case "source":self.message("更新地址已设置","可以从菜单检查更新了。")
                        case "current":self.bubble("已经是最新版本啦")
                        case "unconfigured":self.message("测试版暂未连接更新服务","请在「版本与更新」中选择「导入更新包」，打开收到的 .xh 文件。")
                        default:self.message("这次更新没成功","请检查网络、文件签名和系统版本。小黑可以继续使用。")
                        }
                    }
                }else if manual {self.message("无法启动更新程序","请检查安装是否完整。")}
                if args[0]=="load"{self.poll()}
            }
        }
    }
}
