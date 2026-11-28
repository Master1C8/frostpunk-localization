// Adapted from the VN Revival Sonic SwiftUI installer, revision d9213cfbc4b650f73be80e46c54a340f26fd941a.
import AppKit
import SwiftUI

@main
struct FrostpunkInstallerApp: App {
    @NSApplicationDelegateAdaptor(InstallerDelegate.self) private var delegate
    @StateObject private var state = InstallerState()

    var body: some Scene {
        Window("Frostpunk · VN Revival", id: "installer") {
            ContentView(state: state)
                .frame(width: 520, height: 420)
                .background(Color(red: 0.09, green: 0.15, blue: 0.21))
                .preferredColorScheme(.dark)
                .onAppear { delegate.state = state }
        }
        .windowResizability(.contentSize)
    }
}

@MainActor
final class InstallerDelegate: NSObject, NSApplicationDelegate {
    weak var state: InstallerState?

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        state?.phase == .installing ? .terminateCancel : .terminateNow
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        state?.phase != .installing
    }
}

private struct InstallerMessage: LocalizedError {
    let text: String
    var errorDescription: String? { text }
}

@MainActor
final class InstallerState: ObservableObject {
    enum Phase { case ready, installing, installed, failed }

    @Published private(set) var phase = Phase.ready
    @Published private(set) var message = "Install the VN Revival languages, then select one in Frostpunk settings."
    @Published private(set) var game: URL?

    init() {
        let files = FileManager.default
        let folders = [
            URL(fileURLWithPath: "/Applications", isDirectory: true),
            files.homeDirectoryForCurrentUser.appendingPathComponent("Applications")
        ]
        let candidates = folders.flatMap { folder in
            ["Frostpunk.app", "Frostpunk/Frostpunk.app"].map { folder.appendingPathComponent($0) }
        }
        game = candidates.first { files.fileExists(atPath: $0.appendingPathComponent("Contents/MacOS/Frostpunk").path) }
    }

    func chooseGame() {
        let chooser = NSOpenPanel()
        chooser.title = "Choose Frostpunk.app"
        chooser.prompt = "Choose"
        chooser.allowsMultipleSelection = false
        chooser.canChooseFiles = true
        chooser.canChooseDirectories = false
        guard chooser.runModal() == .OK, let url = chooser.url else { return }
        game = url
        phase = .ready
        message = "Ready to verify the selected application and install the languages."
    }

    func install() async {
        guard phase != .installing, phase != .installed else { return }
        let bundle = Bundle.main
        guard let resources = bundle.resourceURL,
              let manifestPin = bundle.object(forInfoDictionaryKey: "VNManifestSHA256") as? String,
              !manifestPin.isEmpty else {
            fail("This development build has no verified localization package.")
            return
        }
        if game == nil { chooseGame() }
        guard let game else { return }

        let names = ["arm64", "x86_64"]
        #if arch(arm64)
        let preferred = names[0]
        #else
        let preferred = names[1]
        #endif
        let worker = resources.appendingPathComponent("Workers/\(preferred)/FrostpunkInstallWorker")
        let package = resources.appendingPathComponent("Localization")
        phase = .installing
        message = "Verifying game files and installing localizations…"
        do {
            try await Task.detached(priority: .userInitiated) {
                let job = Process()
                let output = Pipe()
                job.executableURL = worker
                job.arguments = [package.path, manifestPin, game.path]
                job.standardOutput = output
                job.standardError = output
                try job.run()
                let bytes = output.fileHandleForReading.readDataToEndOfFile()
                job.waitUntilExit()
                guard job.terminationStatus == 0,
                      let report = try? JSONDecoder().decode(InstallReport.self, from: bytes),
                      ["installed", "already installed"].contains(report.status) else {
                    let detail = String(decoding: bytes, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
                    throw InstallerMessage(text: detail.isEmpty ? "The installer ended without a status report." : detail)
                }
            }.value
            phase = .installed
            message = "Choose a VN Revival language in Frostpunk settings."
        } catch {
            fail(error.localizedDescription)
        }
    }

    func launch() {
        guard phase == .installed, let game else { return }
        NSWorkspace.shared.openApplication(at: game, configuration: .init()) { _, error in
            guard let error else { return }
            Task { @MainActor in self.message = error.localizedDescription }
        }
    }

    private func fail(_ detail: String) {
        phase = .failed
        message = detail
    }
}

private struct InstallReport: Decodable {
    let status: String
}

struct ContentView: View {
    @ObservedObject var state: InstallerState

    private var presentation: (title: String, icon: String, color: Color) {
        switch state.phase {
        case .ready: ("Install Frostpunk localizations", "snowflake", .cyan)
        case .installing: ("Installing", "arrow.down.circle.fill", .cyan)
        case .installed: ("Installation complete", "checkmark.circle.fill", .green)
        case .failed: ("Installation unavailable", "exclamationmark.triangle.fill", .orange)
        }
    }

    var body: some View {
        VStack(spacing: 20) {
            Spacer()
            Image(systemName: presentation.icon)
                .font(.system(size: 56, weight: .semibold))
                .foregroundStyle(presentation.color)
                .accessibilityHidden(true)
            Text(presentation.title)
                .font(.system(size: 26, weight: .bold, design: .rounded))
            ScrollView {
                Text(state.message)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity)
            }
            .frame(height: 66)
            if state.phase == .installing {
                ProgressView().progressViewStyle(.linear).frame(width: 320)
            } else {
                Text(state.game?.path(percentEncoded: false) ?? "Frostpunk · GOG for macOS")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                    .truncationMode(.middle)
            }
            Spacer()
            HStack {
                Button("Game folder…", action: state.chooseGame)
                    .disabled(state.phase == .installing)
                Button(state.phase == .installed ? "Launch game" : "Install localization") {
                    if state.phase == .installed { state.launch() }
                    else { Task { await state.install() } }
                }
                .buttonStyle(.borderedProminent)
                .keyboardShortcut(.defaultAction)
                .disabled(state.phase == .installing)
            }
            .controlSize(.large)
        }
        .padding(32)
    }
}
