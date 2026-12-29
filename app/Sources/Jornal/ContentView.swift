import SwiftUI

// Leitura ao estilo de um e-reader (Kobo): páginas que se passam para o lado,
// secções como capítulos, margens largas, letra serifada e número de página.

// MARK: - Tema

enum Reader {
    static func paper(_ scheme: ColorScheme) -> Color {
        scheme == .dark ? Color(red: 0.09, green: 0.085, blue: 0.075) : Color(red: 0.965, green: 0.94, blue: 0.88)
    }
    static func ink(_ scheme: ColorScheme) -> Color {
        scheme == .dark ? Color(red: 0.83, green: 0.80, blue: 0.73) : Color(red: 0.14, green: 0.12, blue: 0.10)
    }
    static func faded(_ scheme: ColorScheme) -> Color { ink(scheme).opacity(0.55) }

    static func font(_ size: CGFloat, _ style: Font.TextStyle = .body, bold: Bool = false, italic: Bool = false) -> Font {
        var f = Font.custom(bold ? "Georgia-Bold" : "Georgia", size: size, relativeTo: style)
        if italic { f = Font.custom(bold ? "Georgia-BoldItalic" : "Georgia-Italic", size: size, relativeTo: style) }
        return f
    }
}

// MARK: - Ecrã principal

struct ContentView: View {
    @EnvironmentObject var store: EditionStore
    @Environment(\.colorScheme) private var scheme
    // lido para voltar a paginar quando muda o tamanho de letra do iPhone
    @Environment(\.dynamicTypeSize) private var typeSize
    @State private var sheet: ActiveSheet?
    @State private var selectedDate: String?
    @State private var page = 0
    @State private var chromeVisible = true

    private enum ActiveSheet: String, Identifiable {
        case settings, contents, agenda
        var id: String { rawValue }
    }

    /// Faixas reservadas aos botões (em cima) e ao número da página (em baixo).
    private let topStrip: CGFloat = 44
    private let bottomStrip: CGFloat = 28

    private var edition: Edition? {
        store.editions.first { $0.date == selectedDate } ?? store.editions.first
    }

    var body: some View {
        GeometryReader { geo in
            let _ = typeSize
            let pages = edition.map { Paginator.pages(for: $0) } ?? []
            ZStack {
                Reader.paper(scheme).ignoresSafeArea()
                if let edition {
                    BookView(edition: edition, pages: pages, page: $page, chromeVisible: $chromeVisible,
                             error: store.error, editAgenda: { sheet = .agenda })
                        .padding(.top, topStrip)
                        .id(edition.id)
                } else if store.settings.isConfigured {
                    // sem edição, a agenda continua disponível
                    HomePage(edition: nil, error: store.error ?? "Ainda não há edição.",
                             editAgenda: { sheet = .agenda }, next: nil)
                        .padding(.top, topStrip)
                        .padding(.bottom, bottomStrip)
                } else {
                    emptyState
                }
                if chromeVisible || edition == nil { topBar }
            }
            .frame(width: geo.size.width, height: geo.size.height)
            .sheet(item: $sheet) { which in
                switch which {
                case .settings: SettingsView()
                case .contents: contents(pages)
                case .agenda: AgendaEditor()
                }
            }
        }
        // o teclado das folhas não deve mudar a paginação por trás
        .ignoresSafeArea(.keyboard)
        .foregroundStyle(Reader.ink(scheme))
        .task {
            await store.refresh()
            await Scheduler.scheduleDailyNotification(hour: store.settings.notifyHour)
        }
        .onChange(of: edition?.date) { _, _ in page = 0 }
    }

    private var topBar: some View {
        VStack {
            HStack(spacing: 4) {
                Button { sheet = .settings } label: { icon("gearshape", "Definições") }
                Spacer()
                if store.isLoading { ProgressView() }
                Button { Task { await store.refresh() } } label: { icon("arrow.clockwise", "Atualizar") }
                if edition != nil {
                    Button { sheet = .contents } label: { icon("list.bullet", "Índice") }
                }
                if store.editions.count > 1 {
                    Menu {
                        ForEach(store.editions) { e in
                            Button(e.dateLabel ?? e.date) { selectedDate = e.date }
                        }
                    } label: { icon("clock.arrow.circlepath", "Edições anteriores") }
                }
            }
            .font(.system(size: 17))
            .padding(.horizontal, 18)
            Spacer()
        }
        .foregroundStyle(Reader.faded(scheme))
    }

    private func icon(_ name: String, _ label: String) -> some View {
        Image(systemName: name).frame(width: 40, height: 44).contentShape(Rectangle())
            .accessibilityLabel(label)
    }

    private func contents(_ pages: [BookPage]) -> some View {
        NavigationStack {
            List {
                ForEach(pages.filter(\.startsChapter)) { p in
                    Button {
                        page = p.id
                        sheet = nil
                    } label: {
                        HStack {
                            Text(p.chapter).font(Reader.font(17, .body))
                            Spacer()
                            Text("\(p.id + 1)").font(Reader.font(14, .footnote))
                                .foregroundStyle(.secondary)
                        }
                    }
                }
            }
            .navigationTitle("Índice")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Fechar") { sheet = nil } } }
        }
        .presentationDetents([.medium, .large])
    }

    private var emptyState: some View {
        VStack(spacing: 16) {
            Text("Liga a app ao teu servidor.")
                .font(Reader.font(24, .title2))
                .multilineTextAlignment(.center)
            if let message = store.error {
                Text(message).font(Reader.font(14, .footnote, italic: true))
                    .foregroundStyle(Reader.faded(scheme))
                    .multilineTextAlignment(.center)
            }
            Button("Configurar") { sheet = .settings }
                .buttonStyle(.bordered)
        }
        .padding(.horizontal, 40)
    }
}

// MARK: - O livro

struct BookView: View {
    let edition: Edition
    let pages: [BookPage]
    @Binding var page: Int
    @Binding var chromeVisible: Bool
    let error: String?
    let editAgenda: () -> Void
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        VStack(spacing: 0) {
            TabView(selection: $page) {
                ForEach(pages) { p in
                    GeometryReader { geo in
                        PageView(edition: edition, page: p, error: p.id == 0 ? error : nil,
                                 editAgenda: editAgenda, next: { go(1) })
                            .frame(width: geo.size.width, height: geo.size.height)
                            .contentShape(Rectangle())
                            .onTapGesture { point in tap(at: point.x, width: geo.size.width) }
                    }
                    .tag(p.id)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            footer
        }
        .onChange(of: pages.count) { _, count in
            if page >= count { page = max(count - 1, 0) }
        }
    }

    // Toque nas margens vira a página; no centro mostra/esconde os botões.
    private func tap(at x: CGFloat, width: CGFloat) {
        if x < width * 0.18 { go(-1) }
        else if x > width * 0.82 { go(1) }
        else { withAnimation(.easeInOut(duration: 0.2)) { chromeVisible.toggle() } }
    }

    private func go(_ delta: Int) {
        let next = min(max(page + delta, 0), pages.count - 1)
        guard next != page else { return }
        withAnimation(.easeInOut(duration: 0.25)) { page = next }
    }

    private var footer: some View {
        let current = pages.first { $0.id == page } ?? pages[0]
        return HStack {
            Text(current.chapter)
                .lineLimit(1)
            Spacer()
            Text("\(current.id + 1) de \(pages.count)")
        }
        .font(Reader.font(12, .caption))
        .foregroundStyle(Reader.faded(scheme))
        .padding(.horizontal, Paginator.margin)
        .frame(height: 28)
        .dynamicTypeSize(...DynamicTypeSize.xxLarge)
    }
}

// MARK: - Uma página

/// O maior tamanho de letra que cabe na página, centrado na vertical.
/// Se nem o mais pequeno couber, a página passa a ter scroll.
struct Fitted<Content: View>: View {
    let scales: [CGFloat]
    @ViewBuilder let content: (CGFloat) -> Content

    var body: some View {
        ViewThatFits(in: .vertical) {
            ForEach(scales, id: \.self) { scale in content(scale) }
            ScrollView(showsIndicators: false) { content(1) }
        }
        .padding(.horizontal, Paginator.margin)
        .padding(.vertical, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .center)
    }
}

struct PageView: View {
    let edition: Edition
    let page: BookPage
    let error: String?
    let editAgenda: () -> Void
    let next: () -> Void
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        switch page.kind {
        case .home:
            HomePage(edition: edition, error: error, editAgenda: editAgenda, next: next)
        case .front:
            Fitted(scales: [1.15, 1.1, 1.0, 0.92]) { front(scale: $0) }
        case .today(let section):
            TodayPage(weather: section.items.first { $0.title.hasPrefix("Tempo") })
        case .items(let section):
            // uma secção cabe sempre numa página: a letra encolhe o que for preciso
            Fitted(scales: [1.7, 1.6, 1.5, 1.4, 1.3, 1.2, 1.1, 1.0, 0.92, 0.85, 0.78]
                .filter { $0 <= (section.id == "servidor" ? 1.3 : 1.7) }) { scale in
                itemList(section, scale: scale)
            }
        }
    }

    // Título do jornal, data e manchete.
    private func front(scale: CGFloat) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            VStack(spacing: 4) {
                Text(edition.masthead ?? "Ferraz Times")
                    .font(Reader.font(30, .largeTitle, bold: true))
                    .multilineTextAlignment(.center)
                    .lineLimit(1)
                    .minimumScaleFactor(0.6)
                Text(edition.dateLabel ?? edition.date)
                    .font(Reader.font(14, .footnote, italic: true))
                    .foregroundStyle(Reader.faded(scheme))
                if let tagline = edition.tagline {
                    Text(tagline).font(Reader.font(12, .caption, italic: true))
                        .foregroundStyle(Reader.faded(scheme))
                        .multilineTextAlignment(.center)
                }
            }
            .frame(maxWidth: .infinity)
            Divider()
            if let h = edition.headline {
                Text(h.title).font(Reader.font(24 * scale, .title2, bold: true)).lineSpacing(3)
                if let deck = h.deck, !deck.isEmpty {
                    Text(deck).font(Reader.font(17 * scale, .body)).lineSpacing(5)
                }
                HStack(alignment: .firstTextBaseline) {
                    if let source = h.source {
                        Text(source).font(Reader.font(13, .caption, italic: true))
                            .foregroundStyle(Reader.faded(scheme))
                    }
                    Spacer()
                    if let u = h.url, let url = URL(string: u) {
                        Link("Ler a notícia", destination: url)
                            .font(Reader.font(15, .footnote))
                            .frame(minHeight: 32)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func itemList(_ section: NewsSection, scale: CGFloat) -> some View {
        VStack(alignment: .leading, spacing: Paginator.spacing) {
            chapterHeader(section, scale: min(scale, 1.2))
            ForEach(Array(section.items.enumerated()), id: \.offset) { index, item in
                if index > 0 { Divider() }
                ItemRow(item: item, scale: scale)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    // O capítulo abre no topo da primeira página de notícias.
    private func chapterHeader(_ section: NewsSection, scale: CGFloat) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(section.title)
                .font(Reader.font(28 * scale, .largeTitle, bold: true))
            Rectangle().fill(Reader.ink(scheme)).frame(height: 2)
            if let intro = section.intro, !intro.isEmpty {
                Text(intro).font(Reader.font(15 * scale, .body, italic: true)).lineSpacing(3)
            }
        }
        .accessibilityAddTraits(.isHeader)
    }
}

struct ItemRow: View {
    let item: NewsItem
    var scale: CGFloat = 1
    @Environment(\.colorScheme) private var scheme

    private var footer: String {
        [item.source, item.meta].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · ")
    }

    private var content: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(item.title)
                .font(Reader.font(18 * scale, .headline, bold: true))
                .lineSpacing(3)
                .multilineTextAlignment(.leading)
            if let summary = item.summary, !summary.isEmpty {
                Text(summary)
                    .font(Reader.font(16 * scale, .body))
                    .lineSpacing(4)
                    .multilineTextAlignment(.leading)
            }
            if !footer.isEmpty {
                Text(footer)
                    .font(Reader.font(12 * scale, .caption, italic: true))
                    .foregroundStyle(Reader.faded(scheme))
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    var body: some View {
        if let u = item.url, let url = URL(string: u) {
            Link(destination: url) { content }.buttonStyle(.plain)
        } else {
            content
        }
    }
}
