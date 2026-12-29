import Foundation
import BackgroundTasks
import UserNotifications

/// O servidor monta o jornal às 9:30. A app tenta ir buscá-lo por volta das 9:55,
/// para o teres já guardado. No iOS o sistema decide se acorda a app, por isso a
/// edição também é buscada sempre que abres a app. A notificação das 10:00 só avisa.
enum Scheduler {
    static let taskID = "com.jpferraz.jornal.refresh"

    /// Chamar uma vez, no arranque da app.
    static func register() {
        BGTaskScheduler.shared.register(forTaskWithIdentifier: taskID, using: nil) { task in
            guard let refresh = task as? BGAppRefreshTask else {
                task.setTaskCompleted(success: false)
                return
            }
            handle(refresh)
        }
    }

    private static func handle(_ task: BGAppRefreshTask) {
        schedule()
        let work = Task { @MainActor in
            await EditionStore.shared.refresh()
            task.setTaskCompleted(success: true)
        }
        task.expirationHandler = { work.cancel() }
    }

    static func schedule(hour: Int = 9, minute: Int = 55) {
        let request = BGAppRefreshTaskRequest(identifier: taskID)
        let calendar = Calendar.current
        var parts = calendar.dateComponents([.year, .month, .day], from: Date())
        parts.hour = hour
        parts.minute = minute
        var date = calendar.date(from: parts) ?? Date().addingTimeInterval(3600)
        if date <= Date() {
            date = calendar.date(byAdding: .day, value: 1, to: date) ?? date.addingTimeInterval(86400)
        }
        request.earliestBeginDate = date
        try? BGTaskScheduler.shared.submit(request)
    }

    static func scheduleDailyNotification(hour: Int) async {
        let center = UNUserNotificationCenter.current()
        _ = try? await center.requestAuthorization(options: [.alert, .sound])
        center.removePendingNotificationRequests(withIdentifiers: ["jornal.daily"])

        let content = UNMutableNotificationContent()
        content.title = "The New York Ferraz"
        content.body = "Saiu a edição de hoje."

        var when = DateComponents()
        when.hour = hour
        when.minute = 0
        let trigger = UNCalendarNotificationTrigger(dateMatching: when, repeats: true)
        let request = UNNotificationRequest(identifier: "jornal.daily", content: content, trigger: trigger)
        try? await center.add(request)
    }
}
