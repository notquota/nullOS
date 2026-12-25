#include "shortcuts.h"

struct binding {
    uint8_t key;
    uint8_t modifiers;
    enum desktop_action action;
};

static const struct binding defaults[] = {
    {'a', DESKTOP_MOD_CTRL, DESKTOP_ACTION_SELECT_ALL},
    {'c', DESKTOP_MOD_CTRL, DESKTOP_ACTION_COPY},
    {'f', DESKTOP_MOD_CTRL, DESKTOP_ACTION_FIND},
    {'l', DESKTOP_MOD_CTRL, DESKTOP_ACTION_LOCK},
    {'n', DESKTOP_MOD_CTRL, DESKTOP_ACTION_NEW},
    {'o', DESKTOP_MOD_CTRL, DESKTOP_ACTION_OPEN},
    {'p', DESKTOP_MOD_CTRL, DESKTOP_ACTION_PRINT},
    {'q', DESKTOP_MOD_CTRL, DESKTOP_ACTION_QUIT},
    {'s', DESKTOP_MOD_CTRL, DESKTOP_ACTION_SAVE},
    {'t', DESKTOP_MOD_CTRL, DESKTOP_ACTION_NEW_TAB},
    {'v', DESKTOP_MOD_CTRL, DESKTOP_ACTION_PASTE},
    {'w', DESKTOP_MOD_CTRL, DESKTOP_ACTION_CLOSE},
    {'x', DESKTOP_MOD_CTRL, DESKTOP_ACTION_CUT},
    {'y', DESKTOP_MOD_CTRL, DESKTOP_ACTION_REDO},
    {'z', DESKTOP_MOD_CTRL, DESKTOP_ACTION_UNDO}
};

enum desktop_action desktop_shortcut_resolve(
    uint8_t key,
    uint8_t modifiers
)
{
    if (key >= 'A' && key <= 'Z')
        key = (uint8_t)(key - 'A' + 'a');

    for (unsigned i = 0;
         i < sizeof(defaults) / sizeof(defaults[0]);
         ++i) {
        if (defaults[i].key == key &&
            defaults[i].modifiers == modifiers) {
            return defaults[i].action;
        }
    }

    return DESKTOP_ACTION_NONE;
}
