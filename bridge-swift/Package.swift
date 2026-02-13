// swift-tools-version: 5.10
import PackageDescription

let package = Package(
    name: "AFMBWorker",
    platforms: [
        .macOS(.v14)
    ],
    products: [
        .executable(name: "afmb-worker", targets: ["AFMBWorker"])
    ],
    targets: [
        .executableTarget(
            name: "AFMBWorker",
            path: "Sources/AFMBWorker"
        ),
        .testTarget(
            name: "AFMBWorkerTests",
            dependencies: ["AFMBWorker"],
            path: "Tests/AFMBWorkerTests"
        )
    ]
)
