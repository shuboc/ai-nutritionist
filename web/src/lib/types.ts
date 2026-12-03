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
