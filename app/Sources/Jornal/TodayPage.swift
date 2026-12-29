import SwiftUI

/// Página "Hoje": o tempo em cima e o calendário do mês logo abaixo.
struct TodayPage: View {
    let weather: NewsItem?
    @EnvironmentObject var store: EditionStore
    @Environment(\.scenePhase) private var phase
    /// Temperatura no momento; sem ligação não aparece.
    @State private var now: Int?

    private func loadTemperature() async {
        now = try? await API.temperature(store.settings)
    }

    var body: some View {
        Fitted(scales: [1.4, 1.3, 1.2, 1.1, 1.0, 0.9]) { scale in
            VStack(alignment: .leading, spacing: 0) {
                if let weather {
                    VStack(alignment: .leading, spacing: 10) {
                        Text(weather.title).font(Reader.font(26 * scale, .title, bold: true))
                        if let now {
                            Text("Agora: \(now)°").font(Reader.font(34 * scale, .largeTitle, bold: true))
                        }
                        if let summary = weather.summary {
                            Text(summary).font(Reader.font(18 * scale, .body)).lineSpacing(5)
                        }
                    }
                    Divider().padding(.vertical, 18)
                }
                MonthCalendar(scale: scale)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .task { await loadTemperature() }
        .onChange(of: phase) { _, p in if p == .active { Task { await loadTemperature() } } }
    }
}

/// Só serve para saber o dia: os planos escrevem-se na página principal.
struct MonthCalendar: View {
    var scale: CGFloat = 1
    @Environment(\.colorScheme) private var scheme

    private let columns = Array(repeating: GridItem(.flexible(), spacing: 0), count: 7)
    private let weekdays = ["S", "T", "Q", "Q", "S", "S", "D"]

    private var calendar: Calendar { Calendar.current }
    private var month: DateInterval { calendar.dateInterval(of: .month, for: Date())! }
    private var days: Int { calendar.range(of: .day, in: .month, for: Date())!.count }
    /// Casas vazias antes do dia 1, com a semana a começar à segunda.
    private var blanks: Int { (calendar.component(.weekday, from: month.start) + 5) % 7 }

    private var cellHeight: CGFloat { 40 * scale }

    private var title: String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "pt_PT")
        f.dateFormat = "LLLL 'de' yyyy"
        return f.string(from: Date()).capitalized(with: f.locale).replacingOccurrences(of: " De ", with: " de ")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(title).font(Reader.font(20 * scale, .title3, bold: true))
            LazyVGrid(columns: columns, spacing: 4) {
                ForEach(0..<7, id: \.self) { i in
                    Text(weekdays[i]).font(Reader.font(13, .caption, bold: true))
                        .foregroundStyle(Reader.faded(scheme))
                }
                ForEach(0..<(blanks + days), id: \.self) { cell in
                    if cell < blanks {
                        Color.clear.frame(height: cellHeight)
                    } else {
                        dayCell(cell - blanks + 1)
                    }
                }
            }
        }
    }

    private func dayCell(_ day: Int) -> some View {
        let isToday = day == calendar.component(.day, from: Date())
        return Text("\(day)")
            .font(Reader.font(17 * scale, .body, bold: isToday))
            .frame(maxWidth: .infinity, minHeight: cellHeight)
            .background(Circle().stroke(Reader.ink(scheme), lineWidth: 1.5).opacity(isToday ? 1 : 0))
    }
}
