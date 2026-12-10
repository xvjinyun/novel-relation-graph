"""REST 接口层（契约桩）。

本包内的只读接口是为解除前端（#16—#20）阻塞而提供的**契约桩**：
字段与 `docs/api-contract.md` 一致，实现上只做最小化查询，
由 #13 / #14 的负责人（杨凯杰）在实现图谱缓存接口与 ES 检索后按同一契约替换。
"""

from app.api.main import create_app

__all__ = ["create_app"]
