# Adding ASCII banners

Drop files into this folder and re-open the manager (`python setup-banner.py`).
Files starting with `_` or `.` (like this one) are ignored.

## .txt  (one banner per file)

    #!name My Banner        <- optional, shown in the menu
    #!theme fire            <- optional colour theme (matrix, neon, fire, ocean, ...)
    #!frame none            <- optional: never put a frame around this banner
    #!markup                <- optional: the art uses Rich markup like [bold red]x[/]
    (your art starts here)

## Title logos that never hard-code your word

    #!render solid          <- solid | shadow | half | fade | led | slash | window | hud | double | ribbon
    #!font 3                <- optional: 3 (narrow) or 5 (big); default picks what fits
    #!text {title}          <- optional: {title} = banner_title, {name} = name (from user_info.json)
    #!theme fire

The art is drawn at launch from `~/.my_bin/User/user_info.json`
(`"banner_title"` and `"name"`), so the word itself is never stored in a banner file.
See the `logo_title_*`, `logo_name_*` and `badge_*_title` banners.

No header at all is fine: the art is coloured with your chosen theme.
The "Force my theme on ASCII" setting overrides a banner's own `#!theme`.

## .json  (many banners per file)

    {"banners": [
      {"name": "Hi", "theme": "ocean", "art": "line1\nline2"},
      "[bold green]a plain string is treated as Rich markup[/]"
    ]}

Keep art under ~38 columns so it fits a phone screen. Avoid a backslash right
before a closing markup tag; use box characters like the slashes in a lattice instead.
