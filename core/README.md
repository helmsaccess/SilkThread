# Shared core

`silkthread_core/` is the only maintained copy of the code that both add-ons use.
The build copies it into each add-on:

| Add-on | Location in the built package |
| --- | --- |
| NVDA | `lib/silkthread_core/` |
| Orca | `silkthread/_backend/silkthread_core/` |

| Module | Content |
| --- | --- |
| `wire` | framing, channel names, version check |
| `messages` | names of channels, message types and attributes |
| `speech_messages` | the messages of the speech channel, their limits, parsing and writing |
| `braille_actions` | the action form of `braille_input` |
| `product` | name and version |

Rules, checked by the tests:

- Standard library only, no `orca`, `gi`, `wx` or NVDA module.
- Python 3.11 syntax and library: Orca 52 needs at least 3.11, NVDA 2026.3 runs 3.13.
- One flat package without subpackages; modules import each other relatively.
- `product.VERSION` is a placeholder in the source; the build writes the value of `VERSION`.
