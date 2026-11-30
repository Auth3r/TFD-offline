"""Local preferences explicitly requested by the owner of this installation."""
# 2026-10-29: the owner asked that no further save backups be created.
SAVE_BACKUPS = False

# Offline entry covers installed playable instances independently of old live
# rotation dates. Set True only to reproduce the captured online calendar.
INSTANCE_CALENDAR_ENABLED = False

# Calendar-ending is withdrawn after a startup regression. Keep the captured
# pass/event calendar until a replacement is verified in the real client.
# The native calendar bridge is no longer injected by launcher_runtime.py.
PASSES_AND_EVENTS_ENDED = False

# Optional ISO country code for reproducing a shop's region restrictions.
# Offline profiles have no platform country; an unconfigured country must not
# turn every product with a country list into an unavailable product.
SHOP_COUNTRY_CODE = ''

# Explicit offline daily-challenge reset policy; UTC hour, independent of DST.
CHALLENGE_RESET_HOUR_UTC = 0
