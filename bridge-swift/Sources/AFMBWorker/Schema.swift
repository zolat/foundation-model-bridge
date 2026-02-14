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
    private static let supportedTypes: Set<String> = ["object", "array", "string", "number", "integer", "boolean"]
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

        if let typeValue = object["type"]?.asString, !supportedTypes.contains(typeValue) {
            throw AFMBError.schemaInvalid("Unsupported type: \(typeValue)")
        }

        if let requiredValue = object["required"] {
            guard case .array(let requiredArray) = requiredValue else {
                throw AFMBError.schemaInvalid("required must be an array")
            }
            for key in requiredArray {
                guard key.asString != nil else {
                    throw AFMBError.schemaInvalid("required must contain only string property names")
                }
            }
        }

        if let minimum = object["minimum"]?.asDouble,
           let maximum = object["maximum"]?.asDouble,
           minimum > maximum {
            throw AFMBError.schemaInvalid("minimum cannot be greater than maximum")
        }

        if let minLength = object["minLength"] {
            _ = try parseNonNegativeInteger(keyword: "minLength", value: minLength)
        }
        if let maxLength = object["maxLength"] {
            _ = try parseNonNegativeInteger(keyword: "maxLength", value: maxLength)
        }
        if let minLength = object["minLength"], let maxLength = object["maxLength"] {
            let minValue = try parseNonNegativeInteger(keyword: "minLength", value: minLength)
            let maxValue = try parseNonNegativeInteger(keyword: "maxLength", value: maxLength)
            if minValue > maxValue {
                throw AFMBError.schemaInvalid("minLength cannot be greater than maxLength")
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

            if let required = object["required"]?.asArray {
                let propertyKeys = Set(propertyMap.keys)
                for key in required.compactMap(\.asString) where !propertyKeys.contains(key) {
                    throw AFMBError.schemaInvalid("required contains unknown property: \(key)")
                }
            }
        }

        if let items = object["items"] {
            guard case .object(let itemSchema) = items else {
                throw AFMBError.schemaInvalid("items must be an object")
            }
            try validateObject(itemSchema)
        }
    }

    static func validateGeneratedValue(_ value: JSONValue, against schema: JSONValue) throws {
        guard case .object(let schemaObject) = schema else {
            throw AFMBError.schemaInvalid("Schema root must be an object")
        }
        try validateValue(value, schemaObject: schemaObject, path: "$")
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

    private static func validateValue(
        _ value: JSONValue,
        schemaObject: [String: JSONValue],
        path: String
    ) throws {
        if let constValue = schemaObject["const"], value != constValue {
            throw AFMBError.schemaInvalid("Value at \(path) does not match const")
        }

        if let enumValues = schemaObject["enum"]?.asArray, !enumValues.contains(value) {
            throw AFMBError.schemaInvalid("Value at \(path) does not match enum")
        }

        let explicitType = schemaObject["type"]?.asString
        if explicitType == nil,
           schemaObject["properties"] == nil,
           schemaObject["items"] == nil {
            return
        }

        let inferredType: String
        if let explicitType {
            inferredType = explicitType
        } else if schemaObject["properties"] != nil {
            inferredType = "object"
        } else if schemaObject["items"] != nil {
            inferredType = "array"
        } else {
            inferredType = "object"
        }

        switch inferredType {
        case "object":
            guard case .object(let objectValue) = value else {
                throw AFMBError.schemaInvalid("Expected object at \(path)")
            }

            let properties = schemaObject["properties"]?.asObject ?? [:]
            let requiredKeys = Set(requiredPropertyNames(from: schemaObject))

            for key in requiredKeys {
                guard let fieldValue = objectValue[key], fieldValue != .null else {
                    throw AFMBError.schemaInvalid("Missing required property \(path).\(key)")
                }
            }

            for (propertyName, propertySchemaValue) in properties {
                guard case .object(let propertySchema) = propertySchemaValue else {
                    throw AFMBError.schemaInvalid("Property schema for \(propertyName) must be an object")
                }
                guard let propertyValue = objectValue[propertyName] else {
                    continue
                }
                if propertyValue == .null {
                    if requiredKeys.contains(propertyName) {
                        throw AFMBError.schemaInvalid("Required property \(path).\(propertyName) is null")
                    }
                    continue
                }
                try validateValue(
                    propertyValue,
                    schemaObject: propertySchema,
                    path: "\(path).\(propertyName)"
                )
            }

        case "array":
            guard case .array(let arrayValue) = value else {
                throw AFMBError.schemaInvalid("Expected array at \(path)")
            }
            guard let items = schemaObject["items"], case .object(let itemSchema) = items else {
                throw AFMBError.schemaInvalid("items must be an object")
            }
            for (index, element) in arrayValue.enumerated() {
                try validateValue(
                    element,
                    schemaObject: itemSchema,
                    path: "\(path)[\(index)]"
                )
            }

        case "string":
            guard case .string(let stringValue) = value else {
                throw AFMBError.schemaInvalid("Expected string at \(path)")
            }
            if let minLength = schemaObject["minLength"] {
                let min = try parseNonNegativeInteger(keyword: "minLength", value: minLength)
                if stringValue.count < min {
                    throw AFMBError.schemaInvalid("String at \(path) shorter than minLength \(min)")
                }
            }
            if let maxLength = schemaObject["maxLength"] {
                let max = try parseNonNegativeInteger(keyword: "maxLength", value: maxLength)
                if stringValue.count > max {
                    throw AFMBError.schemaInvalid("String at \(path) longer than maxLength \(max)")
                }
            }

        case "number":
            guard case .number(let numberValue) = value else {
                throw AFMBError.schemaInvalid("Expected number at \(path)")
            }
            try validateNumericBounds(numberValue, schemaObject: schemaObject, path: path)

        case "integer":
            guard case .number(let numberValue) = value else {
                throw AFMBError.schemaInvalid("Expected integer at \(path)")
            }
            if numberValue.rounded(.towardZero) != numberValue {
                throw AFMBError.schemaInvalid("Expected integer at \(path)")
            }
            try validateNumericBounds(numberValue, schemaObject: schemaObject, path: path)

        case "boolean":
            guard case .bool = value else {
                throw AFMBError.schemaInvalid("Expected boolean at \(path)")
            }

        default:
            throw AFMBError.schemaInvalid("Unsupported type: \(inferredType)")
        }
    }

    private static func requiredPropertyNames(from schemaObject: [String: JSONValue]) -> [String] {
        guard let required = schemaObject["required"]?.asArray else {
            return []
        }
        return required.compactMap(\.asString)
    }

    private static func validateNumericBounds(
        _ value: Double,
        schemaObject: [String: JSONValue],
        path: String
    ) throws {
        if let minimum = schemaObject["minimum"]?.asDouble, value < minimum {
            throw AFMBError.schemaInvalid("Number at \(path) below minimum \(minimum)")
        }
        if let maximum = schemaObject["maximum"]?.asDouble, value > maximum {
            throw AFMBError.schemaInvalid("Number at \(path) above maximum \(maximum)")
        }
    }

    private static func parseNonNegativeInteger(keyword: String, value: JSONValue) throws -> Int {
        guard case .number(let numericValue) = value else {
            throw AFMBError.schemaInvalid("\(keyword) must be a number")
        }
        guard numericValue >= 0 else {
            throw AFMBError.schemaInvalid("\(keyword) must be non-negative")
        }
        guard numericValue.rounded(.towardZero) == numericValue else {
            throw AFMBError.schemaInvalid("\(keyword) must be an integer")
        }
        return Int(numericValue)
    }
}
