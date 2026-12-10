"""Validate all costs before changing a player's balances or inventory."""
from typing import Any, Dict, Mapping, Optional


def spend_resources(state: Dict[str, Any], *, gold: int = 0, stone: int = 0,
                    items: Optional[Mapping[int, int]] = None) -> int:
    """Return an OpResult; rejected payments leave state unchanged.

    Error codes: il2cpp/dump.cs:433217 (gold), 433225 (stone),
    433243 (items). Persistence belongs to the surrounding request batch.
    """
    costs = [('gold', int(gold), 103), ('stone', int(stone), 111)]
    item_costs = {str(int(entry)): int(count) for entry, count in (items or {}).items()}
    if any(cost < 0 for _, cost, _ in costs) or any(count < 0 for count in item_costs.values()):
        raise ValueError('resource costs must be non-negative')
    for field, cost, error in costs:
        if cost > 0 and int(state.get(field, 0)) < cost:
            return error
    inventory = state.get('items', {})
    for entry, count in item_costs.items():
        if count > 0 and int(inventory.get(entry, 0)) < count:
            return 129
    for field, cost, _ in costs:
        if cost:
            state[field] = int(state.get(field, 0)) - cost
    for entry, count in item_costs.items():
        if not count:
            continue
        remain = int(inventory[entry]) - count
        if remain:
            inventory[entry] = remain
        else:
            inventory.pop(entry)
    return 0
