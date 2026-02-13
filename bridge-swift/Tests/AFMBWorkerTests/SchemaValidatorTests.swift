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
}
