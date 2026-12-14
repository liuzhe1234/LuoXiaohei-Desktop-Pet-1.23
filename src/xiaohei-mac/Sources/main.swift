import AppKit

let app=NSApplication.shared
do {
    if CommandLine.arguments.count==3 && CommandLine.arguments[1]=="--prepare-thumbnails" {
        let folder=URL(fileURLWithPath:CommandLine.arguments[2])
        try SpriteBank(folder:folder,loadPreviews:false).exportThumbnails()
        exit(0)
    }
    let folder=Bundle.main.resourceURL!.appendingPathComponent("Sprites")
    let bank=try SpriteBank(folder:folder)
    if let i=CommandLine.arguments.firstIndex(of:"--accept"),i+1<CommandLine.arguments.count {
        let ledger=Ledger(URL(fileURLWithPath:CommandLine.arguments[i+1]))
        try acceptReactions(ledger,bank:bank)
        let suite="studio.xiaohei.qa."+UUID().uuidString
        let defaults=UserDefaults(suiteName:suite)!
        defer {defaults.removePersistentDomain(forName:suite)}
        let companion=Companion(bank:bank,defaults:defaults)
        try Companion(bank:bank,defaults:defaults).acceptApproach(ledger)
        try companion.acceptDesktop(ledger);try companion.captureArt(ledger);try companion.captureMotionCatalogue(ledger);try ledger.save()
        exit(0)
    }
    if CommandLine.arguments.contains("--verify") {
        try verify(bank:bank)
        exit(0)
    }
    app.setActivationPolicy(.accessory)
    if !CommandLine.arguments.contains("--launch-check"), let id=Bundle.main.bundleIdentifier,
       NSRunningApplication.runningApplications(withBundleIdentifier:id).contains(where:{$0.processIdentifier != ProcessInfo.processInfo.processIdentifier}) {
        exit(0)
    }
    let host=Companion(bank:bank)
    app.delegate=host
    withExtendedLifetime(host){app.run()}
} catch {
    FileHandle.standardError.write(Data("\(error)\n".utf8)); exit(1)
}
