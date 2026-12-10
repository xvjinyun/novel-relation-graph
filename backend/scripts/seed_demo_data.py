"""生成演示用数据集（SQLite），供前端不依赖 MySQL / ES 时联调与答辩兜底。

用法：

    python backend/scripts/seed_demo_data.py                     # 写入默认 sqlite 文件
    python backend/scripts/seed_demo_data.py --reset             # 先删表再写入
    python backend/scripts/seed_demo_data.py --database-url sqlite:///./demo.db

数据内容为公有领域文本（《红楼梦》节选意写），仅用于演示人物关系与情感曲线。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import delete  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import init_db, make_engine, make_session_factory  # noqa: E402
from app.models.entities import (  # noqa: E402
    Chapter,
    Character,
    Relation,
    Sentiment,
    Work,
)

DEFAULT_DATABASE_URL = "sqlite:///./novel_graph_demo.db"

CHAPTERS: list[tuple[int, str, str, float]] = [
    (
        1,
        "第一回 甄士隐梦幻识通灵",
        "姑苏城中十里街仁清巷，住着乡宦甄士隐。隔壁葫芦庙寄居穷儒贾雨村。"
        "中秋之夜，士隐赠银与雨村，助其赴京求取功名。二人对月长谈，意气相投。",
        0.18,
    ),
    (
        2,
        "第二回 贾夫人仙逝扬州城",
        "贾雨村中第后升任知府，未几被参革职，遂游历至扬州，入林如海府中教读林黛玉。"
        "黛玉年方五岁，聪慧清雅，雨村甚为赏识。如海托其携女入京。",
        0.05,
    ),
    (
        3,
        "第三回 林黛玉初进荣国府",
        "黛玉入荣国府，拜见外祖母贾母，祖孙相拥而泣。王熙凤笑语相迎，凤姐声势煊赫。"
        "贾宝玉初见黛玉，惊为故人，言曾见过这个妹妹。二人一见如故，情意暗生。",
        0.32,
    ),
    (
        4,
        "第四回 贾宝玉神游太虚境",
        "宝玉于秦可卿房中歇息，梦入太虚幻境，见金陵十二钗册页，警幻仙子以情相警。"
        "梦醒之后，宝玉神思恍惚，袭人替他掩过此事。",
        -0.12,
    ),
    (
        5,
        "第五回 王熙凤协理宁国府",
        "秦可卿病逝，宁国府丧仪繁杂。贾珍请王熙凤协理，凤姐理事精明，威重令行，"
        "上下无不叹服。宝玉、黛玉、宝钗于丧中相望，各怀心事。",
        -0.26,
    ),
    (
        6,
        "第六回 林黛玉重建桃花社",
        "春景明媚，黛玉倡建桃花社，与宝钗、探春、宝玉诸人分题赋诗。"
        "宝玉见众芳云集，欢欣不已；黛玉笔下虽多欢语，字间仍带清愁。",
        0.44,
    ),
]

CHARACTERS: list[tuple[str, list[str], int]] = [
    ("贾宝玉", ["宝玉", "怡红公子"], 42),
    ("林黛玉", ["黛玉", "林妹妹", "颦儿", "潇湘妃子"], 38),
    ("薛宝钗", ["宝钗", "蘅芜君"], 30),
    ("王熙凤", ["凤姐", "琏二奶奶"], 26),
    ("贾母", ["史太君", "老祖宗"], 22),
    ("甄士隐", ["士隐"], 8),
    ("贾雨村", ["雨村"], 12),
    ("贾探春", ["探春", "三姑娘"], 10),
]

RELATIONS: list[tuple[str, str, int, float]] = [
    ("贾宝玉", "林黛玉", 28, 1.0),
    ("贾宝玉", "薛宝钗", 20, 0.71),
    ("贾宝玉", "王熙凤", 12, 0.43),
    ("贾宝玉", "贾母", 11, 0.39),
    ("贾宝玉", "贾探春", 7, 0.25),
    ("林黛玉", "薛宝钗", 9, 0.32),
    ("林黛玉", "贾母", 6, 0.21),
    ("林黛玉", "王熙凤", 5, 0.18),
    ("薛宝钗", "贾母", 4, 0.14),
    ("甄士隐", "贾雨村", 5, 0.18),
    ("贾雨村", "林黛玉", 3, 0.11),
]


def seed(session: Session, reset: bool = False) -> None:
    if reset:
        for model in (Sentiment, Relation, Character, Chapter, Work):
            session.execute(delete(model))
        session.commit()

    work = Work(
        title="红楼梦（演示节选）",
        author="曹雪芹",
        source_url="https://example.org/public-domain/hongloumeng-demo",
        license_note="公有领域文本，仅用于课程演示",
    )
    session.add(work)
    session.flush()

    character_rows: dict[str, Character] = {}
    for name, aliases, count in CHARACTERS:
        row = Character(work_id=work.id, name=name, alias_list=aliases, mention_count=count)
        session.add(row)
        character_rows[name] = row
    session.flush()

    for no, title, text, score in CHAPTERS:
        chapter = Chapter(work_id=work.id, chapter_no=no, title=title, content=text)
        session.add(chapter)
        session.flush()
        session.add(Sentiment(chapter_id=chapter.id, score=score, status="ok"))

    for name_a, name_b, weight, normalized in RELATIONS:
        session.add(
            Relation(
                work_id=work.id,
                char_a=character_rows[name_a].id,
                char_b=character_rows[name_b].id,
                weight=weight,
                normalized_weight=normalized,
            )
        )
    session.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成演示数据集")
    parser.add_argument("--database-url", default=DEFAULT_DATABASE_URL)
    parser.add_argument("--reset", action="store_true", help="清空已有数据后再写入")
    args = parser.parse_args(argv)

    engine = make_engine(args.database_url)
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as session:
        seed(session, reset=args.reset)
    print(f"演示数据已写入：{args.database_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
