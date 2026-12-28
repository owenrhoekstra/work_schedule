"""Map schedule.errors domain exceptions onto HTTP responses.

Registered once from register_routers(). Response shapes:

  FieldError -> 422 {"detail": [{"type", "loc": ["body","payload",<field>], "msg"}]}
                (identical to Ninja's own validation errors, so the SPA's
                one parser handles both)
  RuleError  -> <status> {"detail": "<message>"}   (same body as HttpError)
"""

from ninja import NinjaAPI

from schedule.errors import FieldError, RuleError


def register_error_handlers(api: NinjaAPI) -> None:
    @api.exception_handler(FieldError)
    def _field_error(request, exc: FieldError):
        return api.create_response(
            request,
            {
                "detail": [
                    {
                        "type": "value_error",
                        "loc": ["body", "payload", exc.field],
                        "msg": exc.message,
                    }
                ]
            },
            status=422,
        )

    @api.exception_handler(RuleError)
    def _rule_error(request, exc: RuleError):
        return api.create_response(request, {"detail": exc.message}, status=exc.status)
