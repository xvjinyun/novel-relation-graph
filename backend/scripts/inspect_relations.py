from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.nlp.alias import AliasNormalizer  # noqa: E402
from app.nlp.character_extractor import CharacterExtractor  # noqa: E402
from app.nlp.cooccurrence import CooccurrenceExtractor  # noqa: E402
from app.nlp.tokenizer import Tokenizer  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="输出前 N 条强人物关系供人工抽查")
    parser.add_argument("input", help="小说纯文本文件路径")
    parser.add_argument("--top", type=int, default=20, help="输出的关系条数，默认 20")
    parser.add_argument("--window", default="1", help="滑动窗口（段落数，或 chapter）")
    parser.add_argument("--alias", default=None, help="别名词典 JSON 路径")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    text = Path(args.input).read_text(encoding="utf-8")
    window = "chapter" if args.window == "chapter" else int(args.window)
    normalizer = AliasNormalizer.load_json_file(args.alias) if args.alias else AliasNormalizer()
    extractor = CooccurrenceExtractor(
        character_extractor=CharacterExtractor(tokenizer=Tokenizer()),
        normalizer=normalizer,
        window=window,
    )
    edges = extractor.extract_book([(1, text)])
    if not edges:
        print("未抽取到人物关系")
        return
    print(f"{'排名':<4}{'人物 A':<10}{'人物 B':<10}{'共现权重':<10}{'归一化':<8}")
    for rank, edge in enumerate(edges[: args.top], 1):
        print(
            f"{rank:<6}{edge.char_a:<12}{edge.char_b:<12}"
            f"{edge.weight:<12}{edge.normalized_weight:<8.3f}"
        )


if __name__ == "__main__":
    main()
