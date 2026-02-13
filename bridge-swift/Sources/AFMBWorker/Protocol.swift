import Foundation

enum RPCID: Codable, Sendable, Hashable {
    case string(String)
    case int(Int)

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if let str = try? container.decode(String.self) {
            self = .string(str)
        } else if let intVal = try? container.decode(Int.self) {
            self = .int(intVal)
        } else {
            throw DecodingError.typeMismatch(
                RPCID.self,
                .init(codingPath: decoder.codingPath, debugDescription: "id must be string or int")
            )
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .string(let value): try container.encode(value)
        case .int(let value): try container.encode(value)
        }
    }

    var stringValue: String {
        switch self {
        case .string(let value): return value
        case .int(let value): return String(value)
        }
    }
}

struct JSONRPCRequest: Decodable, Sendable {
    let jsonrpc: String
    let id: RPCID?
    let method: String
    let params: JSONValue?
}

struct JSONRPCResponse: Encodable, Sendable {
    let jsonrpc: String = "2.0"
    let id: RPCID?
    let result: JSONValue?
    let error: RPCErrorPayload?
}

struct RPCErrorPayload: Encodable, Sendable {
    let code: String
    let message: String
    let retryable: Bool
    let details: JSONValue?
}

struct StreamNotification: Encodable, Sendable {
    let jsonrpc: String = "2.0"
    let method: String = "stream_event"
    let params: StreamEventEnvelope
}

struct StreamEventEnvelope: Encodable, Sendable {
    let requestID: RPCID
    let event: StreamEvent

    enum CodingKeys: String, CodingKey {
        case requestID = "request_id"
        case event
    }
}

struct StreamEvent: Encodable, Sendable {
    let type: String
    let payload: JSONValue?
}

struct GenerateParams: Codable, Sendable {
    let prompt: String
    let system: String?
    let model: String?
    let temperature: Double?
    let maxTokens: Int?
    let tags: [String: JSONValue]?

    enum CodingKeys: String, CodingKey {
        case prompt
        case system
        case model
        case temperature
        case maxTokens = "max_tokens"
        case tags
    }
}

struct StructuredGenerateParams: Codable, Sendable {
    let prompt: String
    let system: String?
    let model: String?
    let temperature: Double?
    let maxTokens: Int?
    let tags: [String: JSONValue]?
    let schema: JSONValue

    enum CodingKeys: String, CodingKey {
        case prompt
        case system
        case model
        case temperature
        case maxTokens = "max_tokens"
        case tags
        case schema
    }
}

struct Usage: Codable, Sendable {
    let promptTokens: Int
    let completionTokens: Int

    enum CodingKeys: String, CodingKey {
        case promptTokens = "prompt_tokens"
        case completionTokens = "completion_tokens"
    }
}

struct GenerateResult: Codable, Sendable {
    let text: String
    let model: String
    let usage: Usage
    let tags: [String: JSONValue]?
}

struct StructuredGenerateResult: Codable, Sendable {
    let object: JSONValue
    let model: String
    let usage: Usage
    let tags: [String: JSONValue]?
}

struct ModelDescriptor: Codable, Sendable {
    let id: String
    let displayName: String
    let structured: Bool

    enum CodingKeys: String, CodingKey {
        case id
        case displayName = "display_name"
        case structured
    }
}
