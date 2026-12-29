import SwiftUI

/// A page of the "book". Whatever does not fit scrolls within the page.
struct BookPage: Identifiable {
    enum Kind {
        case home                                       // greeting and agenda
        case front                                      // headline
        case items(NewsSection)                     // one news section
        case today(NewsSection)                         // weather and month calendar
    }
    let id: Int
    let chapter: String
    let startsChapter: Bool
    let kind: Kind
}

enum Paginator {
    static let margin: CGFloat = 28
    static let spacing: CGFloat = 14

    /// Each section is a single page; the text size adapts to its content.
    static func pages(for edition: Edition) -> [BookPage] {
        var out: [BookPage] = []
        func add(_ chapter: String, _ kind: BookPage.Kind) {
            out.append(BookPage(id: out.count, chapter: chapter, startsChapter: true, kind: kind))
        }
        add("Início", .home)
        add("Manchete", .front)
        // Today's list is already on the first page, next to the agenda.
        for section in edition.sections where section.id != "lista" {
            add(section.title, section.id == "hoje" ? .today(section) : .items(section))
        }
        return out
    }
}
