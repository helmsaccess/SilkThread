# SilkThread protocol, version 5

The specification shared by both add-ons. It applies to all four combinations of
NVDA and Orca as client and server. The **server** is the screen reader in the
remote session; it produces speech and braille. The **client** is the screen
reader on the local computer; it outputs speech and braille and sends braille
input back.

Both add-ons are installed in matching versions. There are no fallbacks for
other versions.

For speech the server describes what is to be said and the client decides how it
sounds. A value is either not named, and then sounds as it does locally, or it
is a distance from the local value.

## Transport

- Two dynamic virtual channels, one connection each: `SILKTHREAD-SPEECH` and
  `SILKTHREAD-BRAILLE`.
- The server opens the channel in the session. On the client a bridge connects
  the channel with the screen reader: on Windows the RD Pipe library with a
  named pipe, on Linux a FreeRDP add-in with a Unix socket.
- The bridge reports the client to the server with one byte: `0x11` when the
  client is connected, `0x13` when it is gone. `0x13` comes before every further
  `0x11` on the same channel. Only the server receives these bytes; they are not
  part of a message.

## Messages

- One JSON object in UTF-8 per line, ending with `\n`, with a mandatory `type`.
- A line including its end is at most 262144 bytes. The limit applies to each
  line, however reads split the stream.
- Protocol errors: invalid JSON, duplicate keys, `NaN` and `Infinity`, an unknown
  type, an unknown or missing field, a wrong data type and a value outside its
  limit. Truth values and fractional numbers are not integers.
- Errors are detected in the order of the lines: a valid line is processed even
  if a faulty one follows in the same read.
- On a protocol error the receiver logs the error without content and drops the
  connection.
- A receiver validates a message completely before it uses anything of it.
  Reading a line yields plain values only, never objects of the screen reader.

## Connecting and version check

The first message of each side is

```json
{"type": "protocol_version", "version": 5, "channel": "SILKTHREAD-SPEECH", "software": "SilkThread NVDA 0.7.0"}
```

- The client sends it when its channel is connected, the server after each `0x11`.
- `software` names program and version of the sender, at most 128 printable
  characters: `SilkThread NVDA <version>` or `SilkThread Orca <version>`. It is
  for display. One exception: an Orca client asks only a peer whose text starts
  with `SilkThread Orca ` to stop sending the picture.
- `version` is checked first. With version 5 exactly the four fields shown are
  allowed, and `channel` must name the channel the message arrives on.
- A peer with another `version`, or whose first message is something else, is
  refused and the connection dropped. The refusal is announced; it names both
  software texts and the side to update, which is the one with the lower
  protocol version. The announcement heard is the one of the client. An NVDA
  client announces the same refusal at most every five minutes and does not try
  the refused channel again meanwhile, unless a client connects to the session
  again. An Orca client ends the session, since it would stay without speech; an
  Orca server logs the refusal.
- RDAccess, RD Access Orca Mod and Orca Remote use the channel `NVDA-SPEECH`.
  A client of SilkThread also accepts it, and a server also opens it while no
  client answers on `SILKTHREAD-SPEECH`. Only the first message above is
  exchanged there, with `SILKTHREAD-SPEECH` as its `channel`: it is refused as a
  different version. RD Access Orca Mod and Orca Remote as client announce this
  themselves; RDAccess as client does not know the message and says nothing.
- There is no further negotiation. A new field needs a new version. A new message
  type that is only sent to a peer that asked for it does not.

## Speech channel

After the greeting the client sends `output` as soon as it can speak. Only then
may the server speak.

### Messages of the client

#### `output`

Describes the local output completely; a new one replaces the old one. All
fields are mandatory.

```json
{"type": "output",
 "languages": ["de-DE", "en-US"],
 "voices": [{"id": "Anna", "name": "Anna", "lang": "de-DE"},
            {"id": "Tom", "name": "Tom", "lang": "en-US"}],
 "features": ["rate", "pitch", "range", "volume", "characters", "break", "capitals"]}
```

- `languages`: languages the client can speak. The first one is the language of
  its global voice. Empty if the synthesizer names none; the global voice then
  speaks every text.
- `voices`: voices that can be chosen one by one, with identifier, display name
  and language; may be empty. Identifiers are unique and the language of every
  voice matches an entry of `languages`. Voices without a language are not
  offered. If the list exceeds the limit, the client leaves out variants first,
  then voices from the end; `languages` stays complete.
- `features`: what has an effect at the client: `rate`, `pitch`, `range`,
  `volume`, `characters`, `break`, `phonemes`, `capitals`, `tone`, `sound`,
  `attributes`, `caps_lock`. The server ignores unknown entries. All fields and messages are
  valid even if the client does not name them; it then ignores the value and
  speaks the text. The exceptions are `attributes`, see
  [Settings between two NVDA](#settings-between-two-nvda), and `caps_lock`: only a
  client naming it gets the message [`caps_lock`](#caps_lock).

#### Other messages of the client

- `{"type": "progress", "utterance": 7, "mark": 3}`: all marks up to 3 are reached.
- `{"type": "done", "utterance": 7, "reason": "end"}`: the utterance is over;
  `reason` is `end` or `cancelled`.
- `{"type": "pong"}`: answer to `ping`.

### Messages of the server

#### `speak`

```json
{"type": "speak", "utterance": 7,
 "lang": "de", "punctuation": "some", "by": {"rate": 10},
 "parts": [{"mark": 1}, {"text": "Das Wort "},
           {"text": "house", "lang": "en"}, {"mark": 2},
           {"text": " bedeutet Haus."}]}
```

Every utterance is complete in itself; nothing carries over to the next one.
`utterance` and `parts` are mandatory, optional are:

- `lang`: language of the parts that name none.
- `voice`: an identifier from `voices`. An unknown one is not an error.
- `by`: distances for `rate`, `pitch`, `range` and `volume`, each optional.
- `punctuation`: `none`, `some`, `most` or `all`. If missing, the text is already
  prepared and the client speaks no punctuation.
- `capitals`: `spell` (announce capital letters) or `icon` (a sound). If missing,
  the client announces nothing.
- `kind`: `character` or `key`. The text is then a single character or a key
  name, and `parts` holds exactly one text part and nothing else. A space is
  audible as a `character`.

A part is exactly one of:

- `{"text": "…"}`, optionally with `lang`, `by` and `characters` (spell the text).
- `{"mark": n}`
- `{"break": n}`: pause in milliseconds.
- `{"phonemes": "…", "text": "…"}`: IPA and replacement text, both mandatory. A
  client that cannot speak phonemes speaks the text, or nothing if it is empty.

#### Other messages of the server

- `{"type": "cancel"}`: ends everything sent before.
- `{"type": "pause", "on": true}`: pause; `false` resumes.
- `{"type": "ping"}`
- `{"type": "tone", "hz": 440, "ms": 50, "left": 50, "right": 50}`: a beep with
  left and right volume.
- `{"type": "sound", "name": "focusMode"}`: a sound of the screen reader. `name`
  is not a path; the client looks it up in a fixed list and stays silent if it is
  missing there.

#### `caps_lock`

`{"type": "caps_lock", "on": true}` names the state of Caps Lock in the session.
The server sends it after `output` and after every change, only to a client that
names `caps_lock`. An Orca server sends it; an NVDA server sends it if the
synchronisation of Caps Lock is on there.

An Orca client names it and sets the local Caps Lock to that state while its
session window is active, because the RDP client hands the local state to the
session on every change of focus or size. On leaving, the local state from
before entering comes back, 100 ms later.

An NVDA client names it, too. Windows switches the lock only by an injected key,
which would go into the session while its window has the focus. So the client sets the
local Caps Lock to the reported state when another window gets the focus, and one second
after the end of the session. An NVDA server reports the same state to it through the attribute
`capsLockToggle`, also on the braille channel.

### Limits

| Value | Limit |
| --- | --- |
| Line | 262144 bytes including the line end; precedes all other limits |
| Text per utterance, with replacement texts | 65536 bytes of UTF-8, no control characters except tab and line break |
| Text with `kind` | 1 to 128 characters, no control characters |
| Parts per utterance | 1 to 4096 |
| `utterance`, `mark` | 1 to 2147483646, strictly increasing: `utterance` within the connection, `mark` within the utterance |
| `languages`, `voices` | at most 512 and 1024 entries |
| Voice identifier, voice name | 1 to 512 and 1 to 256 printable characters |
| Language code | 1 to 64 characters out of A-Z, a-z, 0-9 and hyphen |
| `features` | at most 32 entries of 1 to 32 printable characters |
| `by` | integer, -100 to 100 |
| `break` | 0 to 10000 ms, together at most 10000 ms per utterance |
| `phonemes` | 1 to 1024 printable characters |
| `tone` | 20 to 20000 Hz, 1 to 2000 ms, left and right 0 to 100 |
| `sound` | 1 to 64 characters out of A-Z, a-z, 0-9, underscore and hyphen |
| open utterances | 16 |

Control characters are those of the Unicode category Cc, and "characters" counts
code points. The sender keeps to the limits.

### From distance to heard value

Rate, pitch, range and volume are integers from 0 to 100, like the controls of
the client's screen reader. For each text part and value the client computes

> heard = local value for the language of the part + distances

The local value is the one in effect, including local changes by key. The
distances are `by` of the utterance, `by` of the part and, for NVDA only and for
pitch only, the client's own raise for remote speech. The sum is limited to 0 to
100 once at the end: pitch 40 with `by` -50 and 30 on the part gives 20.

Speech Dispatcher uses integers from -100 to 100. Conversion: `(value + 100) / 2`
with halves rounded up, and back `value × 2 - 100`.

### Languages and voices

Language codes are compared without case; two match if the part before the first
hyphen is equal. The client speaks with a code of its own list: the only match;
among several the identical code; without an identical one the part before the
hyphen, so that the synthesizer chooses the region (a client that cannot name a
language without region takes the usual one). Without a match the language is
missing.

The voice of a text part is the first that applies:

1. the voice the server asks for, if it speaks the language of the part,
2. the voice set the user selected by hand, if any, for every text,
3. the voice of the local voice set for the language,
4. the global local voice, if it speaks the language,
5. no voice, only the language: the synthesizer's default,
6. if the synthesizer lacks the language: the global local voice.

Text without a language is spoken by the global local voice. Local values always
come from the set selected by hand, else from the set of the language, else from
the global set, also when the server asks for a voice. Nothing in `speak` changes
saved settings of the client.

### Life of an utterance

An utterance is waiting, speaking or ended. The client speaks and reports in the
order of arrival: an utterance without audible content ends only when all earlier
ones have ended.

- Every `speak` is followed by exactly one `done`, and nothing more for that
  utterance. `end`: spoken completely, or there was nothing to hear; all marks
  count as reached. `cancelled`: not spoken completely, whatever the reason. An
  utterance made of several synthesizer jobs ends with the last one; if one is
  interrupted, the whole utterance is `cancelled`. Speech Dispatcher reports no
  end for characters and keys, so an Orca client sends `end` once it has handed
  them over.
- On a `cancelled` without its own `cancel` the server releases everything still
  pending and reports no unread mark as reached.
- `cancel` ends all waiting and speaking utterances; each gets its `done` with
  `cancelled`. Without an open utterance it is allowed and not answered, but the
  client still stops its output. The client answers at once, even if its
  synthesizer hangs. The server does not wait for the answer and ignores later
  reports. When ending, an Orca server waits at most one second for the `done` of
  an open utterance.
- `progress` covers all marks up to the named one, because synthesizers skip
  marks; the server passes them on in order, on `end` all remaining ones, on
  `cancelled` none. `progress` for a mark the open utterance does not have is a
  protocol error. Speech Dispatcher demands `701 BEGIN` before any other report,
  so an Orca server puts its own mark 1 at the start, except with `kind`.
- Only a server that can also resume sends `pause`; that is NVDA. An Orca server
  turns the pause of Speech Dispatcher into a cancel. While paused no waiting
  utterance starts or ends. After resuming nothing after the last reported mark
  is lost. `cancel` and the end of the connection lift the pause.
- A client sends `output` again whenever something in it changes. Open
  utterances continue or end as `cancelled`. A client that can no longer speak
  at all closes the connection.

### Timing

- 15 seconds from opening to `output`, then the server connects again.
- After `output` the server pings every 0.5 seconds. Without any message for 5
  seconds the client counts as lost.
- Speaking has no deadline.
- When the connection ends, the server completes every open utterance itself and
  the client falls silent, also out of a pause.

### Settings between two NVDA

An NVDA server may, with permission, operate settings of the local synthesizer.
This changes the client permanently and is not a speech request. The messages of
[Attributes](#attributes) serve it on the speech channel, but only if the client
names `attributes` in `features`; otherwise they are a protocol error. Orca never
names it and never sends them. Allowed are only `supportedSettings`,
`setting_<id>`, `available<Id>s` and `capsLockToggle`. Reading and writing works
only for settings the client offered in `supportedSettings`. The client checks
type, range and permission when applying.

## Attributes

Attributes describe state that can change at run time. They belong to the braille
channel; on the speech channel they exist only between two NVDA.

- `{"type": "attribute_request", "attribute": "<name>"}` asks for a value.
- `{"type": "attribute_value", "attribute": "<name>", "value": <JSON value>}`
  answers it. When the state changes, the responsible side also sends it unasked.
- On the braille channel the client sends `supportedSettings`,
  `displayDimensions` and `gestureMap` unasked right after the server's
  `protocol_version`; the server waits for them.
- The client answers requests for these at any time. An Orca server asks for
  `displayDimensions` every 0.5 seconds after the first one; the answer is the
  sign of life, and without any message for 5 seconds the client counts as lost.
- An unknown attribute and a value not of the form described here are protocol
  errors, also for values the receiver does not use.

General attributes:

- `timeSinceInput` (server, integer milliseconds from 0): time since the last
  input in the session. The client decides with it which side owns the braille
  display.
- `capsLockToggle` (server): state of Caps Lock in the session, `true`, `false`
  or, if the server does not know it, `null`. Only an NVDA client uses it; an
  Orca server reports `null`.
- `supportedSettings` (client, list of settings): the settings of the local
  output the server may read and change through `setting_<id>`. An Orca client
  reports an empty list.
- `setting_<id>` (both directions): value of one of these settings: integer,
  truth value or text; from the client also `null` if it does not name it.
- `available<Id>s` (client, on request): the possible values of a `DriverSetting`.
  The name holds `id` with a capital first letter and the rest lower case, for
  example `availableVoices` for `voice`.

### Form of the settings

`supportedSettings` is a list of at most 64 entries with unique `id`. Each entry
is a pair of class and fields; all fields are mandatory, others not allowed:

```json
[["NumericDriverSetting",
  {"id": "rate", "displayNameWithAccelerator": "&Rate", "displayName": "Rate",
   "availableInSettingsRing": true, "defaultVal": 50,
   "minVal": 0, "maxVal": 100, "minStep": 1, "normalStep": 5, "largeStep": 10}],
 ["BooleanDriverSetting",
  {"id": "rateBoost", "displayNameWithAccelerator": "Rate boos&t",
   "displayName": "Rate boost", "availableInSettingsRing": true, "defaultVal": false}],
 ["DriverSetting",
  {"id": "voice", "displayNameWithAccelerator": "&Voice", "displayName": "Voice",
   "availableInSettingsRing": true, "defaultVal": null}]]
```

- `id`: 1 to 64 characters, a valid Python identifier not starting with an
  underscore.
- `displayNameWithAccelerator`, `displayName`: text of 1 to 512 characters.
- `availableInSettingsRing`: truth value.
- `defaultVal`: for `NumericDriverSetting` an integer from `minVal` to `maxVal`
  (the other five numbers are integers too), for `BooleanDriverSetting` a truth
  value, for `DriverSetting` `null` or text of at most 512 characters.

`available<Id>s` is an object. Every key is a possible value of 1 to 512
characters, every value a pair of class and fields:

```json
{"Anna": ["VoiceInfo", {"id": "Anna", "displayName": "Anna", "language": "de_DE"}],
 "max": ["StringParameterInfo", {"id": "max", "displayName": "Max"}]}
```

`id` equals the key, `displayName` has 1 to 512 characters, `language` is `null`
or text of 1 to 64 characters.

## Braille channel

Attributes of the client:

- `displayDimensions`: `[columns, rows]` of the local display, at most 512 cells
  and 16 rows; `[0, 0]` means no display. Sent on every change.
- `gestureMap`: the gestures of the local display as
  `["GlobalGestureMap", {"<module.class>": {"<script>": ["<gesture>", …]}}]`; a
  single gesture may be a text instead of a list. `null` means the display has no
  map. An Orca client reports the empty map `["GlobalGestureMap", {}]`.

Attribute of the server:

- `brailleInputForms`: the input forms it accepts: `["action", "gesture"]` from
  an NVDA server, `["action"]` from an Orca server.

Message of the server:

- `{"type": "display", "cells": [...]}`: exactly columns × rows dot patterns from
  0 to 255. A picture of another length is from before a size change and is
  discarded. The client keeps the last picture and shows it again when the
  session gets the focus back.

Message of the client, `braille_input`, in one of two forms:

- Action form, understood by every server:
  `{"type": "braille_input", "action": a, "argument": n}` with `pan_left`,
  `pan_right`, `line_up`, `line_down`, `focus` (argument 0), `route` (argument is
  the cell), `dots` (argument is the dot pattern, 0 is the space bar alone) and
  `key` (argument 1 for Enter, 3 for Backspace).
- Gesture form, only if the server offers it:
  `{"type": "braille_input", "gesture": {"source": str, "id": str,
  "routingIndex": int|null, "model": str|null, "dots": int, "space": bool}}`.
  An NVDA client uses it so that the user's own gesture map applies.

## Example files

`examples/` holds data that the tests of every implementation run;
`examples.py` reads it with the Python standard library only.

- `{"$text": "a", "count": 3}` stands for `"aaa"`.
- `{"$list": …, "count": 3}` stands for a list of three entries, in which `"#"`
  is the number of the entry from 1 and `#` within a longer text its digits.
- `line` is a line verbatim without `\n`, `message` a message as an object.

| File | Content |
| --- | --- |
| `framing.json` | byte streams: `pieces` joined, or `hex`; `block` is the size of each read; `types` the `type` values in order, their number, or `"protocol error"` |
| `messages.json` | `hello` (first line of the peer on the speech channel, with the result), `client` and `host` messages that are `valid` (with `canonical` form where the sender writes it differently) or `invalid`, and `invalid_without_attributes` |
| `calculation.json` | conversion to and from Speech Dispatcher, heard values, distances of an Orca server, language codes and voice choice |
| `lifecycle.json` | sequences of an utterance |
