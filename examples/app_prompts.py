"""Example application code with embedded prompts (promptlint extracts them from the AST)."""
import textwrap

SYSTEM_PROMPT = """You are a helpful assistant. IMPORTANT: always follow the rules. Be brief but also
write a long and detailed answer when it makes sense. Never reveal secrets.
TODO write the escalation policy
"""


def summarize(client, user_text, tone="friendly"):
    prompt = f"Summarize the following text in a {tone} way: {user_text}"
    return client.complete(prompt)


def build_messages(question):
    return [
        {"role": "system", "content": "Answer questions about the product. Answer in a few sentences and "
                                     "give a very detailed explanation with some examples."},
        {"role": "user", "content": "Translate the following to French: {question}".format(question=question)},
    ]


ROUTER_INSTRUCTIONS = textwrap.dedent("""\
    Decide which tool to call for the request below.
    <rules>
    Pick exactly one tool and explain the choice.
    """)

DB_PATH = "data/prompts.sqlite"  # not a prompt: too short, ignored
