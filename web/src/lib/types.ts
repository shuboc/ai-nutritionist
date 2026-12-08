// api-types.ts 由 openapi-typescript 從後端的 /openapi.json 產生，不要手改；後端 schema 變了就重新產生
import type { components } from "./api-types";

type Schemas = components["schemas"];

export type Profile = Schemas["Profile"];
export type EvaluationRequest = Schemas["EvaluationRequestBody"];
export type ScoredResponse = Schemas["ScoredResponse"];
export type NeedMoreInfoResponse = Schemas["NeedMoreInfoResponse"];
export type SafetyStopResponse = Schemas["SafetyStopResponse"];
export type FoodItem = Schemas["FoodItem"];
export type Range = Schemas["Range"];
export type Usage = Schemas["Usage"];

// /evaluate 的回應是 inline 的 oneOf，沒有自己的 schema 名稱，在這裡組起來
export type EvaluationResponse = ScoredResponse | NeedMoreInfoResponse | SafetyStopResponse;

// ---------- POST /evaluate/stream 的 SSE 事件 ----------
// openapi-typescript 還不支援 OpenAPI 3.2 的 itemSchema，串流回應被產生成 unknown；
// 各事件的 schema 仍有產生，在這裡組成 union（以 type 區分）
export type ChatEvent = Schemas["ChatEvent"];
export type SearchEvent = Schemas["SearchEvent"];
export type SearchResultsEvent = Schemas["SearchResultsEvent"];
export type SearchResultGroup = Schemas["SearchResultGroup"];
export type SearchCandidate = Schemas["SearchCandidate"];
export type ResultEvent = Schemas["ResultEvent"];
export type ErrorEvent = Schemas["ErrorEvent"];
export type StreamEvent = ChatEvent | SearchEvent | SearchResultsEvent | ResultEvent | ErrorEvent;

// 從產生的型別取出，而不是手寫字串 union：後端新增或改名 code 時，前端的 switch 會出現編譯錯誤
export type ErrorCode = ErrorEvent["code"];

// 評分過程中的進度事件（result / error 由 evaluateStream 另外處理，不會出現在進度裡）
export type ProgressEvent = ChatEvent | SearchEvent | SearchResultsEvent;
