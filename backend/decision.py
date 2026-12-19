"""Rule-based credit decision: APPROVE / REVIEW / DECLINE. No LLM involved."""

from backend import config


def decline_reasons(m):
    """Return a message for every DECLINE rule that is triggered (empty list if none)."""
    reasons = []
    if m["dscr"] < config.DECLINE_DSCR_BELOW:
        reasons.append(f"DSCR {m['dscr']:.2f} is below {config.DECLINE_DSCR_BELOW:.2f}")
    if m["nsf_count"] >= config.DECLINE_NSF_AT_LEAST:
        reasons.append(f"NSF count {m['nsf_count']} is at or above {config.DECLINE_NSF_AT_LEAST}")
    if m["negative_balance_days"] > config.DECLINE_NEGATIVE_DAYS_ABOVE:
        reasons.append(f"Negative balance days {m['negative_balance_days']} "
                       f"is above {config.DECLINE_NEGATIVE_DAYS_ABOVE}")
    return reasons


def approve_checks(m):
    """Return (passed, pass_message, fail_message) for each APPROVE rule."""
    dscr, nsf = m["dscr"], m["nsf_count"]
    vol, neg = m["revenue_volatility"], m["negative_balance_days"]
    min_dscr = config.APPROVE_DSCR_AT_LEAST
    max_nsf = config.APPROVE_NSF_AT_MOST
    max_vol = config.APPROVE_VOLATILITY_BELOW
    max_neg = config.APPROVE_NEGATIVE_DAYS_AT_MOST
    return [
        (dscr >= min_dscr,
         f"DSCR {dscr:.2f} is at or above {min_dscr:.2f}",
         f"DSCR {dscr:.2f} is below {min_dscr:.2f}"),
        (nsf <= max_nsf,
         f"NSF count {nsf} is at most {max_nsf}",
         f"NSF count {nsf} is above {max_nsf}"),
        (vol < max_vol,
         f"Revenue volatility {vol:.2f} is below {max_vol:.2f}",
         f"Revenue volatility {vol:.2f} is at or above {max_vol:.2f}"),
        (neg <= max_neg,
         f"Negative balance days {neg} is at most {max_neg}",
         f"Negative balance days {neg} is above {max_neg}"),
    ]


def make_decision(metrics):
    """Apply the credit rules to the metrics dict and explain the result."""
    # 1. Any hard-stop rule -> DECLINE
    reasons = decline_reasons(metrics)
    if reasons:
        return {"decision": "DECLINE", "reasons": reasons}

    # 2. Every approve rule passes -> APPROVE (list what passed)
    checks = approve_checks(metrics)
    failed = [fail_msg for passed, _, fail_msg in checks if not passed]
    if not failed:
        return {"decision": "APPROVE", "reasons": [pass_msg for _, pass_msg, _ in checks]}

    # 3. Otherwise a human should look -> REVIEW (list what failed)
    return {"decision": "REVIEW", "reasons": failed}
