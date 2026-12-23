"""Check a task body against the service definition before it is sent, the way the real client does.

botocore refuses a value of the wrong length or type before any call (it does not enforce patterns). The kit's
stand in does not. Running the same check here makes the stand in and the real client agree.
"""
from __future__ import annotations

import botocore.session
from botocore.validate import validate_parameters

SERVICE = "partnercentral-revenue-measurement"
_model = None


def check_task(body: dict) -> None:
    """Raise ValueError with the client's own words if the task body would be refused before sending."""
    global _model
    if _model is None:
        _model = botocore.session.get_session().get_service_model(SERVICE)
    try:
        validate_parameters(body, _model.operation_model("StartRevenueAttributionAllocationsTask").input_shape)
    except Exception as exc:
        raise ValueError(f"Refused before sending: {exc}") from None
