"""Read-through graph loading and response shaping for #13."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas import GraphEdge, GraphNode, GraphResponse
from app.graph_cache import GraphCache, GraphSnapshot
from app.models.entities import Character, Relation


class GraphService:
    """Load a complete sorted graph once per cache lifetime and slice on read."""

    def __init__(self, cache: GraphCache) -> None:
        self.cache = cache

    def snapshot(self, session: Session, work_id: int) -> GraphSnapshot:
        cached = self.cache.get(work_id)
        if cached is not None:
            return cached

        characters = list(
            session.scalars(
                select(Character)
                .where(Character.work_id == work_id)
                .order_by(Character.mention_count.desc(), Character.id)
            )
        )
        nodes = tuple(
            GraphNode(
                id=row.id,
                name=row.name,
                mention_count=row.mention_count,
                alias_list=list(row.alias_list or []),
            )
            for row in characters
        )
        node_ids = {node.id for node in nodes}
        relations = list(
            session.scalars(
                select(Relation)
                .where(Relation.work_id == work_id)
                .order_by(Relation.weight.desc(), Relation.id)
            )
        )
        edges = tuple(
            GraphEdge(
                source=row.char_a,
                target=row.char_b,
                weight=row.weight,
                normalized_weight=row.normalized_weight,
            )
            for row in relations
            if row.char_a in node_ids and row.char_b in node_ids
        )
        snapshot = GraphSnapshot(nodes=nodes, edges=edges)
        self.cache.set(work_id, snapshot)
        return snapshot

    def graph(
        self,
        session: Session,
        work_id: int,
        *,
        min_weight: int = 0,
        node_limit: int = 200,
    ) -> GraphResponse:
        snapshot = self.snapshot(session, work_id)
        kept = snapshot.nodes[:node_limit]
        kept_ids = {node.id for node in kept}
        edges = [
            edge
            for edge in snapshot.edges
            if edge.weight >= min_weight and edge.source in kept_ids and edge.target in kept_ids
        ]
        return GraphResponse(
            work_id=work_id,
            nodes=list(kept),
            edges=edges,
            truncated=len(snapshot.nodes) > node_limit,
        )
