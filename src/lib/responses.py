"""Lambda → API Gateway response helpers."""
import json
from decimal import Decimal


class _DecimalEncoder(json.JSONEncoder):
    """DynamoDB returns numbers as Decimal; make them JSON-friendly."""

    def default(self, o):
        if isinstance(o, Decimal):
            return int(o) if o % 1 == 0 else float(o)
        if isinstance(o, set):
            return sorted(o)
        return super().default(o)


def _response(status: int, body):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body, cls=_DecimalEncoder),
    }


def ok(body):
    return _response(200, body)


def created(body):
    return _response(201, body)


def no_content():
    return {"statusCode": 204, "headers": {}, "body": ""}


def bad_request(message: str, **extra):
    return _response(400, {"error": message, **extra})


def not_found(message: str = "Not found"):
    return _response(404, {"error": message})


def server_error(message: str = "Internal server error"):
    return _response(500, {"error": message})
