// Asks macOS for the permissions noground needs and records what was granted.
// The real app replaces this binary and keeps the grants (same bundle ID and signer).
import Cocoa
let dir = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/noground")
try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
func report() -> Bool {
    let ax = AXIsProcessTrusted(), scr = CGPreflightScreenCaptureAccess()
    let json = "{\"accessibility\":\(ax),\"screen\":\(scr)}\n"
    try? json.write(to: dir.appendingPathComponent("permissions.json"), atomically: true, encoding: .utf8)
    return ax && scr
}
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
if !report() {
    _ = AXIsProcessTrustedWithOptions([kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary)
    if !CGPreflightScreenCaptureAccess() { CGRequestScreenCaptureAccess() }
}
var ticks = 0
Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
    ticks += 1
    if report() || ticks > 3600 { exit(0) }
}
app.run()
