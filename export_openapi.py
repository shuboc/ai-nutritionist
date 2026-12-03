"""把 FastAPI 的 OpenAPI schema 匯出成 openapi.json（前後端之間的契約）。

不需要啟動伺服器：直接 import app 呼叫 app.openapi()。
前端用它產生 TypeScript 型別：cd web && npm run gen:api（會先執行這個檔案）。
test_api.py 會檢查這個檔案和後端目前的 schema 一致，忘了重新產生時測試會失敗。
"""
import json
from pathlib import Path

from api import app

OPENAPI_PATH = Path(__file__).resolve().parent / "openapi.json"


def render_openapi() -> str:
    # 固定格式(縮排、保留中文、結尾換行), 讓 git diff 只反映契約本身的變動
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OPENAPI_PATH.write_text(render_openapi(), encoding="utf-8")
    print(f"wrote {OPENAPI_PATH}")
