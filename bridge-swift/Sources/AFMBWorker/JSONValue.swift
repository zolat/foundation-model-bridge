import Foundation

enum JSONValue: Codable, Sendable, Equatable {
    case object([String: JSONValue])
    case array([JSONValue])
    case string(String)
    case number(Double)
    case bool(Bool)
    case null

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() {
            self = .null
        } else if let obj = try? container.decode([String: JSONValue].self) {
            self = .object(obj)
        } else if let arr = try? container.decode([JSONValue].self) {
            self = .array(arr)
        } else if let str = try? container.decode(String.self) {
            self = .string(str)
        } else if let intVal = try? container.decode(Int.self) {
            self = .number(Double(intVal))
        } else if let doubleVal = try? container.decode(Double.self) {
            self = .number(doubleVal)
        } else if let boolVal = try? container.decode(Bool.self) {
            self = .bool(boolVal)
        } else {
            throw DecodingError.typeMismatch(
                JSONValue.self,
                .init(codingPath: decoder.codingPath, debugDescription: "Unsupported JSON value")
            )
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .object(let obj): try container.encode(obj)
        case .array(let arr): try container.encode(arr)
        case .string(let str): try container.encode(str)
        case .number(let num):
            if floor(num) == num {
                try container.encode(Int(num))
            } else {
                try container.encode(num)
            }
        case .bool(let val): try container.encode(val)
        case .null: try container.encodeNil()
        }
    }

    var asObject: [String: JSONValue]? {
        if case .object(let obj) = self { return obj }
        return nil
    }

    var asArray: [JSONValue]? {
        if case .array(let arr) = self { return arr }
        return nil
    }

    var asString: String? {
        if case .string(let str) = self { return str }
        return nil
    }

    var asDouble: Double? {
        if case .number(let num) = self { return num }
        return nil
    }

    var asBool: Bool? {
        if case .bool(let val) = self { return val }
        return nil
    }

    func toAny() -> Any {
        switch self {
        case .object(let obj):
            return obj.mapValues { $0.toAny() }
        case .array(let arr):
            return arr.map { $0.toAny() }
        case .string(let str):
            return str
        case .number(let num):
            return num
        case .bool(let val):
            return val
        case .null:
            return NSNull()
        }
    }
}

extension JSONValue {
    static func from(any: Any) -> JSONValue {
        switch any {
        case let dict as [String: Any]:
            return .object(dict.mapValues { JSONValue.from(any: $0) })
        case let arr as [Any]:
            return .array(arr.map { JSONValue.from(any: $0) })
        case let str as String:
            return .string(str)
        case let num as NSNumber:
            if CFGetTypeID(num) == CFBooleanGetTypeID() {
                return .bool(num.boolValue)
            }
            return .number(num.doubleValue)
        default:
            return .null
        }
    }
}
