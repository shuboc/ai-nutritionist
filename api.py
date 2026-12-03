import json
import logging
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import ResponseValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from diet_core import InvalidEvaluation, Profile, evaluate_once
from schema import EvaluationResponse
from scoring import InvalidFood
from anthropic import RateLimitError, InternalServerError, APIConnectionError, APITimeoutError


StrippedStr = Annotated[str, StringConstraints(strip_whitespace=True)]


class EvaluationRequestBody(BaseModel):
    profile: Profile
    meals_text: StrippedStr = Field(min_length=1, max_length=500)


app = FastAPI()


@app.exception_handler(ResponseValidationError)
async def response_validation_handler(request: Request, exc: ResponseValidationError):
    # postprocess 的輸出不符合 EvaluationResponse：後端 bug, 記錄細節以便追查是哪種輸出造成的;
    # 回給前端的格式和其他 500 一致(JSON 的 detail), 不洩漏欄位內容
    logging.error("Response validation failed on %s: %s", request.url.path, exc.errors())
    return JSONResponse(status_code=500, content={"detail": "Internal Error"})


@app.get("/")
async def root():
    return {"message": "Hello World"}

@app.post("/evaluate", response_model=EvaluationResponse)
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
