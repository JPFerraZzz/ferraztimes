import Foundation

@MainActor
final class EditionStore: ObservableObject {
    static let shared = EditionStore()

    @Published var editions: [Edition] = []
    @Published var isLoading = false
    @Published var error: String?
    @Published var settings: Settings {
        didSet { settings.save() }
    }

    @Published private var agenda: Agenda? = EditionStore.stored("jornal.agenda")
    @Published private var pending: PendingTasks? = EditionStore.stored("jornal.pending")
    @Published var agendaNote: String?

    private let fileURL: URL

    init() {
        let dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        fileURL = dir.appendingPathComponent("editions.json")
        settings = Settings.load()
        editions = EditionStore.read(dir.appendingPathComponent("editions.json"))
    }

    /// Manda a agenda e vai buscar a edição mais recente. As edições ficam guardadas para leitura offline.
    func refresh() async {
        guard settings.isConfigured else {
            error = "Falta configurar o servidor (ícone no canto superior esquerdo)."
            return
        }
        if isLoading { return }
        isLoading = true
        defer { isLoading = false }

        await refreshAgenda()
        await CalendarSync.push(settings)
        do {
            let latest = try await API.latest(settings)
            var all = editions.filter { $0.date != latest.date }
            all.append(latest)
            all.sort { $0.date > $1.date }
            editions = Array(all.prefix(14))
            EditionStore.write(editions, to: fileURL)
            error = nil
        } catch {
            self.error = editions.isEmpty
                ? "Não consegui falar com o servidor: \(error.localizedDescription) Confirma que o Tailscale está ligado no iPhone."
                : "Sem ligação ao servidor. Mostro a última edição guardada."
        }
    }

    // MARK: - Agenda

    /// O dia local, deslocado, no formato do servidor.
    private static func day(_ offset: Int) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd"
        return f.string(from: Calendar.current.date(byAdding: .day, value: offset, to: Date()) ?? Date())
    }

    var todayTasks: [String] {
        let today = EditionStore.day(0)
        guard let agenda else { return [] }
        if agenda.today == today { return agenda.todayTasks }
        // guardado ontem e sem ligação: o "amanhã" de ontem é o "hoje"
        return agenda.tomorrow == today ? agenda.todayTasks + agenda.tomorrowTasks : []
    }

    var tomorrowTasks: [String] {
        let tomorrow = EditionStore.day(1)
        if let pending, pending.date == tomorrow { return pending.tasks }
        return agenda?.tomorrow == tomorrow ? agenda?.tomorrowTasks ?? [] : []
    }

    func refreshAgenda() async {
        guard settings.isConfigured else { return }
        do {
            if let waiting = pending {
                keep(try await API.saveTasks(settings, waiting))
                pending = nil
                EditionStore.store(pending, "jornal.pending")
            } else {
                keep(try await API.agenda(settings))
            }
            agendaNote = nil
        } catch {
            agendaNote = pending == nil ? nil : "Guardado no iPhone. Envio quando houver ligação ao servidor."
        }
    }

    func saveTomorrow(_ tasks: [String]) async {
        pending = PendingTasks(date: EditionStore.day(1), tasks: tasks)
        EditionStore.store(pending, "jornal.pending")
        agendaNote = "Guardado no iPhone. Envio quando houver ligação ao servidor."
        await refreshAgenda()
    }

    func complete(_ task: String) async {
        do {
            keep(try await API.completeTask(settings, task))
            agendaNote = nil
        } catch {
            agendaNote = "Sem ligação ao servidor, não consegui marcar como feita."
        }
    }

    private func keep(_ new: Agenda) {
        agenda = new
        EditionStore.store(new, "jornal.agenda")
    }

    private static func stored<T: Decodable>(_ key: String) -> T? {
        UserDefaults.standard.data(forKey: key).flatMap { try? JSONDecoder().decode(T.self, from: $0) }
    }

    private static func store<T: Encodable>(_ value: T?, _ key: String) {
        UserDefaults.standard.set(value.flatMap { try? JSONEncoder().encode($0) }, forKey: key)
    }

    private static func read(_ url: URL) -> [Edition] {
        guard let data = try? Data(contentsOf: url) else { return [] }
        return (try? JSONDecoder().decode([Edition].self, from: data)) ?? []
    }

    private static func write(_ editions: [Edition], to url: URL) {
        if let data = try? JSONEncoder().encode(editions) {
            try? data.write(to: url, options: .atomic)
        }
    }
}
