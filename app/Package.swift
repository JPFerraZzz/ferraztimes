// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "Jornal",
    platforms: [
        .iOS(.v17),
        .macOS(.v14),
    ],
    products: [
        // An xtool project has exactly one library product: the main app.
        .library(name: "Jornal", targets: ["Jornal"]),
    ],
    targets: [
        .target(name: "Jornal"),
    ]
)
