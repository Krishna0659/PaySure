from typing import Any
from sqlalchemy import inspect


def response_data(value):
    """Read mapped columns before FastAPI sees an expired ORM instance.

    Commands commit before returning. Raw __dict__ serialization could otherwise
    produce {}. Relationships are deliberately excluded from this fallback.
    """
    if isinstance(value, dict): return {key: response_data(item) for key,item in value.items()}
    if isinstance(value, (list,tuple)): return [response_data(item) for item in value]
    state = inspect(value, raiseerr=False)
    if state is not None and hasattr(state, 'mapper'):
        return {column.key:getattr(value,column.key) for column in state.mapper.column_attrs}
    return value



def success_response(data: Any = None, message: str = "Success", status_code: int = 200) -> dict:
    """
    Wraps any data in a consistent success response shape.
    Every API endpoint returns this structure for predictability.
    """
    return {
        "success": True,
        "message": message,
        "data": response_data(data),
    }


def paginated_response(data: list, total: int, skip: int, limit: int) -> dict:
    """Returns a paginated response with metadata for list endpoints."""
    return {
        "success": True,
        "data": response_data(data),
        "pagination": {
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": (skip + limit) < total,
        },
    }