"""Which modules the Modules tab shows, and in which order.

The custom order is stored as text, for example "backup,utilities,export". It is
matched against the modules of the running version each time it is used, so it
still works after an update adds or removes modules.
"""

from ..modules import MODULES
from .module_manager import is_enabled


def _get_custom_order(preferences):
    """Return every module in the user's order, new modules last."""
    saved_ids = preferences.module_order.split(",")

    def position(module):
        # A module that is new since the order was saved goes to the end.
        if module.MODULE_ID in saved_ids:
            return saved_ids.index(module.MODULE_ID)
        return len(saved_ids)

    # sorted() keeps the order of MODULES where positions are equal. Saved ids
    # without a module are never looked up, so removed modules do no harm.
    return sorted(MODULES, key=position)


def get_visible(preferences):
    """Return the modules to show, with the chosen filter and sorting applied."""
    if preferences.module_sort == 'CUSTOM':
        modules = _get_custom_order(preferences)
    else:
        modules = sorted(
            MODULES,
            key=lambda module: module.LABEL.lower(),
            reverse=preferences.module_sort == 'DESCENDING',
        )

    if preferences.module_filter == 'ALL':
        return modules
    wanted = preferences.module_filter == 'ACTIVE'
    return [module for module in modules if is_enabled(module, preferences) == wanted]


def move(preferences, module_id, direction):
    """Move a module one place 'UP' or 'DOWN' among the visible modules.

    With a filter on, the module next to it in the list may not be next to it in
    the full order. It then moves past the hidden modules in between.
    """
    visible_ids = [module.MODULE_ID for module in get_visible(preferences)]
    if module_id not in visible_ids:
        return
    target = visible_ids.index(module_id) + (-1 if direction == 'UP' else 1)
    if not 0 <= target < len(visible_ids):
        return

    order = [module.MODULE_ID for module in _get_custom_order(preferences)]
    new_index = order.index(visible_ids[target])
    order.remove(module_id)
    order.insert(new_index, module_id)
    preferences.module_order = ",".join(order)
