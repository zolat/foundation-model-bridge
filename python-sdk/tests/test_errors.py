from afmb.errors import ModelUnavailableError, error_from_payload


def test_error_mapping() -> None:
    err = error_from_payload(
        {
            "code": "MODEL_UNAVAILABLE",
            "message": "Missing model",
            "retryable": False,
            "details": {},
        }
    )
    assert isinstance(err, ModelUnavailableError)
    assert err.code == "MODEL_UNAVAILABLE"
