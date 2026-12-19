"""One small helper to call the Groq LLM. Returns None on any failure."""

import os

from groq import Groq

from backend import config  # importing config also loads the .env file (never overrides
                            # values that are already set, e.g. from st.secrets)


def ask_llm(system_prompt, user_prompt, json_mode=False):
    """Send one chat request to Groq and return the reply text, or None on any error."""
    # Read at call time, so values copied from st.secrets by the Streamlit app are seen.
    api_key = os.getenv("GROQ_API_KEY")
    model = os.getenv("GROQ_MODEL") or config.DEFAULT_GROQ_MODEL
    if not api_key:
        return None  # no key -> caller uses its non-LLM fallback
    try:
        client = Groq(api_key=api_key, timeout=60)
        extra = {"response_format": {"type": "json_object"}} if json_mode else {}
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,  # same input -> same answer, as far as possible
            **extra,
        )
        return response.choices[0].message.content
    except Exception as error:  # network, auth, rate limit, bad model name...
        print(f"[llm] call failed, using fallback: {type(error).__name__}: {error}")
        return None
