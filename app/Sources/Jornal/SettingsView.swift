import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var store: EditionStore
    @Environment(\.dismiss) private var dismiss

    @State private var status = ""
    @State private var working = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("http://servidor:8787", text: $store.settings.serverURL)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Token (FERRAZ_TOKEN)", text: $store.settings.token)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                } header: {
                    Text("Servidor")
                } footer: {
                    Text("Usa o nome ou o IP Tailscale do servidor. O iPhone precisa de ter o Tailscale ligado.")
                }

                Section {
                    Stepper("Notificação às \(store.settings.notifyHour):00",
                            value: $store.settings.notifyHour, in: 0...23)
                } header: {
                    Text("Aviso diário")
                }

                Section {
                    Button("Testar ligação") {
                        let s = store.settings
                        run {
                            try await API.ping(s)
                            return "Ligação OK."
                        }
                    }
                    Button("Pedir edição nova ao servidor") {
                        let s = store.settings
                        run {
                            try await API.build(s)
                            return "O servidor está a montar. Demora alguns minutos; toca no botão de atualizar depois."
                        }
                    }
                    if working { ProgressView() }
                    if !status.isEmpty {
                        Text(status).font(.footnote).foregroundStyle(.secondary)
                    }
                }
                .disabled(!store.settings.isConfigured)
            }
            .navigationTitle("Definições")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Feito") {
                        dismiss()
                        Task { await store.refresh() }
                    }
                }
            }
            .onChange(of: store.settings.notifyHour) { _, hour in
                Task { await Scheduler.scheduleDailyNotification(hour: hour) }
            }
        }
    }

    private func run(_ action: @escaping () async throws -> String) {
        working = true
        status = ""
        Task {
            do { status = try await action() } catch { status = error.localizedDescription }
            working = false
        }
    }
}
