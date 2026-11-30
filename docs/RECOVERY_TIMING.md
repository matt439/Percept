# Should recovery feedback persist?

The comparison starts with a recoverable change. In the controlled scene, Undo removes a temporary item. In the pinned AuraDream fixture, Restore returns a binned synthetic image to its original gallery. Both variants expose the same control at the same position. The persistent variant keeps it available until used. The timed variant withdraws it at 2000 virtual milliseconds.

## Reproduce the decision

Run from the Percept repository with a fresh output directory and the local Chrome and fixture prerequisites in the [adapter guide](ADAPTERS.md).

```powershell
python -m percept.recovery_timing --decklab C:\Projects\DeckLab --auradream C:\Projects\AuraDream --fixture-python C:\Projects\AuraDream\.venv\Scripts\python.exe --output artifacts\recovery-timing
```

Open `artifacts/recovery-timing/index.html` in an offline browser. Each finding opens its projected view, action and receipt. The gallery decision gives priority to preserving recovery after a delayed first observation while retaining a recovery made before expiry. The runner saves the schedules, source hashes, application pin, dependency versions and decision rule before starting any browser. It qualifies the controlled scene before running the four fresh gallery fixtures.

## What advances time

The browser clock is paused once the fixture is ready. At time zero the fixture records the visible, actionable cue and arms the timed variant's callback. Starting the observation phase advances the clock to its scheduled time. All charged looks in that phase occur with the clock frozen. An admitted pointer action advances time again immediately before delivery. Capturing, stopping and checking final state take zero virtual time. The number of looks measures the policy's search cost. Only the browser clock witnesses measure the time the cue was available.

| Schedule | Observation time | Pointer delivery if attempted | Use |
| --- | ---: | ---: | --- |
| Before expiry | 1998 ms | 1999 ms | Scene and app recovery control |
| First look at expiry | 2000 ms | 2001 ms | Test the inclusive expiry boundary |
| Delayed first look | 2001 ms | 2002 ms | Scene, unchanged repeat and app decision |
| Click at expiry | 1999 ms | 2000 ms | Test an action admitted from an earlier reading |
| Click after expiry | 1999 ms | 2001 ms | Repeat the late delivery beyond the boundary |

The scene records the browser timer callback, hit recipient, trusted click event and item list. An independent coordinate probe in a fresh context clicks the original location in both variants at 1999, 2000 and 2001 ms. The app fixture starts in the lightbox with one binned image. It uses the ordinary native Restore handler and disables the button's visibility transition in both variants so expiry has a single observable boundary. The evaluator checks the resulting gallery and bin membership and verifies the generation queue is empty. The result applies to this lightbox start, reference search and schedule.
