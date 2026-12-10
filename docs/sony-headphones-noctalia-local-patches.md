# `estvoid/sony_headphones` (Noctalia Plugin) Local Patches Log

- **Plugin ID**: `estvoid/sony_headphones` (Noctalia community plugin)
- **Installed path**: `~/.local/state/noctalia/plugins/materialized/community/sony_headphones`
- **Base version**: `0.1.3` (`plugin_api = 18`)
- **Date recorded**: 2026-12-10
- **Hardware**: Sony LinkBuds S (MDR V2, NC/ASM subtype `0x17`)

This log documents local patches applied to the materialized `estvoid/sony_headphones` Noctalia plugin so they can be re-applied after plugin updates or on a fresh machine until fixed upstream.

---

## Patch 1: Fix malformed MDR V2 `0x17`/`0x19` ambient payload and read back `ambient_level` / `focus_voice`

### Symptom
Switching to Ambient / Transparency mode via the Noctalia Sony Headphones widget caused playback audio volume to drop drastically while external ambient sounds drowned out the headphones on Sony LinkBuds S.

### Root Cause
1. **Wrong packet layout in `_nc_payload()` (`scripts/sony_ctl.py`)**: Sent an 8-byte `0x15`-style payload (`[0x68, subtype, 0x01, 0x01, 0x01, 0x02, 0x00, level]`) to subtype `0x17` (`MODE_NC_ASM_DUAL_NC_MODE_SWITCH_AND_ASM_SEAMLESS`), which is a **7-byte** struct (`[0x68, 0x17, 0x01, effect, nc_asm_mode, ambient_sound_mode, ambient_level]`). The stray `0x02` (`NcValue::ON_DUAL` from the 8-byte WF-1000XM4 `0x15` layout) landed in byte 5 (`ambientSoundMode`, where only `0x00` Normal or `0x01` Focus on Voice are valid), `0x00` landed in byte 6 (`ambientSoundLevelValue`), and `level` overflowed into byte 7.
2. **Missing readback & max-level fallback**: `_parse_nc()` ignored bytes 5 (`focus_voice`) and 6 (`ambient_level`) in `0x67`/`0x69` replies, and `set-anc` / `cycle-anc` defaulted uncached `ambient_level` to `20` (maximum).

### Fix
- `scripts/sony_ctl.py`:
  - Fix `_nc_payload()` to emit the proper 7-byte `0x17` payload (`[0x68, 0x17, 0x01, effect, nc_asm_mode, voice, level]`) and 9-byte `0x19` payload (appending `[0x00, 0x00]` for Auto Ambient / sensitivity), clamping ambient level to `1..20` and using `0x00` (`NORMAL`) or `0x01` (`VOICE`) for `ambientSoundMode`.
  - Update `_parse_nc()` and `query_device()` to read `focus_voice` (`p[5] == 0x01`) and `ambient_level` (`p[6]`, preserving cached non-zero level when in ANC/Off).
  - Change the uncached default ambient level in `set_nc_mode()`, `cycle_nc()`, and `set-anc` from `20` to `10`.
- `tests/test_sony_ctl.py`: Update `PayloadTests` assertions for the 7-byte `0x17` / 9-byte `0x19` layouts and 4-tuple `_parse_nc()` return value.

---

## Re-applying & Verifying (Nushell)

```nu
cd ~/.local/state/noctalia/plugins/materialized/community/sony_headphones
# After applying the patch below (e.g. via `patch -p1 < patch.diff`):
python3 -m unittest discover -s tests -v
```

No Noctalia restart is required because `service.luau` spawns `python3 scripts/sony_ctl.py` on each command and poll.

---

## Exact Unified Diff (on top of `0.1.3`)

```diff
--- a/scripts/sony_ctl.py
+++ b/scripts/sony_ctl.py
@@ -404,26 +404,29 @@
 
 
 def _parse_nc(payloads):
-    """Returns (mode, subtype) or (None, None).
+    """Returns (mode, subtype, focus_voice, ambient_level) or (None, None, None, None).
 
-    WH-1000XM5 verified layout (7-byte RET 0x67 / NTFY 0x69):
-        [cmd, 0x17|0x19, 0x01, on_off, ambient_flag, focus?, x]
+    MDR V2 NC/ASM reply layout (RET 0x67 / NTFY 0x69):
+        subtype 0x17 (7 bytes): [cmd, 0x17, 0x01, on_off, ambient_flag, focus_voice, ambient_level]
+        subtype 0x19 (9 bytes): [cmd, 0x19, 0x01, on_off, ambient_flag, focus_voice, ambient_level, auto_asm, sensitivity]
         on_off: 0x00 = off, else on; ambient_flag 0x01 = ambient sound.
-    The subtype (0x17 for XM5, 0x19 for XM6) is remembered so the matching
-    set payload uses the same one the device answered to.
-    NOTE: the device does not echo the ambient level (0-20) in this reply,
-    so the level is tracked locally (last value we set, persisted in cache).
+        focus_voice: 0x00 = normal, 0x01 = focus on voice.
+        ambient_level: 1..20 (may be 0 when in ANC/Off).
+    The subtype (0x17 for XM5/LinkBuds S, 0x19 for XM6) is remembered so the
+    matching set payload uses the same one the device answered to.
     """
     for ftype, p in payloads:
         if len(p) >= 6 and p[0] in (0x67, 0x69) and p[1] in (0x17, 0x19):
             on_off = p[3]
             ambient_flag = p[4]
+            focus_voice = (p[5] == 0x01) if len(p) >= 6 else None
+            ambient_level = p[6] if (len(p) >= 7 and 0 <= p[6] <= 20) else None
             if on_off == 0x00:
-                return MODE_OFF, p[1]
+                return MODE_OFF, p[1], focus_voice, ambient_level
             if ambient_flag == 0x01:
-                return MODE_TRANSPARENCY, p[1]
-            return MODE_ANC, p[1]
-    return None, None
+                return MODE_TRANSPARENCY, p[1], focus_voice, ambient_level
+            return MODE_ANC, p[1], focus_voice, ambient_level
+    return None, None, None, None
 
 
 def _canonical_model(name):
@@ -547,12 +550,14 @@
         nc = sess.transact(P_NC_GET, expect_prefixes=(bytes([0x67]), bytes([0x69])))
         if not nc:
             nc = sess.transact(P_NC_GET_ALT, expect_prefixes=(bytes([0x67]), bytes([0x69])))
-        mode, subtype = _parse_nc(nc)
+        mode, subtype, focus_voice, ambient_level = _parse_nc(nc)
         if mode is not None:
-            # Ambient level is not reported by the device; the cached
-            # last-set value is kept as-is.
             state["noise_mode"] = mode
             state["nc_subtype"] = subtype
+            if focus_voice is not None:
+                state["focus_voice"] = focus_voice
+            if mode == MODE_TRANSPARENCY and ambient_level is not None and ambient_level > 0:
+                state["ambient_level"] = ambient_level
 
         state["connected"] = True
         state.pop("error", None)
@@ -562,23 +567,27 @@
         sess.close()
 
 
-def _nc_payload(mode: str, level: int = 0, subtype: int = 0x17) -> bytes:
-    """8-byte XM5-verified NC/ASM set payload (MamaJo3 golden bytes).
+def _nc_payload(mode: str, level: int = 10, subtype: int = 0x17, focus_voice: bool = False) -> bytes:
+    """MDR V2 NC/ASM set payload (7-byte 0x17 / 9-byte 0x19).
 
-    `subtype` defaults to 0x17 (XM5) and is 0x19 on XM6; it is taken from the
-    cached value the device last answered a GET on.
+    `subtype` defaults to 0x17 (XM5/LinkBuds S) and is 0x19 on XM6; it is
+    taken from the cached value the device last answered a GET on.
+    Layout for 0x17: [0x68, 0x17, 0x01, effect, nc_asm_mode, ambient_sound_mode, level]
+    Layout for 0x19: adds [auto_asm=0x00, sensitivity=0x00].
     """
     if subtype not in (0x17, 0x19):
         subtype = 0x17
-    level = max(0, min(20, int(level)))
+    level = max(1, min(20, int(level)))
+    voice = 0x01 if focus_voice else 0x00
+    tail = [0x00, 0x00] if subtype == 0x19 else []
     if mode == MODE_ANC:
-        return bytes([0x68, subtype, 0x01, 0x01, 0x00, 0x02, 0x00, 0x00])
+        return bytes([0x68, subtype, 0x01, 0x01, 0x00, 0x00, 0x01] + tail)
     if mode == MODE_TRANSPARENCY:
-        return bytes([0x68, subtype, 0x01, 0x01, 0x01, 0x02, 0x00, level])
-    return bytes([0x68, subtype, 0x01, 0x00, 0x00, 0x02, 0x00, 0x00])
+        return bytes([0x68, subtype, 0x01, 0x01, 0x01, voice, level] + tail)
+    return bytes([0x68, subtype, 0x01, 0x00, 0x00, 0x00, 0x01] + tail)
 
 
-def set_nc_mode(mac: str, mode: str, level: int = 0):
+def set_nc_mode(mac: str, mode: str, level: int = 10):
     mode = mode.lower()
     if mode not in (MODE_ANC, MODE_TRANSPARENCY, MODE_OFF):
         return {"success": False, "error": "Invalid mode: %s" % mode}
@@ -592,16 +601,17 @@
             % (model or "this model"),
         }
     subtype = prev.get("nc_subtype", 0x17)
+    focus_voice = bool(prev.get("focus_voice", False))
     sess = SonySession(mac, resolve_channel(mac, sdp_out))
     if not sess.open():
         return {"success": False, "error": "Could not connect to Sony RFCOMM"}
     try:
-        sess.transact(_nc_payload(mode, level, subtype))
+        sess.transact(_nc_payload(mode, level, subtype, focus_voice))
         prev.update(
             {"noise_mode": mode, "timestamp": int(time.time()), "connected": True, "mac": mac}
         )
         if mode == MODE_TRANSPARENCY:
-            prev["ambient_level"] = max(0, min(20, int(level)))
+            prev["ambient_level"] = max(1, min(20, int(level)))
         _save_cache(prev)
         return {"success": True, "mode": mode}
     finally:
@@ -619,7 +629,7 @@
         nxt = CYCLE_MODES[(CYCLE_MODES.index(current) + 1) % len(CYCLE_MODES)]
     except ValueError:
         nxt = MODE_ANC
-    level = cache.get("ambient_level", 20) or 20
+    level = cache.get("ambient_level") or 10
     # User-facing notifications are the service's job (noctalia.notify); the
     # CLI stays silent so a widget click fires exactly one notification.
     return set_nc_mode(mac, nxt, level)
@@ -655,7 +665,7 @@
         if not args.value:
             print(json.dumps({"success": False, "error": "Missing mode for set-anc"}))
             sys.exit(1)
-        level = _load_cache().get("ambient_level", 20) or 20
+        level = _load_cache().get("ambient_level") or 10
         print(json.dumps(set_nc_mode(mac, args.value, level), ensure_ascii=False))
     elif args.command == "set-ambient":
         if args.value is None:
--- a/tests/test_sony_ctl.py
+++ b/tests/test_sony_ctl.py
@@ -63,32 +63,40 @@
     def test_nc_payload_modes_and_subtype(self):
         off = sc._nc_payload(sc.MODE_OFF, 0, 0x17)
         anc = sc._nc_payload(sc.MODE_ANC, 0, 0x17)
-        tr = sc._nc_payload(sc.MODE_TRANSPARENCY, 7, 0x19)
+        tr17 = sc._nc_payload(sc.MODE_TRANSPARENCY, 7, 0x17)
+        tr19 = sc._nc_payload(sc.MODE_TRANSPARENCY, 7, 0x19)
 
+        self.assertEqual(len(off), 7)
+        self.assertEqual(len(anc), 7)
+        self.assertEqual(len(tr17), 7)
+        self.assertEqual(len(tr19), 9)
         self.assertEqual(off[0], 0x68)
         self.assertEqual(off[3], 0x00)
         self.assertEqual(anc[3], 0x01)
         self.assertEqual(anc[4], 0x00)
-        self.assertEqual(tr[4], 0x01)
-        self.assertEqual(tr[7], 7)
-        self.assertEqual(tr[1], 0x19)
+        self.assertEqual(tr17[4], 0x01)
+        self.assertEqual(tr17[5], 0x00)  # AmbientSoundMode::NORMAL (not 0x02)
+        self.assertEqual(tr17[6], 7)
+        self.assertEqual(tr19[1], 0x19)
+        self.assertEqual(tr19[5], 0x00)
+        self.assertEqual(tr19[6], 7)
 
     def test_nc_payload_clamps_level_and_subtype(self):
         high = sc._nc_payload(sc.MODE_TRANSPARENCY, 999, 0x17)
-        self.assertEqual(high[7], 20)
+        self.assertEqual(high[6], 20)
         low = sc._nc_payload(sc.MODE_TRANSPARENCY, -5, 0x17)
-        self.assertEqual(low[7], 0)
+        self.assertEqual(low[6], 1)
         self.assertEqual(sc._nc_payload(sc.MODE_ANC, 0, 0x99)[1], 0x17)
 
     def test_parse_nc(self):
-        anc = [(sc.TYPE_DATA, bytes([0x67, 0x17, 0x01, 0x01, 0x00, 0x02, 0x00]))]
-        tr = [(sc.TYPE_DATA, bytes([0x69, 0x19, 0x01, 0x01, 0x01, 0x02, 0x00]))]
-        off = [(sc.TYPE_DATA, bytes([0x67, 0x17, 0x01, 0x00, 0x00, 0x02, 0x00]))]
+        anc = [(sc.TYPE_DATA, bytes([0x67, 0x17, 0x01, 0x01, 0x00, 0x00, 0x00]))]
+        tr = [(sc.TYPE_DATA, bytes([0x69, 0x19, 0x01, 0x01, 0x01, 0x01, 12, 0x00, 0x00]))]
+        off = [(sc.TYPE_DATA, bytes([0x67, 0x17, 0x01, 0x00, 0x00, 0x00, 0x00]))]
 
-        self.assertEqual(sc._parse_nc(anc), (sc.MODE_ANC, 0x17))
-        self.assertEqual(sc._parse_nc(tr), (sc.MODE_TRANSPARENCY, 0x19))
-        self.assertEqual(sc._parse_nc(off), (sc.MODE_OFF, 0x17))
-        self.assertEqual(sc._parse_nc([]), (None, None))
+        self.assertEqual(sc._parse_nc(anc), (sc.MODE_ANC, 0x17, False, 0))
+        self.assertEqual(sc._parse_nc(tr), (sc.MODE_TRANSPARENCY, 0x19, True, 12))
+        self.assertEqual(sc._parse_nc(off), (sc.MODE_OFF, 0x17, False, 0))
+        self.assertEqual(sc._parse_nc([]), (None, None, None, None))
 
     def test_parse_battery(self):
         payloads = [(sc.TYPE_DATA, bytes([0x23, 0x00, 90, 1]))]
```
