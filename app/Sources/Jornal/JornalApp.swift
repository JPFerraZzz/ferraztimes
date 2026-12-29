import SwiftUI

@main
struct JornalApp: App {
    @StateObject private var store = EditionStore.shared
    @Environment(\.scenePhase) private var phase

    init() {
        Scheduler.register()
    }

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
        }
        .onChange(of: phase) { _, newPhase in
            if newPhase == .active {
                Task { await store.refresh() }
            }
            if newPhase == .background {
                Scheduler.schedule()
            }
        }
    }
}
