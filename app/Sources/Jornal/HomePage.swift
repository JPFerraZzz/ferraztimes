import SwiftUI

/// Primeira página: cumprimento, data, agenda e o convite para as notícias.
struct HomePage: View {
    let edition: Edition?
    let error: String?
    let editAgenda: () -> Void
    /// nil quando ainda não há jornal para folhear
    let next: (() -> Void)?
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        VStack(spacing: 8) {
            TimelineView(.everyMinute) { context in
                Fitted(scales: [1.35, 1.25, 1.15, 1.0]) { scale in
                    VStack(spacing: 24) {
                        greeting(context.date, scale: scale)
                        if let error {
                            Text(error).font(Reader.font(13, .footnote, italic: true))
                                .foregroundStyle(Reader.faded(scheme))
                                .multilineTextAlignment(.center)
                        }
                        AgendaBlock(scale: scale, suggestion: suggestion(context.date), edit: editAgenda)
                    }
                }
            }
            if let next { invite(next) }
        }
    }

    private func greeting(_ now: Date, scale: CGFloat) -> some View {
        let hour = Calendar.current.component(.hour, from: now)
        let hello = (5..<12).contains(hour) ? "Bom dia" : (12..<20).contains(hour) ? "Boa tarde" : "Boa noite"
        return VStack(spacing: 6) {
            Text("\(hello), João.")
                .font(Reader.font(32 * scale, .largeTitle, bold: true))
            Text(format(now, "EEEE, d 'de' MMMM").capitalizedFirst)
                .font(Reader.font(17 * scale, .body, italic: true))
                .foregroundStyle(Reader.faded(scheme))
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: .infinity)
    }

    /// A ordem sugerida pelo servidor para as tarefas, só na edição do próprio dia.
    private func suggestion(_ now: Date) -> String? {
        guard let edition, edition.date == format(now, "yyyy-MM-dd") else { return nil }
        return edition.sections.first { $0.id == "lista" }?.intro
    }

    private func format(_ date: Date, _ pattern: String) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "pt_PT")
        f.dateFormat = pattern
        return f.string(from: date)
    }

    private func invite(_ next: @escaping () -> Void) -> some View {
        Button(action: next) {
            HStack(spacing: 10) {
                Text("Arrasta para o lado para veres as notícias e tendências")
                    .font(Reader.font(15, .footnote, italic: true))
                    .multilineTextAlignment(.center)
                Image(systemName: "arrow.right")
            }
            .foregroundStyle(Reader.faded(scheme))
            .frame(maxWidth: .infinity, minHeight: 44)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .padding(.horizontal, Paginator.margin)
        .padding(.bottom, 4)
        .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
    }
}

private extension String {
    var capitalizedFirst: String { prefix(1).uppercased() + dropFirst() }
}
