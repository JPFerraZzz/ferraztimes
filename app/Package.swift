// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "Jornal",
    platforms: [
        .iOS(.v17),
        .macOS(.v14),
    ],
    products: [
        // Um projeto xtool tem exatamente um produto library: a app principal.
        .library(name: "Jornal", targets: ["Jornal"]),
    ],
    targets: [
        .target(name: "Jornal"),
    ]
)
