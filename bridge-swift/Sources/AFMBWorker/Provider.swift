import Foundation

protocol ModelProvider: Sendable {
    func listModels() async -> [ModelDescriptor]
    func generate(_ params: GenerateParams) async throws -> GenerateResult
    func generateStructured(_ params: StructuredGenerateParams) async throws -> StructuredGenerateResult
    func streamGenerate(
        _ params: GenerateParams,
        onEvent: @Sendable (StreamEvent) async -> Void
    ) async throws -> GenerateResult
    func streamGenerateStructured(
        _ params: StructuredGenerateParams,
        onEvent: @Sendable (StreamEvent) async -> Void
    ) async throws -> StructuredGenerateResult
}
