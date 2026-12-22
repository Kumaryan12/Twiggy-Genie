"""Privileged dispatch. Only an atomically claimed, authenticated decision enters here."""

from .store import vault


async def dispatch(commerce, approval):
    summary = approval.summary
    key = f"genie.decision.{approval.execution_key}"
    if approval.kind == "cancel":
        result = await commerce.call("cancel_order", {"order_id": summary["order_id"]})
        if "error" not in result and (
            result.get("status") != "CANCELLED"
            or result["order_id"] != summary["order_id"]
        ):
            return None
        return result
    if approval.kind in ("preference", "clear"):
        args = {"expected_version": summary["version"], "idempotency_key": key}
        if approval.kind == "preference":
            args[summary["field"]] = summary["proposed"]
            return await commerce.call("update_cart_constraints", args)
        return await commerce.call("clear_cart", args)
    token = vault.decrypt(approval.protected).decode()
    result = await commerce.call(
        "place_order", {"confirmation_id": token, "idempotency_key": key}
    )
    if "error" in result:
        return result
    if any(
        summary[k] != result.get(k)
        for k in ("cart_id", "cart_version", "total_paise", "items", "restaurant_id")
    ):
        return None
    if result.get("outcome") == "additional_confirmation_required":
        if (
            approval.kind != "purchase"
            or result.get("order_created") is not False
            or result.get("order_id")
            or not result.get("confirmation_id")
            or result["expires_at"] != summary["expires_at"]
        ):
            return None
    elif (
        result.get("outcome") != "PLACED"
        or result.get("status") != "PLACED"
        or not result.get("order_id")
        or (summary["total_paise"] > 200000 and approval.kind != "additional")
    ):
        return None
    return result
