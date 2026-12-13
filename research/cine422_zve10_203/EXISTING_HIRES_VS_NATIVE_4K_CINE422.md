# Existing ZVP_HIRES module vs native 4K Cine422 research

**Purpose:** keep the existing 4.9K-to-1080p feature distinct from the separate native 3840×2160 Cine422 port being investigated here.

## Existing ZVP_HIRES behavior

The repository's `include/zvp_hires.h` and `src/zvp_hires.c` describe an 11-site RAM-only mode that starts from a stock XAVC S 4K 29.97p/100M recording selection, keeps the 4.9K (4896×2760) sensor readout, and redirects the encoder path to 1920×1080 uncompressed UYVY 4:2:2. Its documented changes include an SSYC pool word, two VFX transfer-format sites, an APL0 candidate, an IMOLA chroma setter, an IMOLA input-width path, one AVC row profile/bitrate group, and one create-channel record.

The separate `ZVP_HIRES_MODE_49K_4K_150M` mode keeps the stock 4K 8-bit 4:2:0 profile and changes only three bitrate/peak/CPB fields. It is not a native 4K 4:2:2 mode either.

## What the new Cine422 work targets

The current `CINE422_4K_ENCODER_TRACE.md` investigates native 3840×2160 AVC rows 0–5 and the candidate create-channel tables for native 4K recording. It does not reuse or extend the 11-site 4.9K-to-1080p patch as a Cine422 4K patch.

The 4K table profile bytes have a structural match to AlphaPrism's reference implementation, but the ZV-E10 consumer mapping is still unresolved. One geometry cross-check also shows that the six-record create-channel candidate has five 4K-geometry records and one 1080p-geometry record; that makes a presumed one-to-one row pairing unsafe.

## Offline checks performed

The read-only `audit_avcam.py` now verifies the stock byte fingerprints for all 11 addresses used by the existing `zvp_hires` module against the pinned ZV-E10 2.03 `av-cam.bin`. The independent local check passed all 11 fingerprints.

This validates the file identity and stock bytes at those addresses only. The host-side mock tests for `zvp_hires` exercise controller preflight, mode transitions, and rollback behavior against simulated memory; they do not measure the actual camera's sensor cadence, encoder output, or recorded bitstream.

## Safety and scope decision

Keep the existing 11-site mode unchanged while the native 4K Cine422 route is investigated separately. Do not transplant 4K profile values from A6400/A7C, do not interpret a matching stock signature as proof of a call path, and do not install a new native 4K 4:2:2 patch until the exact ZV-E10 encoder/channel consumers and input-format path have been replayed offline.

No camera test is requested at this stage.
