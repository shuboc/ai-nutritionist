import json
from pathlib import Path
from statistics import mean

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

def run_prompt(test_case):
    """Merges the prompt and test case input, then returns the result"""
    prompt = f"""
Please analyze the following job description and extract the requested fields in JSON format. The job description is as follows:

{test_case["job_description"]}

* Respond only with JSON
* Do not add any comments or commentary or explanation
"""

    messages = []
    add_user_message(messages, prompt)
    add_assistant_message(messages, "```json")
    output = chat(messages, system=system, stop_sequences=["```"])
    return output

def run_test_case(test_case):
    """Calls run_prompt, then grades the result"""
    output = run_prompt(test_case)

    model_grade = grade_by_model(test_case, output)
    model_score = model_grade["score"]
    syntax_score = validate_json(output)
    score = (model_score + syntax_score) / 2

    reasoning = model_grade["reasoning"]

    return {
        "output": output,
        "test_case": test_case,
        "score": score,
        "reasoning": reasoning
    }

def run_eval(dataset):
    """Loads the dataset, calls run_test_case with each case, and reports the average score"""
    results = []

    for test_case in dataset:
        result = run_test_case(test_case)
        results.append(result)

    average_score = mean([result["score"] for result in results])
    print(f"Average score: {average_score}")

    return results

def grade_by_model(test_case, output):
    # Create evaluation prompt
    eval_prompt = """
    You are an expert job description analyzer. Evaluate this AI-generated solution.

    Task: Extract structured fields from the following job description:
    {task}

    Solution: {solution}

    Provide your evaluation as a structured JSON object with:
    - "strengths": An array of 1-3 key strengths
    - "weaknesses": An array of 1-3 key areas for improvement
    - "reasoning": A concise explanation of your assessment
    - "score": A number between 1-10
    """.format(task=test_case["job_description"], solution=output)

    messages = []
    add_user_message(messages, eval_prompt)
    add_assistant_message(messages, "```json")

    eval_text = chat(messages, stop_sequences=["```"])
    return json.loads(eval_text)

def validate_json(text):
    try:
        json.loads(text.strip())
        return 10
    except json.JSONDecodeError:
        return 0

# Start with an empty message list
# messages = []

system = """
You are a JD extractor.
Given a job description, you will extract the following fields:
- job_title: The title of the job position.
- company: The name of the company offering the job.
- location: The location of the job.
- frontend_percent: The percentage of the job that involves frontend development (0-100).
- frontend_percent_inferred: A boolean indicating whether the frontend_percent was inferred or explicitly stated.
- on_call: A string indicating whether the job requires on-call duties ("yes", "no", or "not_mentioned").
- on_call_details: Additional details about on-call duties, if mentioned.
- tech_stack: A list of technologies and programming languages required for the job.
- ai_requirement: An object containing:
  - level: A string indicating the level of AI requirement ("required", "preferred", "mentioned", or "not_mentioned").
  - details: A list of specific AI-related skills or requirements mentioned in the job description.
"""

# job_description = """
# About the job
# Job Req ID: 29069

# About Supermicro

# Supermicro® is a Top Tier provider of advanced server, storage, and networking solutions for Data Center, Cloud Computing, Enterprise IT, Hadoop/ Big Data, Hyperscale, HPC and IoT/Embedded customers worldwide. We are the #5 fastest growing company among the Silicon Valley Top 50 technology firms. Our unprecedented global expansion has provided us with the opportunity to offer a large number of new positions to the technology community. We seek talented, passionate, and committed engineers, technologists, and business leaders to join us.

# Job Summary

# Frontend Engineer with 5+ years of experience building responsive web applications using JavaScript, HTML, CSS, and React. Skilled in reusable component architecture, RESTful API integration, cross-browser compatibility, frontend performance optimization, and collaborating with UX, Design, Engineering, and QA teams.

# Essential Duties And Responsibilities

# Develop front ends for responsive web applications.
# Build solid front-end architectures that seamlessly integrate with other systems and technologies.
# Understand design patterns and write reusable, modular code.
# Collaborate closely with other disciplines such as UX, Design, Engineering, and QA teams.
# Demonstrate a strong understanding of cross-browser/platform issues and provide effective code solutions.
# Stay updated on the latest web technologies and techniques.

# Qualifications

#  5+ years of experience as a frontend engineer
#  Proficiency in JavaScript, HTML, and CSS
#  Experience with Restful APIs
#  Experience with responsive design.
#  Technical skills in resolving cross-browser issues and frontend debugging.
#  Excellent analytical and multitasking skills
#  Excellent verbal communication skills

# Preferred Qualifications

#  Proficiency in React
#  Experience with SSR
#  Experience with creating pattern libraries.
#  Experience with headless CMS
#  Skilled in front-end performance tuning
#  Have UI/UX design professional.

# Salary Range

# EEO Statement

# Supermicro is an Equal Opportunity Employer and embraces diversity in our employee population. It is the policy of Supermicro to provide equal opportunity to all qualified applicants and employees without regard to race, color, religion, sex, sexual orientation, gender identity, national origin, age, disability, protected veteran status or special disabled veteran, marital status, pregnancy, genetic information, or any other legally protected status.
# """

# add_user_message(messages, "Extract the job fields from the following job description:\n\n" + job_description)

# add_assistant_message(messages, "```json")

# answer = chat(messages, system=system, stop_sequences=["```"])

# print("Extracted job fields:", answer)

# # Add Claude's response to the conversation history
# add_assistant_message(messages, answer)

# # Add a follow-up question
# add_user_message(messages, "Explain how you infer frontend_percent.")

# # Get the follow-up response with full context
# final_answer = chat(messages)

# print("Explanation:", final_answer)

with open(Path(__file__).parent / "dataset.json", "r") as f:
    dataset = json.load(f)

results = run_eval(dataset)

for result in results:
    print("Test case:", result["test_case"]["job_description"])
    print("Extracted fields:", result["output"])
    print("Reasoning:", result["reasoning"])
    print("Score:", result["score"])
    print("\n")