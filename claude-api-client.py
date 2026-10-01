from dotenv import load_dotenv
load_dotenv()

from anthropic import Anthropic

client = Anthropic()
model = "claude-sonnet-4-5"

def add_user_message(messages, text):
    user_message = {"role": "user", "content": text}
    messages.append(user_message)

def add_assistant_message(messages, text):
    assistant_message = {"role": "assistant", "content": text}
    messages.append(assistant_message)

def chat(messages, system=None, temperature=1.0, stop_sequences=None):
    params = {
        "model": model,
        "max_tokens": 1000,
        "messages": messages,
        "stop_sequences": stop_sequences,
    }

    if system:
        params["system"] = system

    # `temperature` was dropped from this SDK version's typed create() signature,
    # but the API still accepts it - pass it through extra_body.
    message = client.messages.create(**params, extra_body={"temperature": temperature})
    return message.content[0].text

# Start with an empty message list
messages = []

# system = """
# You are a patient math tutor.
# Do not directly answer a student's questions.
# Guide them to a solution step by step.
# """

# # Add the initial user question
# add_user_message(messages, "Write a 1 sentence description of a fake database")

# # Get Claude's response
# answer = chat(messages, system=system, temperature=0.0)

# print("Claude's response:", answer)

# add_user_message(messages, "Write a 1 sentence description of a fake database")

# with client.messages.stream(
#     model=model,
#     max_tokens=1000,
#     messages=messages
# ) as stream:
#     for text in stream.text_stream:
#         print(text, end="")

#     # Get the complete message for database storage
#     final_message = stream.get_final_message()

messages = []

add_user_message(messages, "Generate a very short event bridge rule as json")
add_assistant_message(messages, "```json")

text = chat(messages, stop_sequences=["```"])

print("Claude's response:", text)