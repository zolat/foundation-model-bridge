import Foundation

enum ProviderFactory {
    static func makeProvider() -> any ModelProvider {
        if let provider = makeAppleProviderIfAvailable() {
            return provider
        }
        return UnavailableProvider(
            reason: "Apple Foundation Models are unavailable on this runtime/device"
        )
    }

    private static func makeAppleProviderIfAvailable() -> (any ModelProvider)? {
        #if canImport(FoundationModels)
        if #available(macOS 26.0, *) {
            let provider = AppleFoundationModelsProvider()
            if provider.isAvailable {
                return provider
            }
        }
        #endif
        return nil
    }
}

struct UnavailableProvider: ModelProvider {
    let reason: String

    func listModels() async -> [ModelDescriptor] {
        []
    }

    func generate(_ params: GenerateParams) async throws -> GenerateResult {
        throw AFMBError.modelUnavailable(reason)
    }

    func generateStructured(_ params: StructuredGenerateParams) async throws -> StructuredGenerateResult {
        throw AFMBError.modelUnavailable(reason)
    }

    func streamGenerate(
        _ params: GenerateParams,
        onEvent: @Sendable (StreamEvent) async -> Void
    ) async throws -> GenerateResult {
        throw AFMBError.modelUnavailable(reason)
    }

    func streamGenerateStructured(
        _ params: StructuredGenerateParams,
        onEvent: @Sendable (StreamEvent) async -> Void
    ) async throws -> StructuredGenerateResult {
        throw AFMBError.modelUnavailable(reason)
    }
}
