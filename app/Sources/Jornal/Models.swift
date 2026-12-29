import Foundation

// Espelha o JSON que o servidor gera (server/app/pipeline.py).

struct Edition: Codable, Identifiable, Hashable {
    var date: String               // "2026-12-20"
    var dateLabel: String?
    var masthead: String?
    var tagline: String?
    var generatedAt: String?
    var headline: Headline?
    var editorial: String?
    var sections: [NewsSection]
    var id: String { date }
}

struct Headline: Codable, Hashable {
    var title: String
    var deck: String?
    var url: String?
    var source: String?
}

struct NewsSection: Codable, Identifiable, Hashable {
    var id: String
    var title: String
    var intro: String?
    var items: [NewsItem]
}

struct NewsItem: Codable, Hashable {
    var title: String
    var summary: String?
    var source: String?
    var meta: String?
    var url: String?
}

/// Resposta de /tasks. As datas são "2026-12-30".
struct Agenda: Codable {
    var today: String
    var tomorrow: String
    var todayTasks: [String]
    var tomorrowTasks: [String]
}

/// O que escreveste sem ligação ao servidor, à espera de ser enviado.
struct PendingTasks: Codable {
    var date: String
    var tasks: [String]
}

struct Settings: Codable {
    var serverURL: String = ""
    var token: String = ""
    var notifyHour: Int = 10

    var isConfigured: Bool {
        !serverURL.trimmingCharacters(in: .whitespaces).isEmpty && !token.isEmpty
    }

    private static let key = "jornal.settings.v2"

    static func load() -> Settings {
        guard let data = UserDefaults.standard.data(forKey: key),
              let s = try? JSONDecoder().decode(Settings.self, from: data)
        else { return Settings() }
        return s
    }

    func save() {
        if let data = try? JSONEncoder().encode(self) {
            UserDefaults.standard.set(data, forKey: Settings.key)
        }
    }
}
