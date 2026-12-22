from typing import Any, Literal

from pydantic import BaseModel, Field


Collection = Literal["nodes", "edges", "entities"]
NODE_UI_FIELDS = {"selected", "dragging", "resizing", "measured", "positionAbsolute"}


class ItemEdit(BaseModel):
    collection: Collection
    key: str = Field(min_length=1, max_length=256)
    before: dict[str, Any] | None
    after: dict[str, Any] | None


class BoardEdit(BaseModel):
    edits: list[ItemEdit] = Field(min_length=1, max_length=5000)


class EditConflict(Exception):
    pass


def item_key(collection: Collection, item: dict) -> str | None:
    value = item.get("name" if collection == "entities" else "id")
    if not isinstance(value, str):
        return None
    return value.lower() if collection == "entities" else value


def comparable(collection: Collection, item: dict | None) -> dict | None:
    if item is None or collection == "entities":
        return item
    ignored = NODE_UI_FIELDS if collection == "nodes" else {"selected"}
    return {key: value for key, value in item.items() if key not in ignored}


def apply_board_edits(document: dict, edit: BoardEdit) -> dict:
    updated = dict(document)
    collections = {}
    deleted_nodes = set()
    added_edges = []
    for change in edit.edits:
        collection, key = change.collection, change.key
        if collection not in collections:
            items = document.get(collection, [])
            if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
                raise ValueError("Board collection must contain objects")
            indexed = {item_key(collection, item): item for item in items}
            if len(indexed) != len(items):
                raise ValueError("Board collection contains duplicate items")
            collections[collection] = indexed
        indexed = collections[collection]
        for item in (change.before, change.after):
            if item is not None and item_key(collection, item) != key:
                raise ValueError("Board item key does not match the edit")
        if comparable(collection, indexed.get(key)) != comparable(collection, change.before):
            raise EditConflict
        if change.after is None:
            indexed.pop(key, None)
            if collection == "nodes":
                deleted_nodes.add(key)
        else:
            indexed[key] = comparable(collection, change.after)
            if collection == "edges":
                added_edges.append(change.after)

    for collection, indexed in collections.items():
        updated[collection] = list(indexed.values())

    if deleted_nodes and any(
        isinstance(edge, dict) and (edge.get("source") in deleted_nodes or edge.get("target") in deleted_nodes)
        for edge in updated.get("edges", [])
    ):
        raise EditConflict
    if added_edges:
        node_ids = {item_key("nodes", node) for node in updated.get("nodes", []) if isinstance(node, dict)}
        if any(edge.get("source") not in node_ids or edge.get("target") not in node_ids for edge in added_edges):
            raise EditConflict
    return updated
