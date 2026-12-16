# TODO: open work

Keep only open tasks here. When a task is complete, record the result in its linked document and remove the entry.

## NOW

**Does sweeping the bin's second column after a verified scroll recover the farther image?**

With post-scroll tile reacquisition, the overlaid search wheeled to 1147 CSS pixels on Garden (5 looks left) and the below-caption search wheeled to 1147 on Orchard (16 looks left), 1291 on Garden (14 left) and 1430 on Cove (10 left). Lighthouse was already in the right column at 1147, 1291 and 1430, but both searches stayed on the left column and left-sidebar cues because peripheral cue slots filled with earlier DOM controls. Compare `reacquire-thumbnail-wheel` with a policy that looks across the bin's second column after a verified scroll before wheeling again. Keep both caption placements, both 18-image orders, the previous-position return, the first verified wheel and the 40-look and 60-action budgets fixed. Verify every wheel's native recipient and offset, and test whether the farther paths selectively restore only Lighthouse while preserving both adjacent recoveries. [Measured post-scroll wheels and remaining budgets](docs/BIN_RETURN.md#can-the-search-identify-a-second-thumbnail-to-scroll-after-the-bin-moves)
