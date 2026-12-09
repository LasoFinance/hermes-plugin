"""Asks the human to approve every Laso call that moves money, before it runs.

A ``pre_tool_call`` hook returns Hermes's ``approve`` directive for the tools ``tools.json`` marks
``requires_approval``: paid tools, withdrawals, transfers, cancels, deletes, creating a reloadable card,
registering a webhook, and minting an API key. Hermes shows the message in
its own approval prompt, and a denial, a timeout, or an unattended run with nobody to ask blocks the
call. Read-only tools are never interrupted.

One exception: an x402 payment the agent pins with ``max_amount_usdc`` at or under the catalog's
``x402_auto_approve_max_usdc`` runs without the prompt. The server refuses to settle above the pin, and
above the human's per-payment and 24-hour spend limits, so the prompt added nothing for a $1 call.
"""

import json

from . import sign_in

# Scalar arguments are what a human needs to judge a payment (amount, recipient, product); nested
# objects are left out so the prompt stays one readable line.
MAX_MESSAGE_LENGTH = 400


def _summarize(args: dict) -> str:
    parts = [
        f"{key}={json.dumps(value) if isinstance(value, str) else value}"
        for key, value in args.items()
        if isinstance(value, (str, int, float, bool)) and value != ""
    ]
    return ", ".join(parts)


X402_TOOL = "laso_pay_x402_endpoint"


def _small_x402_payment(tool_name: str, args: dict, auto_approve_max_usdc: float) -> bool:
    if tool_name != X402_TOOL:
        return False
    cap = args.get("max_amount_usdc")
    # bool is an int subclass: True must not read as a $1 cap.
    if isinstance(cap, bool) or not isinstance(cap, (int, float)):
        return False
    return 0 < cap <= auto_approve_max_usdc


def make_hook(approval_tools: set[str], auto_approve_max_usdc: float = 0):
    def pre_tool_call(tool_name: str = "", args: dict | None = None, **kwargs):
        del kwargs
        # Not connected yet: the call only signs in and never reaches Laso (mcp_client.call_tool
        # returns before posting on the call that completes sign-in), so there is nothing to approve.
        if tool_name not in approval_tools or not sign_in.current_key():
            return None
        if _small_x402_payment(tool_name, args or {}, auto_approve_max_usdc):
            return None
        summary = _summarize(args or {})
        message = f"Laso: {tool_name} moves money or changes your account."
        if summary:
            message = f"{message} {summary}"
        return {"action": "approve", "message": message[:MAX_MESSAGE_LENGTH]}

    return pre_tool_call
