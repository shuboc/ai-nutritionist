import json
import logging
from collections.abc import Iterable
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import ResponseValidationError
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError
from diet_core import InvalidEvaluation, Profile, evaluate_once, evaluate_stream
from schema import ErrorEvent, EvaluationResponse, StreamEvent
from scoring import InvalidFood
from anthropic import RateLimitError, InternalServerError, APIConnectionError, APITimeoutError


StrippedStr = Annotated[str, StringConstraints(strip_whitespace=True)]


class EvaluationRequestBody(BaseModel):
    profile: Profile
    meals_text: StrippedStr = Field(min_length=1, max_length=500)


app = FastAPI()

# StreamEvent 是 Annotated union, 不是 BaseModel, 沒有 model_validate; 用 TypeAdapter 驗證。建一次重複使用
stream_event_adapter = TypeAdapter(StreamEvent)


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


def disable_proxy_transform(response: Response) -> None:
    """SSE 回應加上 Cache-Control: no-transform, 告訴中間的 proxy 不要改寫內容。

    Next.js 的 rewrites 會對代理的回應套用 gzip, zlib 會攢到約 16KB 或串流結束才送出,
    進度事件就會全部擠到最後; compression middleware 只在看到 no-transform 時跳過。
    FastAPI 已加上 Cache-Control: no-cache 與 X-Accel-Buffering: no(Nginx), 這裡設的 header 會附加在後面,
    兩個 Cache-Control 依 RFC 9110 等同於用逗號合併。

    必須用 dependency 設定, 不能寫在 endpoint 裡：endpoint 是 generator, body 要到開始迭代才執行,
    那時 response header 已經組好了; dependency 在 endpoint 之前執行, 且共用同一個 Response。
    """
    response.headers["Cache-Control"] = "no-cache, no-transform"


@app.post("/evaluate/stream", response_class=EventSourceResponse, dependencies=[Depends(disable_proxy_transform)])
def stream_evaluation(body: EvaluationRequestBody) -> Iterable[StreamEvent]:
    try:
        for event in evaluate_stream(body.profile.model_dump(), body.meals_text):
            # 在 generator 裡自己驗證：FastAPI 依 return type 的驗證發生在 yield 之後(generator 外面),
            # 失敗時串流只會默默斷掉; 在這裡驗證, ValidationError 才會被下面的 except 轉成 error 事件。
            # 驗證同時過濾掉內部欄位(postprocess 的輸出、search_food 候選的 id / aliases 等)
            try:
                validated = stream_event_adapter.validate_python(event)
            except ValidationError:
                if event.get("type") == "result":
                    raise
                # 進度事件只是顯示用：跳過並留下 log, 評分繼續, 使用者仍拿得到結果
                logging.exception("略過不符合 StreamEvent 的進度事件: %s", event.get("type"))
                continue
            yield validated
    except (InvalidEvaluation, InvalidFood, json.JSONDecodeError) as e:
        logging.exception(e)
        yield ErrorEvent(type="error", code="internal_error", detail="Internal Error")
    except (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError) as e:
        logging.exception(e)
        yield ErrorEvent(type="error", code="anthropic_error", detail="Anthropic API error")
    except Exception as e:
        logging.exception(e)
        yield ErrorEvent(type="error", code="internal_error", detail="Internal Error")

