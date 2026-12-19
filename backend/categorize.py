"""Categorize transactions: keyword rules first, LLM only for rows no rule matches."""

import json
import re
import sys

import pandas as pd

from backend import config
from backend.llm import ask_llm

BATCH_SIZE = 50

# (regex, category, money_in_only). Checked top to bottom; first match wins.
# \b = whole word, so "NSF" does not match inside "TRANSFER" and "RENT" not inside "CURRENT".
RULES = [
    (r"\bNSF\b", "nsf_fee", False),
    (r"TRANSFER TO", "transfer", False),
    (r"OWNER DRAW", "owner_draw", False),
    (r"LOAN PMT", "loan_payment", False),
    (r"PAYROLL|\bADP\b|GUSTO", "payroll", False),
    (r"\bRENT\b", "rent", False),
    (r"UTILIT|EDISON|ELECTRIC", "utilities", False),
    (r"SYSCO|HOME DEPOT|FUEL|SUPPL", "supplies", False),
    (r"SQUARE|STRIPE|AMAZON MKTPL|DEPOSIT", "revenue", True),  # only if amount > 0
]

SYSTEM_PROMPT = (
    "You categorize small-business bank transactions.\n"
    f"Allowed categories: {', '.join(config.CATEGORIES)}.\n"
    "A positive amount is money in, a negative amount is money out.\n"
    'Reply with JSON only, in the form {"results": [{"id": <id>, "category": "<category>"}]}, '
    "with exactly one result for every transaction id you are given."
)


def rule_category(description, amount):
    """Return the category from keyword rules, or None if no rule matches."""
    for pattern, category, money_in_only in RULES:
        if re.search(pattern, description, flags=re.IGNORECASE):
            if money_in_only and amount <= 0:
                continue  # e.g. a negative "DEPOSIT" is not revenue
            return category
    return None


def parse_llm_reply(reply, valid_ids):
    """Turn the LLM's JSON reply into {id: category}, keeping only valid answers."""
    if reply is None:
        return {}
    try:
        items = json.loads(reply)["results"]
    except (ValueError, KeyError, TypeError):
        return {}  # not JSON or wrong shape -> treat as a failed call
    answers = {}
    for item in items:
        try:
            row_id = int(item["id"])
            category = str(item["category"]).strip().lower()
        except (ValueError, KeyError, TypeError):
            continue  # skip a malformed item
        if row_id in valid_ids and category in config.CATEGORIES:
            answers[row_id] = category  # unknown categories are dropped -> become "other"
    return answers


def llm_categorize(rows):
    """Ask the LLM to categorize rows [{id, description, amount}] in batches of 50."""
    answers = {}
    for start in range(0, len(rows), BATCH_SIZE):
        batch = rows[start:start + BATCH_SIZE]
        reply = ask_llm(SYSTEM_PROMPT, json.dumps({"transactions": batch}), json_mode=True)
        answers.update(parse_llm_reply(reply, {row["id"] for row in batch}))
    return answers


def categorize(df):
    """Return a copy of df with 'category' and 'source' (rule / llm / fallback) columns."""
    df = df.reset_index(drop=True)  # ids 0..n-1, used to match LLM answers back to rows
    categories, sources, unmatched = [], [], []
    for row_id, (description, amount) in enumerate(zip(df["description"], df["amount"])):
        category = rule_category(description, amount)
        categories.append(category)
        sources.append("rule" if category else None)
        if category is None:
            unmatched.append({"id": row_id, "description": description, "amount": float(amount)})

    llm_answers = llm_categorize(unmatched) if unmatched else {}
    for row in unmatched:
        row_id = row["id"]
        if row_id in llm_answers:
            categories[row_id], sources[row_id] = llm_answers[row_id], "llm"
        else:
            categories[row_id], sources[row_id] = "other", "fallback"  # LLM failed or invalid

    df["category"] = categories
    df["source"] = sources
    return df


if __name__ == "__main__":
    # Usage: python -m backend.categorize data/samples/sunrise_bakery.csv
    path = sys.argv[1] if len(sys.argv) > 1 else "data/samples/sunrise_bakery.csv"
    result = categorize(pd.read_csv(path))
    print(result["category"].value_counts().to_string(), "\n")
    print(result["source"].value_counts().to_string(), "\n")
    print(result[result["source"] != "rule"][["description", "amount", "category", "source"]]
          .to_string())
