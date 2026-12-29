import SwiftUI

/// Uma página do "livro". O que não couber faz scroll dentro da página.
struct BookPage: Identifiable {
    enum Kind {
        case home                                       // cumprimento e agenda
        case front                                      // manchete
        case items(NewsSection)                     // uma secção de notícias
        case today(NewsSection)                         // tempo e calendário do mês
    }
    let id: Int
    let chapter: String
    let startsChapter: Bool
    let kind: Kind
}

enum Paginator {
    static let margin: CGFloat = 28
    static let spacing: CGFloat = 14

    /// Cada secção é uma página só; a letra ajusta-se ao que lá está.
    static func pages(for edition: Edition) -> [BookPage] {
        var out: [BookPage] = []
        func add(_ chapter: String, _ kind: BookPage.Kind) {
            out.append(BookPage(id: out.count, chapter: chapter, startsChapter: true, kind: kind))
        }
        add("Início", .home)
        add("Manchete", .front)
        // A lista do dia já está na primeira página, junto da agenda.
        for section in edition.sections where section.id != "lista" {
            add(section.title, section.id == "hoje" ? .today(section) : .items(section))
        }
        return out
    }
}
