import logging

from app.logging_config import REQUEST_ID_CTX, JsonFormatter


def test_json_formatter_includes_request_id():
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello",
        args=(),
        exc_info=None,
    )
    token = REQUEST_ID_CTX.set("req-123")
    try:
        rendered = formatter.format(record)
    finally:
        REQUEST_ID_CTX.reset(token)
    assert '"request_id": "req-123"' in rendered
