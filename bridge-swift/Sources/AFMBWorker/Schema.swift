import Foundation

enum AFMBError: Error, Sendable {
    case invalidRequest(String)
    case methodNotFound(String)
    case internalError(String)
    case modelUnavailable(String)
    case generationFailed(String)
    case schemaInvalid(String)
    case schemaUnsupportedKeyword(String)
    case workerShuttingDown

    var code: String {
        switch self {
        case .invalidRequest: return "INVALID_REQUEST"
        case .methodNotFound: return "METHOD_NOT_FOUND"
        case .internalError: return "INTERNAL_ERROR"
        case .modelUnavailable: return "MODEL_UNAVAILABLE"
        case .generationFailed: return "GENERATION_FAILED"
        case .schemaInvalid: return "SCHEMA_INVALID"
        case .schemaUnsupportedKeyword: return "SCHEMA_UNSUPPORTED_KEYWORD"
        case .workerShuttingDown: return "WORKER_SHUTTING_DOWN"
        }
    }

    var message: String {
        switch self {
        case .invalidRequest(let msg),
             .methodNotFound(let msg),
             .internalError(let msg),
             .modelUnavailable(let msg),
             .generationFailed(let msg),
             .schemaInvalid(let msg),
             .schemaUnsupportedKeyword(let msg):
            return msg
        case .workerShuttingDown:
            return "Worker is shutting down"
        }
    }

    var retryable: Bool {
        switch self {
        case .generationFailed, .internalError:
            return true
        default:
            return false
        }
    }
}

struct SchemaValidator {
    private static let allowedKeywords: Set<String> = [
        "type", "properties", "required", "items", "enum", "const", "description",
        "minimum", "maximum", "minLength", "maxLength"
    ]
    private static let ignoredKeywords: Set<String> = [
        "$schema", "$id", "title", "default", "examples", "additionalProperties", "format"
    ]
    private static let resolverKeywords: Set<String> = ["$ref", "$defs", "definitions", "anyOf", "oneOf"]

    static func normalize(_ schema: JSONValue) throws -> JSONValue {
        guard case .object(let root) = schema else {
            throw AFMBError.schemaInvalid("Schema root must be an object")
        }
        return try normalizeObject(root, root: root)
    }

    static func validate(_ schema: JSONValue) throws {
        guard case .object(let obj) = schema else {
            throw AFMBError.schemaInvalid("Schema root must be an object")
        }
        try validateObject(obj)
    }

    private static func validateObject(_ object: [String: JSONValue]) throws {
        for key in object.keys {
            if !allowedKeywords.contains(key) {
                throw AFMBError.schemaUnsupportedKeyword("Unsupported keyword: \(key)")
            }
        }

        if let properties = object["properties"] {
            guard case .object(let propertyMap) = properties else {
                throw AFMBError.schemaInvalid("properties must be an object")
            }
            for (_, value) in propertyMap {
                guard case .object(let child) = value else {
                    throw AFMBError.schemaInvalid("property schema must be an object")
                }
                try validateObject(child)
            }
        }

        if let items = object["items"] {
            guard case .object(let itemSchema) = items else {
                throw AFMBError.schemaInvalid("items must be an object")
            }
            try validateObject(itemSchema)
        }
    }

    static func synthesizeObject(from schema: JSONValue) throws -> JSONValue {
        guard case .object(let objectSchema) = schema else {
            throw AFMBError.schemaInvalid("Schema root must be an object")
        }
        return try synthesizeValue(from: objectSchema)
    }

    private static func normalizeObject(
        _ object: [String: JSONValue],
        root: [String: JSONValue]
    ) throws -> JSONValue {
        if let ref = object["$ref"]?.asString {
            let resolved = try resolveRef(ref, root: root)
            guard case .object(let resolvedObject) = resolved else {
                throw AFMBError.schemaInvalid("Resolved reference must be an object")
            }
            return try normalizeObject(resolvedObject, root: root)
        }

        if let union = object["anyOf"] ?? object["oneOf"] {
            let picked = try pickNullableUnion(union)
            guard case .object(let pickedObject) = picked else {
                throw AFMBError.schemaInvalid("Union branch must be an object")
            }
            return try normalizeObject(pickedObject, root: root)
        }

        var normalized: [String: JSONValue] = [:]
        for (key, value) in object {
            if key == "properties" {
                guard case .object(let propertyMap) = value else {
                    throw AFMBError.schemaInvalid("properties must be an object")
                }
                var normalizedProperties: [String: JSONValue] = [:]
                for (propertyName, propertySchema) in propertyMap {
                    guard case .object(let child) = propertySchema else {
                        throw AFMBError.schemaInvalid("property schema must be an object")
                    }
                    normalizedProperties[propertyName] = try normalizeObject(child, root: root)
                }
                normalized[key] = .object(normalizedProperties)
                continue
            }

            if key == "items" {
                guard case .object(let itemSchema) = value else {
                    throw AFMBError.schemaInvalid("items must be an object")
                }
                normalized[key] = try normalizeObject(itemSchema, root: root)
                continue
            }

            if key == "type", case .array(let typeArray) = value {
                let nonNullTypes = typeArray.compactMap { $0.asString }.filter { $0 != "null" }
                if nonNullTypes.count == 1, let first = nonNullTypes.first {
                    normalized[key] = .string(first)
                    continue
                }
                throw AFMBError.schemaUnsupportedKeyword("Unsupported union type in type array")
            }

            if allowedKeywords.contains(key) {
                normalized[key] = value
                continue
            }
            if ignoredKeywords.contains(key) || resolverKeywords.contains(key) {
                continue
            }

            throw AFMBError.schemaUnsupportedKeyword("Unsupported keyword: \(key)")
        }

        if normalized["type"] == nil, normalized["properties"] != nil {
            normalized["type"] = .string("object")
        }

        return .object(normalized)
    }

    private static func pickNullableUnion(_ value: JSONValue) throws -> JSONValue {
        guard case .array(let options) = value else {
            throw AFMBError.schemaInvalid("Union value must be an array")
        }

        var nonNullCandidates: [JSONValue] = []
        for option in options {
            guard case .object(let optionObject) = option else {
                continue
            }
            if optionObject["type"]?.asString == "null" {
                continue
            }
            if optionObject["const"] == .null {
                continue
            }
            nonNullCandidates.append(option)
        }

        if nonNullCandidates.count == 1, let first = nonNullCandidates.first {
            return first
        }
        if nonNullCandidates.isEmpty {
            return .object(["type": .string("string")])
        }

        throw AFMBError.schemaUnsupportedKeyword("Unsupported anyOf/oneOf union shape")
    }

    private static func resolveRef(_ ref: String, root: [String: JSONValue]) throws -> JSONValue {
        guard ref.hasPrefix("#/") else {
            throw AFMBError.schemaUnsupportedKeyword("Only local $ref values are supported")
        }

        let path = ref.dropFirst(2).split(separator: "/").map(String.init)
        guard !path.isEmpty else {
            throw AFMBError.schemaInvalid("Invalid $ref path")
        }

        var current: JSONValue = .object(root)
        for segment in path {
            guard case .object(let obj) = current, let next = obj[segment] else {
                throw AFMBError.schemaInvalid("Unresolvable $ref: \(ref)")
            }
            current = next
        }
        return current
    }

    private static func synthesizeValue(from schema: [String: JSONValue]) throws -> JSONValue {
        if let constValue = schema["const"] {
            return constValue
        }
        if let enumValues = schema["enum"]?.asArray, let first = enumValues.first {
            return first
        }

        let schemaType = schema["type"]?.asString ?? "object"
        switch schemaType {
        case "object":
            var result: [String: JSONValue] = [:]
            if let properties = schema["properties"]?.asObject {
                for (key, propertySchema) in properties {
                    guard case .object(let propertyObject) = propertySchema else {
                        throw AFMBError.schemaInvalid("Property \(key) schema must be object")
                    }
                    result[key] = try synthesizeValue(from: propertyObject)
                }
            }
            return .object(result)
        case "array":
            if let items = schema["items"], case .object(let itemSchema) = items {
                return .array([try synthesizeValue(from: itemSchema)])
            }
            return .array([])
        case "string":
            return .string("example")
        case "number", "integer":
            return .number(0)
        case "boolean":
            return .bool(true)
        default:
            throw AFMBError.schemaInvalid("Unsupported type: \(schemaType)")
        }
    }
}
