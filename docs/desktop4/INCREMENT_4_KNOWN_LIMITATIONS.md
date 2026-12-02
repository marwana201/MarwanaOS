# Increment 4 — Known Limitations

1. GUI verification entirely pending — floating capsule, minimized
   indicator, panel clearance are code-reviewed but not seen.
2. relwidth capsule math assumes symmetric margins; extreme aspect
   ratios (<260px) fall back to flush bar.
3. Notification Center bottom padding now footprint-aware but other
   panels (QS anchored y=-64, Overview centered) were tuned for the old
   flush bar — QS may sit slightly high relative to capsule; cosmetic.
4. Desktop chrome strings remain literal (tr() migration open).
5. No live pin-shuffle animation (documented choice).
6. Window Overview previews rejected (no reliable capture path).
