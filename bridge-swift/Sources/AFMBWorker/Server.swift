import Foundation

actor StdoutWriter {
    private let encoder = JSONEncoder()

    func write<T: Encodable>(_ frame: T) {
        do {
            let data = try encoder.encode(frame)
            if let line = String(data: data, encoding: .utf8) {
                FileHandle.standardOutput.write((line + "\n").data(using: .utf8)!)
            }
        } catch {
            let fallback = "{\"jsonrpc\":\"2.0\",\"id\":null,\"error\":{\"code\":\"INTERNAL_ERROR\",\"message\":\"Encoding failure\",\"retryable\":false,\"details\":null}}\n"
            FileHandle.standardOutput.write(fallback.data(using: .utf8)!)
        }
    }
}

actor JSONRPCServer {
    private let decoder = JSONDecoder()
    private let provider: any ModelProvider
    private let writer: StdoutWriter
    private var shuttingDown = false

    init(provider: any ModelProvider, writer: StdoutWriter) {
        self.provider = provider
        self.writer = writer
    }

    func processLine(_ line: String) async {
        guard !line.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            return
        }

        var requestID: RPCID?
        do {
            guard let data = line.data(using: .utf8) else {
                throw AFMBError.invalidRequest("Request is not UTF-8")
            }

            let request = try decoder.decode(JSONRPCRequest.self, from: data)
            requestID = request.id
            let response = try await handle(request)
            await writer.write(response)
        } catch let afmbError as AFMBError {
            let response = JSONRPCResponse(
                id: requestID,
                result: nil,
                error: RPCErrorPayload(
                    code: afmbError.code,
                    message: afmbError.message,
                    retryable: afmbError.retryable,
                    details: nil
                )
            )
            await writer.write(response)
        } catch {
            let response = JSONRPCResponse(
                id: requestID,
                result: nil,
                error: RPCErrorPayload(
                    code: "INTERNAL_ERROR",
                    message: "Unhandled error: \(error.localizedDescription)",
                    retryable: true,
                    details: nil
                )
            )
            await writer.write(response)
        }
    }

    private func handle(_ request: JSONRPCRequest) async throws -> JSONRPCResponse {
        if shuttingDown && request.method != "shutdown" {
            throw AFMBError.workerShuttingDown
        }

        switch request.method {
        case "initialize":
            return JSONRPCResponse(
                id: request.id,
                result: .object([
                    "protocol_version": .string("1"),
                    "capabilities": .object([
                        "structured_outputs": .bool(true),
                        "streaming": .bool(true),
                        "tags": .bool(true)
                    ])
                ]),
                error: nil
            )

        case "list_models":
            let models = await provider.listModels()
            return JSONRPCResponse(
                id: request.id,
                result: .object([
                    "models": .array(models.map { descriptor in
                        .object([
                            "id": .string(descriptor.id),
                            "display_name": .string(descriptor.displayName),
                            "structured": .bool(descriptor.structured)
                        ])
                    })
                ]),
                error: nil
            )

        case "generate":
            let params: GenerateParams = try decodeParams(request.params)
            let result = try await provider.generate(params)
            return JSONRPCResponse(
                id: request.id,
                result: .object([
                    "text": .string(result.text),
                    "model": .string(result.model),
                    "usage": .object([
                        "prompt_tokens": .number(Double(result.usage.promptTokens)),
                        "completion_tokens": .number(Double(result.usage.completionTokens))
                    ]),
                    "tags": result.tags.map(JSONValue.object) ?? .null
                ]),
                error: nil
            )

        case "generate_structured":
            let params: StructuredGenerateParams = try decodeParams(request.params)
            let result = try await provider.generateStructured(params)
            return JSONRPCResponse(
                id: request.id,
                result: .object([
                    "object": result.object,
                    "model": .string(result.model),
                    "usage": .object([
                        "prompt_tokens": .number(Double(result.usage.promptTokens)),
                        "completion_tokens": .number(Double(result.usage.completionTokens))
                    ]),
                    "tags": result.tags.map(JSONValue.object) ?? .null
                ]),
                error: nil
            )

        case "stream_generate":
            let params: GenerateParams = try decodeParams(request.params)
            guard let requestID = request.id else {
                throw AFMBError.invalidRequest("stream_generate requires id")
            }
            let result = try await provider.streamGenerate(params) { [writer] event in
                await writer.write(StreamNotification(params: StreamEventEnvelope(requestID: requestID, event: event)))
            }
            return JSONRPCResponse(
                id: request.id,
                result: .object([
                    "text": .string(result.text),
                    "model": .string(result.model),
                    "usage": .object([
                        "prompt_tokens": .number(Double(result.usage.promptTokens)),
                        "completion_tokens": .number(Double(result.usage.completionTokens))
                    ]),
                    "tags": result.tags.map(JSONValue.object) ?? .null
                ]),
                error: nil
            )

        case "stream_generate_structured":
            let params: StructuredGenerateParams = try decodeParams(request.params)
            guard let requestID = request.id else {
                throw AFMBError.invalidRequest("stream_generate_structured requires id")
            }
            let result = try await provider.streamGenerateStructured(params) { [writer] event in
                await writer.write(StreamNotification(params: StreamEventEnvelope(requestID: requestID, event: event)))
            }
            return JSONRPCResponse(
                id: request.id,
                result: .object([
                    "object": result.object,
                    "model": .string(result.model),
                    "usage": .object([
                        "prompt_tokens": .number(Double(result.usage.promptTokens)),
                        "completion_tokens": .number(Double(result.usage.completionTokens))
                    ]),
                    "tags": result.tags.map(JSONValue.object) ?? .null
                ]),
                error: nil
            )

        case "shutdown":
            shuttingDown = true
            return JSONRPCResponse(
                id: request.id,
                result: .object(["ok": .bool(true)]),
                error: nil
            )

        default:
            throw AFMBError.methodNotFound("Unknown method: \(request.method)")
        }
    }

    private func decodeParams<T: Decodable>(_ params: JSONValue?) throws -> T {
        guard let params else {
            throw AFMBError.invalidRequest("Missing params")
        }

        let object = params.toAny()
        guard JSONSerialization.isValidJSONObject(object) else {
            throw AFMBError.invalidRequest("Params are not a valid JSON object")
        }

        let data = try JSONSerialization.data(withJSONObject: object)
        do {
            return try decoder.decode(T.self, from: data)
        } catch {
            throw AFMBError.invalidRequest("Failed to decode params: \(error.localizedDescription)")
        }
    }
}
