import calendar
from datetime import datetime, timedelta
from anthropic import Anthropic
from anthropic.types import ToolParam
from anthropic.types import Message
import json
from statistics import mean

from dotenv import load_dotenv
load_dotenv()

client = Anthropic()
model = "claude-sonnet-4-5"

def text_from_message(message):
    return "\n".join(
        [block.text for block in message.content if block.type == "text"]
    )

def add_user_message(messages, message):
    user_message = {
        "role": "user",
        "content": message.content if isinstance(message, Message) else message
    }
    messages.append(user_message)

def add_assistant_message(messages, message):
    assistant_message = {
        "role": "assistant",
        "content": message.content if isinstance(message, Message) else message
    }
    messages.append(assistant_message)

def chat(messages, system=None, temperature=1.0, stop_sequences=None, tools=None):
    params = {
        "model": model,
        "max_tokens": 1000,
        "messages": messages,
        "stop_sequences": stop_sequences,
    }

    if tools:
        params["tools"] = tools

    if system:
        params["system"] = system

    # `temperature` was dropped from this SDK version's typed create() signature,
    # but the API still accepts it - pass it through extra_body.
    message = client.messages.create(**params, extra_body={"temperature": temperature})
    return message

def get_current_datetime(date_format="%Y-%m-%d %H:%M:%S"):
    if not date_format:
        raise ValueError("date_format cannot be empty")
    return datetime.now().strftime(date_format)

get_current_datetime_schema = ToolParam({
  "name": "get_current_datetime",
  "description": "Get the current date and time, formatted according to a strftime-style format string. Defaults to 'YYYY-MM-DD HH:MM:SS' format if no format is specified.",
  "input_schema": {
    "type": "object",
    "properties": {
      "date_format": {
        "type": "string",
        "description": "A strftime-compatible format string (e.g. '%Y-%m-%d %H:%M:%S', '%B %d, %Y'). Must be a non-empty string.",
        "default": "%Y-%m-%d %H:%M:%S"
      }
    },
    "required": []
  }
})

def add_duration_to_datetime(datetime_str, duration, unit="days", date_format="%Y-%m-%d %H:%M:%S"):
    valid_units = ("seconds", "minutes", "hours", "days", "weeks", "months", "years")
    if unit not in valid_units:
        raise ValueError(f"unit must be one of {valid_units}, got {unit!r}")

    dt = datetime.strptime(datetime_str, date_format)

    if unit in ("months", "years"):
        total_months = duration * 12 if unit == "years" else duration
        month_index = dt.month - 1 + total_months
        year = dt.year + month_index // 12
        month = month_index % 12 + 1
        # Clamp the day so e.g. Jan 31 + 1 month lands on Feb 28/29, not an invalid date.
        day = min(dt.day, calendar.monthrange(year, month)[1])
        dt = dt.replace(year=year, month=month, day=day)
    else:
        dt = dt + timedelta(**{unit: duration})

    return dt.strftime(date_format)

add_duration_to_datetime_schema = ToolParam({
  "name": "add_duration_to_datetime",
  "description": "Add (or subtract, with a negative duration) an amount of time to a given datetime string, returning the resulting datetime formatted the same way.",
  "input_schema": {
    "type": "object",
    "properties": {
      "datetime_str": {
        "type": "string",
        "description": "The starting datetime, formatted according to date_format (e.g. '2024-01-15 10:30:00')."
      },
      "duration": {
        "type": "integer",
        "description": "The amount of time to add. Use a negative number to subtract time instead."
      },
      "unit": {
        "type": "string",
        "enum": ["seconds", "minutes", "hours", "days", "weeks", "months", "years"],
        "description": "The unit that 'duration' is measured in.",
        "default": "days"
      },
      "date_format": {
        "type": "string",
        "description": "A strftime-compatible format string used to both parse datetime_str and format the result.",
        "default": "%Y-%m-%d %H:%M:%S"
      }
    },
    "required": ["datetime_str", "duration"]
  }
})

def set_reminder(message, remind_at, date_format="%Y-%m-%d %H:%M:%S"):
    if not message:
        raise ValueError("message cannot be empty")

    try:
        datetime.strptime(remind_at, date_format)
    except ValueError as e:
        raise ValueError(f"remind_at does not match date_format: {e}")

    # Fake implementation: nothing is actually scheduled or persisted.
    print(f"[fake reminder set] '{message}' at {remind_at}")
    return f"Reminder set for {remind_at}: {message}"

set_reminder_schema = ToolParam({
  "name": "set_reminder",
  "description": "Schedule a reminder with a message for a specific date and time.",
  "input_schema": {
    "type": "object",
    "properties": {
      "message": {
        "type": "string",
        "description": "The text of the reminder. Must be non-empty."
      },
      "remind_at": {
        "type": "string",
        "description": "The date and time to be reminded, formatted according to date_format (e.g. '2024-01-15 10:30:00')."
      },
      "date_format": {
        "type": "string",
        "description": "A strftime-compatible format string used to parse remind_at.",
        "default": "%Y-%m-%d %H:%M:%S"
      }
    },
    "required": ["message", "remind_at"]
  }
})

def run_tool(tool_name, tool_input):
    if tool_name == "get_current_datetime":
        return get_current_datetime(**tool_input)
    elif tool_name == "add_duration_to_datetime":
        return add_duration_to_datetime(**tool_input)
    elif tool_name == "set_reminder":
        return set_reminder(**tool_input)
    # Add more tools as needed

def run_tools(message):
    tool_requests = [block for block in message.content if block.type == "tool_use"]
    tool_result_blocks = []

    for tool_request in tool_requests:
        try:
            tool_output = run_tool(tool_request.name, tool_request.input)
            tool_result_block = {
                "type": "tool_result",
                "tool_use_id": tool_request.id,
                "content": json.dumps(tool_output),
                "is_error": False
            }
        except Exception as e:
            tool_result_block = {
                "type": "tool_result",
                "tool_use_id": tool_request.id,
                "content": f"Error: {e}",
                "is_error": True
            }

        tool_result_blocks.append(tool_result_block)

    return tool_result_blocks

def run_conversation(messages):
    while True:
        response = chat(messages, tools=[
            get_current_datetime_schema,
            add_duration_to_datetime_schema,
            set_reminder_schema
        ])
        add_assistant_message(messages, response)
        print(text_from_message(response))

        if response.stop_reason != "tool_use":
            break

        tool_results = run_tools(response)
        add_user_message(messages, tool_results)

    return messages

messages = []

add_user_message(messages, "Hello! I need to schedule a reminder for my meeting. It's 7 days from now at 3 PM. Can you help me set that up? Also, please attach the message 'Prepare slides for the meeting' to the reminder.")
run_conversation(messages)