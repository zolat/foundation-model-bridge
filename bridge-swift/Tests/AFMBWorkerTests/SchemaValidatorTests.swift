import XCTest
@testable import AFMBWorker

final class SchemaValidatorTests: XCTestCase {
    func testValidSchemaPasses() throws {
        let schema: JSONValue = .object([
            "type": .string("object"),
            "properties": .object([
                "name": .object(["type": .string("string")]),
                "age": .object(["type": .string("number")])
            ]),
            "required": .array([.string("name")])
        ])

        XCTAssertNoThrow(try SchemaValidator.validate(schema))
    }

    func testUnsupportedKeywordFails() throws {
        let schema: JSONValue = .object([
            "type": .string("object"),
            "oneOf": .array([])
        ])

        XCTAssertThrowsError(try SchemaValidator.validate(schema))
    }

    func testSynthesizeObject() throws {
        let schema: JSONValue = .object([
            "type": .string("object"),
            "properties": .object([
                "title": .object(["type": .string("string")]),
                "count": .object(["type": .string("number")])
            ])
        ])

        let value = try SchemaValidator.synthesizeObject(from: schema)
        guard case .object(let object) = value else {
            XCTFail("Expected object")
            return
        }
        XCTAssertEqual(object["title"], .string("example"))
        XCTAssertEqual(object["count"], .number(0))
    }

    func testNormalizeDropsMetadataKeywords() throws {
        let schema: JSONValue = .object([
            "$schema": .string("https://json-schema.org/draft/2020-12/schema"),
            "title": .string("Invoice"),
            "type": .string("object"),
            "additionalProperties": .bool(false),
            "properties": .object([
                "vendor": .object([
                    "type": .string("string"),
                    "title": .string("Vendor")
                ])
            ])
        ])

        let normalized = try SchemaValidator.normalize(schema)
        XCTAssertNoThrow(try SchemaValidator.validate(normalized))
        guard case .object(let object) = normalized else {
            XCTFail("Expected object")
            return
        }
        XCTAssertNil(object["$schema"])
        XCTAssertNil(object["title"])
        XCTAssertNil(object["additionalProperties"])
        XCTAssertNotNil(object["properties"])
    }

    func testNormalizeResolvesLocalRef() throws {
        let schema: JSONValue = .object([
            "$defs": .object([
                "Invoice": .object([
                    "type": .string("object"),
                    "properties": .object([
                        "total": .object(["type": .string("number")])
                    ])
                ])
            ]),
            "$ref": .string("#/$defs/Invoice")
        ])

        let normalized = try SchemaValidator.normalize(schema)
        XCTAssertNoThrow(try SchemaValidator.validate(normalized))
        let value = try SchemaValidator.synthesizeObject(from: normalized)
        guard case .object(let object) = value else {
            XCTFail("Expected object")
            return
        }
        XCTAssertEqual(object["total"], .number(0))
    }

    func testValidateGeneratedValueNestedStructurePasses() throws {
        let schema: JSONValue = .object([
            "type": .string("object"),
            "properties": .object([
                "user": .object([
                    "type": .string("object"),
                    "properties": .object([
                        "name": .object([
                            "type": .string("string"),
                            "minLength": .number(2)
                        ]),
                        "age": .object([
                            "type": .string("integer"),
                            "minimum": .number(0)
                        ])
                    ]),
                    "required": .array([.string("name")])
                ]),
                "tags": .object([
                    "type": .string("array"),
                    "items": .object(["type": .string("string")])
                ])
            ]),
            "required": .array([.string("user")])
        ])

        let value: JSONValue = .object([
            "user": .object([
                "name": .string("Ada"),
                "age": .number(34)
            ]),
            "tags": .array([.string("swift"), .string("ml")])
        ])

        XCTAssertNoThrow(try SchemaValidator.validateGeneratedValue(value, against: schema))
    }

    func testValidateGeneratedValueMissingRequiredFails() throws {
        let schema: JSONValue = .object([
            "type": .string("object"),
            "properties": .object([
                "answer": .object(["type": .string("string")])
            ]),
            "required": .array([.string("answer")])
        ])

        let value: JSONValue = .object([:])
        XCTAssertThrowsError(try SchemaValidator.validateGeneratedValue(value, against: schema))
    }

    func testValidateGeneratedValueConstraintFailureFails() throws {
        let schema: JSONValue = .object([
            "type": .string("object"),
            "properties": .object([
                "title": .object([
                    "type": .string("string"),
                    "minLength": .number(3)
                ]),
                "score": .object([
                    "type": .string("number"),
                    "minimum": .number(10)
                ])
            ]),
            "required": .array([.string("title"), .string("score")])
        ])

        let value: JSONValue = .object([
            "title": .string("ok"),
            "score": .number(5)
        ])

        XCTAssertThrowsError(try SchemaValidator.validateGeneratedValue(value, against: schema))
    }

    func testInvalidRequiredKeywordShapeFailsValidation() throws {
        let schema: JSONValue = .object([
            "type": .string("object"),
            "required": .string("name")
        ])

        XCTAssertThrowsError(try SchemaValidator.validate(schema))
    }
}
