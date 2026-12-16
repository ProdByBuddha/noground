fn main() {
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("macos") { return }
    println!("cargo:rerun-if-changed=mac/host.swift");
    let out = std::env::var("OUT_DIR").unwrap();
    let ok = std::process::Command::new("swiftc")
        .args(["-O", "-parse-as-library", "-swift-version", "5", "-emit-library", "-static", "-module-name", "ngmac", "-target", "arm64-apple-macos15.0", "mac/host.swift", "-o"])
        .arg(format!("{out}/libngmac.a")).status().expect("swiftc").success();
    assert!(ok, "the Swift host did not compile");
    println!("cargo:rustc-link-search=native={out}");
    println!("cargo:rustc-link-lib=static=ngmac");
    println!("cargo:rustc-link-search=native=/usr/lib/swift");
    println!("cargo:rustc-link-arg=-Wl,-rpath,/usr/lib/swift");
    for f in ["AppKit", "ScreenCaptureKit", "AVFoundation", "Speech", "CoreMedia", "CoreVideo", "ApplicationServices", "QuartzCore", "Vision"] { println!("cargo:rustc-link-lib=framework={f}"); }
    let sdk = String::from_utf8(std::process::Command::new("xcrun").args(["--show-sdk-path"]).output().unwrap().stdout).unwrap();
    println!("cargo:rustc-link-search=native={}/usr/lib/swift", sdk.trim());
    let dev = String::from_utf8(std::process::Command::new("xcode-select").arg("-p").output().unwrap().stdout).unwrap();
    println!("cargo:rustc-link-search=native={}/Toolchains/XcodeDefault.xctoolchain/usr/lib/swift/macosx", dev.trim());
}
