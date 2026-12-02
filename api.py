import json
import logging
from typing import Annotated

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from diet_core import InvalidEvaluation, Profile, evaluate_once
from scoring import InvalidFood
from anthropic import RateLimitError, InternalServerError, APIConnectionError, APITimeoutError


StrippedStr = Annotated[str, StringConstraints(strip_whitespace=True)]


class EvaluationRequestBody(BaseModel):
    profile: Profile
    meals_text: StrippedStr = Field(min_length=1, max_length=500)


app = FastAPI()


@app.get("/")
async def root():
    return {"message": "Hello World"}

@app.post("/evaluate")
def evaluate(body: EvaluationRequestBody):
    try:
        result = evaluate_once(body.profile.model_dump(), body.meals_text)
        return result
    except (InvalidEvaluation, InvalidFood, json.JSONDecodeError) as e:
        logging.exception(e)
        raise HTTPException(status_code=500, detail="Internal Error")
    except (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError) as e:
        logging.exception(e)
        raise HTTPException(status_code=503, detail="Anthropic API error")
