import Foundation
import EventKit

/// Reads the next 8 days of the iPhone Calendar and sends them to your server, which uses
/// them in the next edition. Events only go to your own server (Tailscale).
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
