import AppKit
import Foundation

let fm = FileManager.default
let petID = "studio.xiaohei.windowfriend"
let name = "罗小黑桌宠"
let loginID = petID + ".login"
struct InstallError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}
func require(_ ok: Bool, _ message: String) throws {
    if !ok { throw InstallError(message) }
}
func run(_ path: String, _ args: String...) throws {
    let task = Process()
    task.executableURL = URL(fileURLWithPath: path)
    task.arguments = args
    try task.run()
    task.waitUntilExit()
    try require(task.terminationStatus == 0, "安装文件校验失败，请重新获取完整的磁盘映像。")
}

struct Installation {
    let home: URL
    var apps: URL { home.appendingPathComponent("Applications") }
    var app: URL { apps.appendingPathComponent(name + ".app") }
    var agent: URL { home.appendingPathComponent("Library/LaunchAgents/" + loginID + ".plist") }
    var installed: Bool { fm.fileExists(atPath: app.path) }
    var automatic: Bool { fm.fileExists(atPath: agent.path) }
    func checkExisting() throws {
        if installed {
            let info = NSDictionary(contentsOf: app.appendingPathComponent("Contents/Info.plist"))
            try require(info?["CFBundleIdentifier"] as? String == petID &&
                        (try? app.resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink) != true,
                        "安装位置已有其他文件，请先移走同名文件。")
        }
    }
    func install() throws {
        try checkExisting()
        guard let payload = Bundle.main.url(forResource: "Pet", withExtension: "zip") else {
            throw InstallError("安装包缺少应用文件，请重新下载。")
        }
        try fm.createDirectory(at: apps, withIntermediateDirectories: true)
        let tmp = apps.appendingPathComponent(".Xiaohei-" + UUID().uuidString)
        try fm.createDirectory(at: tmp, withIntermediateDirectories: false)
        defer { try? fm.removeItem(at: tmp) }
        try run("/usr/bin/ditto", "-x", "-k", payload.path, tmp.path)
        let staged = tmp.appendingPathComponent(name + ".app")
        try run("/usr/bin/codesign", "--verify", "--strict", staged.path)
        try require(Bundle(url: staged)?.bundleIdentifier == petID, "应用标识不匹配。")
        let backup = apps.appendingPathComponent(".Xiaohei-previous-" + UUID().uuidString + ".app")
        let replace = installed
        if replace { try fm.moveItem(at: app, to: backup) }
        do { try fm.moveItem(at: staged, to: app) }
        catch {
            if replace { try fm.moveItem(at: backup, to: app) }
            throw error
        }
        if replace { try? fm.removeItem(at: backup) }
    }
    func login(_ enable: Bool) throws {
        if enable {
            let settings: [String: Any] = [
                "Label": loginID, "ProgramArguments": ["/usr/bin/open", app.path],
                "RunAtLoad": true, "LimitLoadToSessionType": "Aqua"
            ]
            try fm.createDirectory(at: agent.deletingLastPathComponent(), withIntermediateDirectories: true)
            let data = try PropertyListSerialization.data(fromPropertyList: settings, format: .xml, options: 0)
            try data.write(to: agent, options: .atomic)
        } else if automatic { try fm.removeItem(at: agent) }
    }
    func remove(testOnly: Bool = false) throws {
        try checkExisting()
        try login(false)
        if installed {
            if testOnly { try fm.removeItem(at: app) }
            else { try fm.trashItem(at: app, resultingItemURL: nil) }
        }
    }
}

final class Wizard: NSObject, NSApplicationDelegate {
    let model: Installation
    init(home: URL = fm.homeDirectoryForCurrentUser) {
        model = Installation(home: home)
        super.init()
    }
    let window = NSWindow(contentRect: NSRect(x: 0,y: 0,width: 554,height: 346),
                          styleMask: [.titled,.closable], backing: .buffered, defer: false)
    let heading = NSTextField(labelWithString: "")
    let body = NSTextField(wrappingLabelWithString: "")
    let primary = NSButton(title: "继续",target: nil,action: nil)
    let secondary = NSButton(title: "取消",target: nil,action: nil)
    let remove = NSButton(title: "卸载…",target: nil,action: nil)
    let login = NSButton(checkboxWithTitle: "登录 Mac 时自动启动罗小黑",target: nil,action: nil)
    let launch = NSButton(checkboxWithTitle: "安装完成后立即运行",target: nil,action: nil)
    let progress = NSProgressIndicator()
    var page = 0
    func applicationDidFinishLaunching(_ notification: Notification) {
        buildControls()
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }
    func buildControls() {
        let host = window.contentView!
        window.title = "安装罗小黑桌宠"
        window.isReleasedWhenClosed = false
        let art = NSImageView(frame: NSRect(x: 26,y: 147,width: 120,height: 120))
        art.image = NSApp.applicationIconImage
        art.imageScaling = .scaleProportionallyUpOrDown
        host.addSubview(art)
        func place(_ v: NSView,_ x: Int,_ y: Int,_ w: Int,_ h: Int) {
            v.frame = NSRect(x: x,y: y,width: w,height: h)
            host.addSubview(v)
        }
        heading.font = .systemFont(ofSize: 21,weight: .semibold)
        body.font = .systemFont(ofSize: 14)
        body.textColor = .secondaryLabelColor
        place(heading,164,267,370,35)
        place(body,164,158,352,94)
        place(login,164,130,360,26)
        place(launch,164,98,360,26)
        place(progress,164,135,340,16)
        let divider = NSBox()
        divider.boxType = .separator
        place(divider,0,70,554,1)
        place(primary,434,17,100,34)
        place(secondary,334,17,94,34)
        place(remove,18,17,92,34)
        for b in [primary,secondary,remove] { b.target = self; b.bezelStyle = .rounded }
        primary.action = #selector(nextPage)
        primary.keyEquivalent = "\r"
        secondary.action = #selector(back)
        remove.action = #selector(uninstall)
        login.state = model.automatic ? .on : .off
        launch.state = .on
        display(0)
    }
    func display(_ p: Int) {
        page = p
        heading.stringValue = ["欢迎安装罗小黑桌宠","准备安装","正在安装小黑…","安装成功"][p]
        body.stringValue = [
            "小黑会坐在窗沿陪你，偶尔偷偷走几步。\n\n版本 1.24.1  ·  仅为当前用户安装",
            "将安装到个人目录的「应用程序」文件夹。\n\n~/Applications/罗小黑桌宠.app\n"+(model.installed ? "将更新这里的旧版本。" : "需要约 110 MB 磁盘空间。"),
            "正在复制应用和动作素材，并检查文件完整性。",
            "希望每次开机登录后都见到小黑吗？\n\n稍后也可以重新打开安装向导调整此选项。"
        ][p]
        primary.title = ["继续","安装","安装中","完成"][p]
        secondary.title = p == 0 ? "取消" : "返回"
        primary.isEnabled = p != 2
        secondary.isHidden = p >= 2
        remove.isHidden = p != 0 || !model.installed
        login.isHidden = p != 3
        launch.isHidden = p != 3
        progress.isHidden = p != 2
        window.standardWindowButton(.closeButton)?.isEnabled = p != 2
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply { page == 2 ? .terminateCancel : .terminateNow }
    func error(_ error: Error) { NSAlert(error: error).runModal() }
    func ensureClosed() -> Bool {
        if NSRunningApplication.runningApplications(withBundleIdentifier: petID).contains(where: {
            $0.bundleURL?.standardizedFileURL.path == model.app.standardizedFileURL.path
        }) {
            error(InstallError("请先右键小黑并退出桌宠，再继续操作。"))
            return false
        }
        return true
    }
    @objc func uninstall() {
        guard ensureClosed() else { return }
        let alert = NSAlert()
        alert.messageText = "卸载罗小黑桌宠？"
        alert.informativeText = "个人应用程序目录里的小黑会被移到废纸篓，并移除它的自动启动设置。"
        alert.addButton(withTitle: "取消")
        alert.addButton(withTitle: "卸载")
        guard alert.runModal() == .alertSecondButtonReturn else { return }
        do { try model.remove(); NSApp.terminate(nil) } catch { self.error(error) }
    }
    @objc func back() { if page == 0 { NSApp.terminate(nil) } else { display(0) } }
    @objc func nextPage() {
        if page == 0 { display(1); return }
        if page == 1 {
            guard ensureClosed() else { return }
            display(2)
            progress.startAnimation(nil)
            DispatchQueue.global(qos: .userInitiated).async {
                let result = Result { try self.model.install() }
                DispatchQueue.main.async {
                    self.progress.stopAnimation(nil)
                    switch result {
                    case .success: self.display(3)
                    case .failure(let e): self.display(1); self.error(e)
                    }
                }
            }
        } else if page == 3 {
            do {
                try model.login(login.state == .on)
                if launch.state == .on {
                    primary.isEnabled = false
                    NSWorkspace.shared.openApplication(at: model.app, configuration: .init()) { _, e in
                        DispatchQueue.main.async {
                            if let e = e { self.error(e); self.primary.isEnabled = true }
                            else { NSApp.terminate(nil) }
                        }
                    }
                } else { NSApp.terminate(nil) }
            } catch { self.error(error) }
        }
    }
}
func test() throws {
    let temp = fm.temporaryDirectory.appendingPathComponent("XiaoheiQA-" + UUID().uuidString)
    let model = Installation(home: temp)
    defer { try? fm.removeItem(at: temp) }
    try require(!model.automatic && !model.installed,"初始状态")
    _ = NSApplication.shared
    let ui = Wizard(home: temp)
    ui.buildControls()
    try require(ui.page == 0 && ui.login.isHidden && ui.remove.isHidden, "欢迎页")
    ui.nextPage()
    try require(ui.page == 1 && ui.primary.title == "安装", "安装确认页")
    ui.back()
    try require(ui.page == 0, "返回")
    try model.install()
    let helper = model.app.appendingPathComponent("Contents/MacOS/Update")
    try require(fm.isExecutableFile(atPath: helper.path), "更新助手缺少执行权限")
    ui.display(3)
    try require(!ui.login.isHidden && ui.login.state == .off && ui.launch.state == .on, "完成页")
    if CommandLine.arguments.count == 3, let view = ui.window.contentView,
       let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) {
        view.layoutSubtreeIfNeeded()
        view.cacheDisplay(in: view.bounds, to: rep)
        try rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: CommandLine.arguments[2]))
    }
    try run(model.app.appendingPathComponent("Contents/MacOS/Xiaohei").path, "--verify")
    print("PASS welcome, back, destination, finish, default checkboxes, installed app self-test")
    try model.login(false)
    try require(model.installed && !model.automatic,"默认关闭")
    try model.login(true)
    let settings = NSDictionary(contentsOf: model.agent)
    try require(settings?["ProgramArguments"] as? [String] == ["/usr/bin/open",model.app.path] && settings?["RunAtLoad"] as? Bool == true,"登录启动设置")
    try run("/usr/bin/plutil","-lint",model.agent.path)
    try model.install()
    try require(model.automatic,"重装保留选项")
    try model.login(false)
    try require(!model.automatic,"取消自启动")
    try run("/usr/bin/codesign","--verify","--strict",model.app.path)
    try run("/usr/bin/lipo","-archs",model.app.appendingPathComponent("Contents/MacOS/Xiaohei").path)
    try model.login(true)
    try model.remove(testOnly: true)
    try require(!model.installed && !model.automatic,"卸载清理")
    print("PASS isolated install, default off, enable, reinstall, disable, verify, uninstall")
}
if CommandLine.arguments.contains("--test") { try test() }
else {
    let application = NSApplication.shared
    let wizard = Wizard()
    application.setActivationPolicy(.regular)
    application.delegate = wizard
    application.run()
}
