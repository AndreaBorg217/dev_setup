#!/usr/bin/env swift
import CoreText
import Foundation

// Registers a font file with macOS's font manager for the current user.
// Copying a font into ~/Library/Fonts is not enough: non-GUI copies can
// leave it unregistered, so applications such as iTerm2 never see it.
//
// Usage: register-font.swift <path-to-font>
// Exit codes: 0 registered or already registered, 1 failure, 64 usage error.

let args = CommandLine.arguments
guard args.count == 2 else {
    FileHandle.standardError.write(
        "usage: register-font.swift <path-to-font>\n".data(using: .utf8)!
    )
    exit(64)
}

let url = URL(fileURLWithPath: args[1])
var error: Unmanaged<CFError>?

if CTFontManagerRegisterFontsForURL(url as CFURL, .user, &error) {
    print("registered: \(url.lastPathComponent)")
    exit(0)
}

let failure = error?.takeRetainedValue() as Error? as NSError?

if failure?.code == CTFontManagerError.alreadyRegistered.rawValue {
    print("already-registered: \(url.lastPathComponent)")
    exit(0)
}

let message = failure?.localizedDescription ?? "unknown error"
FileHandle.standardError.write(
    "failed to register \(url.path): \(message)\n".data(using: .utf8)!
)
exit(1)
