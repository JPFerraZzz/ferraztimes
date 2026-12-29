import SwiftUI

/// A agenda, na primeira página: o que há para hoje e o que escreves para amanhã.
struct AgendaBlock: View {
    var scale: CGFloat = 1
    var suggestion: String?
    let edit: () -> Void
    @EnvironmentObject var store: EditionStore
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            // sem tarefas não se mostra nada
            if !store.todayTasks.isEmpty {
                title("Hoje")
                ForEach(Array(store.todayTasks.enumerated()), id: \.offset) { _, task in
                    Button { Task { await store.complete(task) } } label: {
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            Image(systemName: "circle")
                            Text(task).font(Reader.font(18 * scale, .body)).multilineTextAlignment(.leading)
                        }
                        .frame(maxWidth: .infinity, minHeight: 36, alignment: .leading)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityHint("Marca como feita")
                }
                if let suggestion, !suggestion.isEmpty {
                    Text(suggestion).font(Reader.font(14 * scale, .footnote, italic: true))
                        .foregroundStyle(Reader.faded(scheme))
                }
            }

            title("Para amanhã").padding(.top, store.todayTasks.isEmpty ? 0 : 14)
            Button(action: edit) {
                VStack(alignment: .leading, spacing: 8) {
                    if store.tomorrowTasks.isEmpty {
                        Text("Toca para escrever o que tens para amanhã.")
                            .font(Reader.font(17 * scale, .body, italic: true))
                            .foregroundStyle(Reader.faded(scheme))
                    } else {
                        ForEach(Array(store.tomorrowTasks.enumerated()), id: \.offset) { _, task in
                            Text("• \(task)").font(Reader.font(18 * scale, .body))
                        }
                    }
                }
                .multilineTextAlignment(.leading)
                .padding(16)
                .frame(maxWidth: .infinity, minHeight: 100 * scale, alignment: .topLeading)
                .overlay(RoundedRectangle(cornerRadius: 8).stroke(Reader.faded(scheme), lineWidth: 1))
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)

            if let note = store.agendaNote {
                Text(note).font(Reader.font(13, .footnote, italic: true))
                    .foregroundStyle(Reader.faded(scheme))
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func title(_ text: String) -> some View {
        Text(text).font(Reader.font(22 * scale, .title3, bold: true))
            .accessibilityAddTraits(.isHeader)
    }
}

struct AgendaEditor: View {
    @EnvironmentObject var store: EditionStore
    @Environment(\.dismiss) private var dismiss
    @State private var text = ""
    @FocusState private var focused: Bool

    var body: some View {
        NavigationStack {
            VStack(alignment: .leading, spacing: 8) {
                Text("Uma tarefa por linha.")
                    .font(Reader.font(14, .footnote, italic: true))
                    .foregroundStyle(.secondary)
                TextEditor(text: $text)
                    .font(Reader.font(19, .body))
                    .focused($focused)
            }
            .padding(20)
            .navigationTitle("Para amanhã")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancelar") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Guardar") {
                        let lines = text.split(whereSeparator: \.isNewline)
                            .map { $0.trimmingCharacters(in: .whitespaces) }
                            .filter { !$0.isEmpty }
                        Task { await store.saveTomorrow(lines) }
                        dismiss()
                    }
                }
            }
            .onAppear {
                text = store.tomorrowTasks.joined(separator: "\n")
                focused = true
            }
        }
    }
}
