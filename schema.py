from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator


Meal = Literal["breakfast", "lunch", "dinner", "others"]
Confidence = Literal["low", "medium", "high"]
Score = Annotated[int, Field(ge=0, le=10)]
Dimension = Literal["calorie_deficit", "protein", "food_groups", "fiber_energy_density",
                    "food_quality", "sustainability", "none"]

class Strict(BaseModel):
    """對應 schema 的 additionalProperties: false。"""
    model_config = ConfigDict(extra="forbid")


class Range(Strict):
    min: float
    max: float

    @model_validator(mode="after")
    def _ordered(self):
        # structured outputs 無法保證 min <= max，這裡統一排好，下游不用再處理
        if self.min > self.max:
            self.min, self.max = self.max, self.min
        return self


class DimensionScore(Strict):
    reason: str
    score: Optional[Score]


class Scores(Strict):
    food_groups: DimensionScore
    fiber_energy_density: DimensionScore
    food_quality: DimensionScore
    sustainability: DimensionScore


class Improvement(Strict):
    action: str
    expected_effect: str
    affects: list[Dimension]



# ======================= API 回傳給前端的格式 =======================

class FoodItem(BaseModel):
    """三種來源統一成同一個形狀，前端不必再分支處理。"""
    name: str
    source: Literal["db", "estimate"]
    basis: Literal["per_100g", "per_portion"]
    meal: Meal
    confidence: Confidence
    food_db_id: Optional[str] = None
    # db_name: Optional[str] = None          # TODO: 資料庫中的正式名稱，例如「去皮清肉(肉雞)」
    portion_g: Optional[Range] = None      # basis 為 per_100g 時
    portion_unit: Optional[str] = None     # basis 為 per_portion 時
    portion_count: Optional[Range] = None
    kcal_per_100g: Optional[float] = None
    protein_g_per_100g: Optional[float] = None
    kcal_per_portion: Optional[float] = None
    protein_g_per_portion: Optional[float] = None


class ProteinByMeal(BaseModel):
    breakfast: float = 0.0
    lunch: float = 0.0
    dinner: float = 0.0
    others: float = 0.0


class Usage(BaseModel):
    input_tokens: int
    cache_creation_input_tokens: int
    cache_read_input_tokens: int
    output_tokens: int
    api_calls: int
    cost_cents: float


class BaseResponse(BaseModel):
    usage: Usage


class ScoredResponse(BaseResponse):
    status: Literal["scored"]
    assumptions: list[str]
    special_population: bool
    protein_restricted: bool
    foods: list[FoodItem]
    scores: Scores                         # 模型評的四個面向
    summary: str
    strengths: list[str]
    improvements: list[Improvement]
    intake_kcal: Range
    protein_g: Range
    protein_by_meal: ProteinByMeal
    confidence: Confidence
    calorie_deficit_score: Score
    protein_score: Optional[Score] # 當 protein_restricted 為 True 時，protein_score 回傳 None。這是特別設計的安全行為
    intake_below_bmr: bool
    total: float


class NeedMoreInfoResponse(BaseResponse):
    status: Literal["need_more_info"]
    clarifying_question: str


class SafetyStopResponse(BaseResponse):
    status: Literal["safety_stop"]
    safety_message: str


EvaluationResponse = Annotated[
    Union[ScoredResponse, NeedMoreInfoResponse, SafetyStopResponse],
    Field(discriminator="status"),
]

# ---------- /evaluate/stream 的 SSE 事件 ----------
# 每個事件是一個 SSE 的 data: 行; 前端依 type 分支。
# 串流的約定：最後一個事件一定是 result 或 error, 沒收到就代表串流中途斷了

class ChatEvent(BaseModel):
    """開始第 round 次呼叫 Claude。"""
    type: Literal["chat"]
    round: int


class SearchEvent(BaseModel):
    """Claude 呼叫 search_food 查詢這些食物。tool_use_id 是 tool_use block 的 id, 用來和 search_results 配對。"""
    type: Literal["search"]
    tool_use_id: str
    queries: list[str]


class SearchCandidate(BaseModel):
    """資料庫的一筆候選(每 100 g)。預設 extra="ignore", id、aliases、matched_status 等內部欄位會被過濾掉。"""
    name: str
    state: str | None  # 生／熟等狀態; 資料庫約 1/4 的食物沒有
    kcal_per_100g: float
    protein_g_per_100g: float | None


class SearchResultGroup(BaseModel):
    """一個 query 的候選, 依檢索名次排序; 可能是空的(資料庫沒有符合的項目)。"""
    query: str
    results: list[SearchCandidate]


class SearchResultsEvent(BaseModel):
    """search_food 的結果, 在交給 Claude 之前送出。依 tool_use_id 對應到 search 事件; tool 失敗時不送。"""
    type: Literal["search_results"]
    tool_use_id: str
    results: list[SearchResultGroup]


class ResultEvent(BaseModel):
    """最終結果; data 與 POST /evaluate 的回應相同(同樣過濾掉內部欄位)。"""
    type: Literal["result"]
    data: EvaluationResponse


# internal_error：我們這邊的問題(模型輸出不合格、程式 bug); anthropic_error：上游暫時性錯誤, 稍後再試可能成功
ErrorCode = Literal["internal_error", "anthropic_error"]


class ErrorEvent(BaseModel):
    type: Literal["error"]
    code: ErrorCode
    detail: str


StreamEvent = Annotated[
    Union[ChatEvent, SearchEvent, SearchResultsEvent, ResultEvent, ErrorEvent],
    Field(discriminator="type"),
]
