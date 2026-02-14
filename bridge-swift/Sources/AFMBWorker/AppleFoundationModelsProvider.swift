import Foundation

#if canImport(FoundationModels)
import FoundationModels

@available(macOS 26.0, *)
struct AppleFoundationModelsProvider: ModelProvider {
    private let defaultModelID = "apple.foundation-models.default"
    private let contentTaggingModelID = "apple.foundation-models.content-tagging"

    var availabilityDescription: String {
        switch SystemLanguageModel.default.availability {
        case .available:
            return "available"
        case .unavailable(let reason):
            return "unavailable(\(reason))"
        }
    }

    var isAvailable: Bool {
        if case .available = SystemLanguageModel.default.availability {
            return true
        }
        return false
    }

    func listModels() async -> [ModelDescriptor] {
        guard isAvailable else {
            return []
        }

        return [
            ModelDescriptor(
                id: defaultModelID,
                displayName: "Apple Foundation Model (System Default)",
                structured: true
            ),
            ModelDescriptor(
                id: contentTaggingModelID,
                displayName: "Apple Foundation Model (Content Tagging)",
                structured: true
            )
        ]
    }

    func generate(_ params: GenerateParams) async throws -> GenerateResult {
        let selectedModel = model(for: params)
        try ensureAvailable(model: selectedModel)
        let session = makeSession(model: selectedModel, systemPrompt: params.system)
        let prompt = enrichedPrompt(base: params.prompt, tags: params.tags)

        do {
            let response = try await session.respond(to: prompt)
            let text = response.content
            return GenerateResult(
                text: text,
                model: resolvedModelID(from: params),
                usage: usage(prompt: prompt, completion: text),
                tags: params.tags
            )
        } catch {
            throw AFMBError.generationFailed("Foundation Models generation failed: \(error.localizedDescription)")
        }
    }

    func generateStructured(_ params: StructuredGenerateParams) async throws -> StructuredGenerateResult {
        let selectedModel = model(for: params)
        try ensureAvailable(model: selectedModel)

        let normalizedSchema = try SchemaValidator.normalize(params.schema)
        try SchemaValidator.validate(normalizedSchema)

        let session = makeSession(model: selectedModel, systemPrompt: params.system)
        let prompt = enrichedPrompt(base: params.prompt, tags: params.tags)

        do {
            var compiler = DynamicSchemaCompiler()
            let generationSchema = try compiler.compile(from: normalizedSchema)
            let response = try await session.respond(to: prompt, schema: generationSchema)

            guard case .object(let schemaObject) = normalizedSchema else {
                throw AFMBError.schemaInvalid("Schema root must be an object")
            }

            let decoded = try GeneratedContentDecoder.decode(response.content, schemaObject: schemaObject)
            try SchemaValidator.validateGeneratedValue(decoded, against: normalizedSchema)
            return StructuredGenerateResult(
                object: decoded,
                model: resolvedModelID(from: params),
                usage: usage(prompt: prompt, completion: "structured"),
                tags: params.tags
            )
        } catch let afmbError as AFMBError {
            throw afmbError
        } catch {
            throw AFMBError.generationFailed("Structured generation failed: \(error.localizedDescription)")
        }
    }

    func streamGenerate(
        _ params: GenerateParams,
        onEvent: @Sendable (StreamEvent) async -> Void
    ) async throws -> GenerateResult {
        let selectedModel = model(for: params)
        try ensureAvailable(model: selectedModel)
        let session = makeSession(model: selectedModel, systemPrompt: params.system)
        let prompt = enrichedPrompt(base: params.prompt, tags: params.tags)

        do {
            let stream = session.streamResponse(to: prompt)
            var finalText = ""

            for try await partial in stream {
                let snapshot = partial.content
                let delta: String
                if snapshot.hasPrefix(finalText) {
                    delta = String(snapshot.dropFirst(finalText.count))
                    finalText = snapshot
                } else {
                    delta = snapshot
                    finalText += snapshot
                }

                if !delta.isEmpty {
                    await onEvent(
                        StreamEvent(
                            type: "token",
                            payload: .object(["text": .string(delta)])
                        )
                    )
                }
            }

            let usagePayload: JSONValue = .object([
                "prompt_tokens": .number(Double(max(1, prompt.split(separator: " ").count))),
                "completion_tokens": .number(Double(max(1, finalText.split(separator: " ").count)))
            ])
            await onEvent(StreamEvent(type: "usage", payload: usagePayload))
            await onEvent(StreamEvent(type: "done", payload: .null))

            return GenerateResult(
                text: finalText,
                model: resolvedModelID(from: params),
                usage: usage(prompt: prompt, completion: finalText),
                tags: params.tags
            )
        } catch {
            throw AFMBError.generationFailed("Streaming generation failed: \(error.localizedDescription)")
        }
    }

    func streamGenerateStructured(
        _ params: StructuredGenerateParams,
        onEvent: @Sendable (StreamEvent) async -> Void
    ) async throws -> StructuredGenerateResult {
        let selectedModel = model(for: params)
        try ensureAvailable(model: selectedModel)

        let normalizedSchema = try SchemaValidator.normalize(params.schema)
        try SchemaValidator.validate(normalizedSchema)
        guard case .object(let schemaObject) = normalizedSchema else {
            throw AFMBError.schemaInvalid("Schema root must be an object")
        }

        let session = makeSession(model: selectedModel, systemPrompt: params.system)
        let prompt = enrichedPrompt(base: params.prompt, tags: params.tags)

        do {
            var compiler = DynamicSchemaCompiler()
            let generationSchema = try compiler.compile(from: normalizedSchema)
            let stream = session.streamResponse(to: prompt, schema: generationSchema)

            var latest = JSONValue.null
            for try await partial in stream {
                let decoded = try GeneratedContentDecoder.decode(partial.content, schemaObject: schemaObject)
                latest = decoded
                await onEvent(StreamEvent(type: "partial_structured", payload: decoded))
            }

            try SchemaValidator.validateGeneratedValue(latest, against: normalizedSchema)

            let usagePayload: JSONValue = .object([
                "prompt_tokens": .number(Double(max(1, prompt.split(separator: " ").count))),
                "completion_tokens": .number(1)
            ])
            await onEvent(StreamEvent(type: "usage", payload: usagePayload))
            await onEvent(StreamEvent(type: "done", payload: .null))

            return StructuredGenerateResult(
                object: latest,
                model: resolvedModelID(from: params),
                usage: usage(prompt: prompt, completion: "structured"),
                tags: params.tags
            )
        } catch let afmbError as AFMBError {
            throw afmbError
        } catch {
            throw AFMBError.generationFailed("Structured streaming generation failed: \(error.localizedDescription)")
        }
    }

    private func ensureAvailable(model: SystemLanguageModel) throws {
        switch model.availability {
        case .available:
            return
        case .unavailable(let reason):
            throw AFMBError.modelUnavailable("Foundation Models unavailable: \(reason)")
        }
    }

    private func makeSession(model: SystemLanguageModel, systemPrompt: String?) -> LanguageModelSession {
        if let systemPrompt, !systemPrompt.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            return LanguageModelSession(model: model, instructions: systemPrompt)
        }
        return LanguageModelSession(model: model)
    }

    private func usage(prompt: String, completion: String) -> Usage {
        Usage(
            promptTokens: max(1, prompt.split(separator: " ").count),
            completionTokens: max(1, completion.split(separator: " ").count)
        )
    }

    private func enrichedPrompt(base: String, tags: [String: JSONValue]?) -> String {
        guard let tags, !tags.isEmpty else {
            return base
        }

        let tagsObject = JSONValue.object(tags)
        let tagsString: String
        if let data = try? JSONEncoder().encode(tagsObject),
           let value = String(data: data, encoding: .utf8) {
            tagsString = value
        } else {
            tagsString = "{}"
        }

        return """
\(base)

Bridge tags (metadata): \(tagsString)
"""
    }

    private func model(for params: GenerateParams) -> SystemLanguageModel {
        if let requested = params.model?.lowercased(), requested.contains("content"), requested.contains("tag") {
            return SystemLanguageModel(useCase: .contentTagging)
        }

        if let explicitUseCase = params.tags?["apple_use_case"]?.asString?.lowercased(),
           explicitUseCase.contains("content") && explicitUseCase.contains("tag") {
            return SystemLanguageModel(useCase: .contentTagging)
        }

        if let genericUseCase = params.tags?["use_case"]?.asString?.lowercased(),
           genericUseCase.contains("content") && genericUseCase.contains("tag") {
            return SystemLanguageModel(useCase: .contentTagging)
        }

        return SystemLanguageModel.default
    }

    private func model(for params: StructuredGenerateParams) -> SystemLanguageModel {
        let base = GenerateParams(
            prompt: params.prompt,
            system: params.system,
            model: params.model,
            temperature: params.temperature,
            maxTokens: params.maxTokens,
            tags: params.tags
        )
        return model(for: base)
    }

    private func resolvedModelID(from params: GenerateParams) -> String {
        if let model = params.model, !model.isEmpty {
            return model
        }

        if let explicitUseCase = params.tags?["apple_use_case"]?.asString?.lowercased(),
           explicitUseCase.contains("content") && explicitUseCase.contains("tag") {
            return contentTaggingModelID
        }

        if let genericUseCase = params.tags?["use_case"]?.asString?.lowercased(),
           genericUseCase.contains("content") && genericUseCase.contains("tag") {
            return contentTaggingModelID
        }

        return defaultModelID
    }

    private func resolvedModelID(from params: StructuredGenerateParams) -> String {
        let base = GenerateParams(
            prompt: params.prompt,
            system: params.system,
            model: params.model,
            temperature: params.temperature,
            maxTokens: params.maxTokens,
            tags: params.tags
        )
        return resolvedModelID(from: base)
    }
}

@available(macOS 26.0, *)
private struct DynamicSchemaCompiler {
    private var dependencyByName: [String: DynamicGenerationSchema] = [:]
    private var dependencyOrder: [String] = []

    mutating func compile(from schema: JSONValue) throws -> GenerationSchema {
        guard case .object(let rootObject) = schema else {
            throw AFMBError.schemaInvalid("Schema root must be an object")
        }

        let rootName = sanitizedTypeName(from: rootObject["title"]?.asString ?? "Root")
        let root = try objectSchema(named: rootName, schemaObject: rootObject, registerDependency: false)
        let dependencies = dependencyOrder.compactMap { dependencyByName[$0] }
        return try GenerationSchema(root: root, dependencies: dependencies)
    }

    private mutating func objectSchema(
        named name: String,
        schemaObject: [String: JSONValue],
        registerDependency: Bool
    ) throws -> DynamicGenerationSchema {
        let propertiesObject = schemaObject["properties"]?.asObject ?? [:]
        var properties: [DynamicGenerationSchema.Property] = []

        for propertyName in propertiesObject.keys.sorted() {
            guard case .object(let propertySchemaObject) = propertiesObject[propertyName] else {
                throw AFMBError.schemaInvalid("Property schema for \(propertyName) must be an object")
            }

            let propertySchema = try compilePropertySchema(
                propertyName: propertyName,
                schemaObject: propertySchemaObject,
                parentTypeName: name
            )
            properties.append(
                DynamicGenerationSchema.Property(
                    name: propertyName,
                    schema: propertySchema
                )
            )
        }

        let dynamicSchema = DynamicGenerationSchema(name: name, properties: properties)

        if registerDependency, dependencyByName[name] == nil {
            dependencyByName[name] = dynamicSchema
            dependencyOrder.append(name)
        }

        return dynamicSchema
    }

    private mutating func compilePropertySchema(
        propertyName: String,
        schemaObject: [String: JSONValue],
        parentTypeName: String
    ) throws -> DynamicGenerationSchema {
        if let constValue = schemaObject["const"]?.asString {
            return DynamicGenerationSchema(name: propertyName, anyOf: [constValue])
        }

        if let enumValues = schemaObject["enum"]?.asArray {
            let strings = enumValues.compactMap { $0.asString }
            guard strings.count == enumValues.count else {
                throw AFMBError.schemaUnsupportedKeyword("Only string enum values are supported")
            }
            return DynamicGenerationSchema(name: propertyName, anyOf: strings)
        }

        let typeName = schemaObject["type"]?.asString ?? "object"

        switch typeName {
        case "object":
            let nestedTypeName = sanitizedTypeName(from: "\(parentTypeName)_\(propertyName)")
            _ = try objectSchema(named: nestedTypeName, schemaObject: schemaObject, registerDependency: true)
            return DynamicGenerationSchema(referenceTo: nestedTypeName)

        case "array":
            guard let items = schemaObject["items"], case .object(let itemObject) = items else {
                throw AFMBError.schemaInvalid("Array property \(propertyName) must define an object items schema")
            }

            let itemType = itemObject["type"]?.asString ?? "object"
            if itemType == "object" {
                let nestedTypeName = sanitizedTypeName(from: "\(parentTypeName)_\(propertyName)_Item")
                _ = try objectSchema(named: nestedTypeName, schemaObject: itemObject, registerDependency: true)
                return DynamicGenerationSchema(arrayOf: DynamicGenerationSchema(referenceTo: nestedTypeName))
            }

            return DynamicGenerationSchema(arrayOf: try scalarSchema(typeName: itemType))

        default:
            return try scalarSchema(typeName: typeName)
        }
    }

    private func scalarSchema(typeName: String) throws -> DynamicGenerationSchema {
        switch typeName {
        case "string":
            return DynamicGenerationSchema(type: String.self)
        case "number":
            return DynamicGenerationSchema(type: Double.self)
        case "integer":
            return DynamicGenerationSchema(type: Int.self)
        case "boolean":
            return DynamicGenerationSchema(type: Bool.self)
        default:
            throw AFMBError.schemaInvalid("Unsupported scalar type: \(typeName)")
        }
    }

    private func sanitizedTypeName(from input: String) -> String {
        let allowed = input.map { char -> Character in
            if char.isLetter || char.isNumber || char == "_" {
                return char
            }
            return "_"
        }
        let built = String(allowed)
        if built.isEmpty {
            return "Type"
        }
        if let first = built.first, first.isNumber {
            return "T_\(built)"
        }
        return built
    }
}

@available(macOS 26.0, *)
private enum GeneratedContentDecoder {
    static func decode(_ content: GeneratedContent, schemaObject: [String: JSONValue]) throws -> JSONValue {
        let properties = schemaObject["properties"]?.asObject ?? [:]
        var result: [String: JSONValue] = [:]

        for propertyName in properties.keys.sorted() {
            guard case .object(let propertySchema) = properties[propertyName] else {
                continue
            }
            result[propertyName] = decodeProperty(content: content, propertyName: propertyName, schemaObject: propertySchema)
        }

        return .object(result)
    }

    private static func decodeProperty(
        content: GeneratedContent,
        propertyName: String,
        schemaObject: [String: JSONValue]
    ) -> JSONValue {
        let typeName = schemaObject["type"]?.asString

        if typeName == "object" {
            if let nested = try? content.value(GeneratedContent.self, forProperty: propertyName),
               let nestedSchema = schemaObject["properties"]?.asObject {
                let nestedRoot: [String: JSONValue] = ["properties": .object(nestedSchema)]
                return (try? decode(nested, schemaObject: nestedRoot)) ?? .null
            }
            return .null
        }

        if typeName == "array" {
            guard let items = schemaObject["items"], case .object(let itemSchema) = items else {
                return .array([])
            }

            let itemType = itemSchema["type"]?.asString ?? "string"
            switch itemType {
            case "object":
                guard let array = try? content.value([GeneratedContent].self, forProperty: propertyName) else {
                    return .array([])
                }
                let nestedRoot: [String: JSONValue] = ["properties": .object(itemSchema["properties"]?.asObject ?? [:])]
                let mapped = array.map { element in
                    (try? decode(element, schemaObject: nestedRoot)) ?? .null
                }
                return .array(mapped)
            case "string":
                let values = (try? content.value([String].self, forProperty: propertyName)) ?? []
                return .array(values.map(JSONValue.string))
            case "number":
                let values = (try? content.value([Double].self, forProperty: propertyName)) ?? []
                return .array(values.map(JSONValue.number))
            case "integer":
                let values = (try? content.value([Int].self, forProperty: propertyName)) ?? []
                return .array(values.map { .number(Double($0)) })
            case "boolean":
                let values = (try? content.value([Bool].self, forProperty: propertyName)) ?? []
                return .array(values.map(JSONValue.bool))
            default:
                return .array([])
            }
        }

        if let stringValue = try? content.value(String.self, forProperty: propertyName) {
            return .string(stringValue)
        }
        if let intValue = try? content.value(Int.self, forProperty: propertyName) {
            return .number(Double(intValue))
        }
        if let doubleValue = try? content.value(Double.self, forProperty: propertyName) {
            return .number(doubleValue)
        }
        if let boolValue = try? content.value(Bool.self, forProperty: propertyName) {
            return .bool(boolValue)
        }

        return .null
    }
}
#endif
