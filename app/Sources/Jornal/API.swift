import Foundation

struct APIError: LocalizedError {
    var message: String
    var errorDescription: String? { message }
}

/// Talks to the server (server/app/server.py) over Tailscale.
enum API {
    private static func request(_ s: Settings, _ path: String, method: String = "GET", body: Data? = nil) throws -> URLRequest {
        let base = s.serverURL.trimmingCharacters(in: CharacterSet(charactersIn: "/ "))
        guard let url = URL(string: base + path) else { throw APIError(message: "URL do servidor inválido.") }
        var req = URLRequest(url: url, timeoutInterval: 20)
        req.httpMethod = method
        req.setValue("Bearer \(s.token)", forHTTPHeaderField: "Authorization")
        if let body {
            req.httpBody = body
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        return req
    }

    private static func send(_ req: URLRequest) async throws -> Data {
        let (data, response) = try await URLSession.shared.data(for: req)
        guard let http = response as? HTTPURLResponse else { throw APIError(message: "Resposta inválida.") }
        switch http.statusCode {
        case 200..<300: return data
        case 401: throw APIError(message: "Token errado.")
        case 404: throw APIError(message: "Ainda não há edição no servidor.")
        case 409: throw APIError(message: "O servidor já está a montar uma edição.")
        default: throw APIError(message: "Erro \(http.statusCode) do servidor.")
        }
    }

    static func latest(_ s: Settings) async throws -> Edition {
        let data = try await send(request(s, "/edition/latest"))
        return try JSONDecoder().decode(Edition.self, from: data)
    }

    static func temperature(_ s: Settings) async throws -> Int {
        let data = try await send(request(s, "/weather"))
        return try JSONDecoder().decode([String: Int].self, from: data)["temperature"] ?? 0
    }

    static func agenda(_ s: Settings) async throws -> Agenda {
        try JSONDecoder().decode(Agenda.self, from: try await send(request(s, "/tasks")))
    }

    static func saveTasks(_ s: Settings, _ pending: PendingTasks) async throws -> Agenda {
        let body = try JSONEncoder().encode(pending)
        let data = try await send(request(s, "/tasks", method: "POST", body: body))
        return try JSONDecoder().decode(Agenda.self, from: data)
    }

    static func completeTask(_ s: Settings, _ text: String) async throws -> Agenda {
        let body = try JSONEncoder().encode(["text": text])
        let data = try await send(request(s, "/tasks/done", method: "POST", body: body))
        return try JSONDecoder().decode(Agenda.self, from: data)
    }

    static func postCalendar(_ s: Settings, events: [[String: Any]]) async throws {
        let body = try JSONSerialization.data(withJSONObject: ["events": events])
        _ = try await send(request(s, "/calendar", method: "POST", body: body))
    }

    static func build(_ s: Settings) async throws {
        _ = try await send(request(s, "/build?force=1", method: "POST", body: Data()))
    }

    static func ping(_ s: Settings) async throws {
        _ = try await send(request(s, "/editions"))
    }
}
