import Foundation
import EventKit

/// Lê os próximos 8 dias do Calendário do iPhone e manda ao teu servidor, que usa
/// a agenda na edição seguinte. Os eventos só vão para o teu servidor (Tailscale).
enum CalendarSync {
    static func push(_ settings: Settings) async {
        let store = EKEventStore()
        guard let granted = try? await store.requestFullAccessToEvents(), granted else { return }

        let cal = Calendar.current
        let start = cal.startOfDay(for: Date())
        guard let end = cal.date(byAdding: .day, value: 8, to: start) else { return }

        let predicate = store.predicateForEvents(withStart: start, end: end, calendars: nil)
        let formatter = ISO8601DateFormatter()
        formatter.timeZone = TimeZone.current

        let events: [[String: Any]] = store.events(matching: predicate)
            .sorted { $0.startDate < $1.startDate }
            .prefix(200)
            .map { e in
                [
                    "title": e.title ?? "",
                    "start": formatter.string(from: e.startDate),
                    "end": formatter.string(from: e.endDate),
                    "allDay": e.isAllDay,
                    "location": e.location ?? "",
                ]
            }

        try? await API.postCalendar(settings, events: events)
    }
}
