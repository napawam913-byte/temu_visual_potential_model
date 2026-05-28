from __future__ import annotations


class HumanRPAError(RuntimeError):
    pass


class HumanVerificationRequired(HumanRPAError):
    pass


class ActionFailed(HumanRPAError):
    pass
