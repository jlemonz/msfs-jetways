# 6. Lessons and pitfalls

Things that went wrong at the first nine airports, and what fixed them.

## The jetway doesn't move at all

| Seen | Cause and fix |
|---|---|
| A copy spawned by an MSFS 2024 (`0x113`) airport record ignores your animations | The sim controls that object itself. Point the record at an invisible object and place the copy as ordinary scenery on the same spot |
| Only the canopy stays still | Animations copied from the original are matched by `ASOBO_unique_id`. If you rename nodes, update the retargeting ids too (`Gltf.save()`) |
| It moves close by, but not from further away | The simpler LODs use other bone names or have no animations. Add them to every LOD |
| Your objects don't show | Another package's exclusion hides them. Try package order hint `CUSTOM_AIRPORT`, as the scenery uses |

## It stands in the wrong place

- **End to end, with the cab where the pillar should be.** In a merged model, the cluster on the ground can be the
  rotunda's pillar and not the wheels. Check it against a screenshot.
- **Two airports at once.** Turn off Asobo's own version of the airport when an add-on replaces it.
- **The fixed jetway is a different model** from the animated one, with another height and length. Copying its length but
  keeping the normal height looked best at YSSY.

## It doesn't reach the door

- The sim's IK limits are not the real reach. The tunnel sections may extend further as long as they still overlap.
- A short version of a jetway may not reach. Use the long version at that stand.
- Some aircraft list a door height that is off. The 747-8 needed a 1 m correction.

## It moves strangely

- **Wheels lift off the ground.** The tilt and the leg ran at different speeds. Make both finish with the telescopes.
- **Wheels twist.** The wheel axle isn't the same axis in every model. Take it from the original's wheel animation.
- **The canopy floats away for a moment.** A rotation key flipped sign. Make neighbouring quaternions continuous.
- **The canopy goes into the fuselage.** Don't amplify its movement. First check that all its parts move.

## It looks too bright at night

At CYYZ the copies glared at night, although the same model looked normal as the original. The cause is **not known**.
Scaling down the night glow and the cab lamps fixed the look. Always check your airport at night.

## Files and caches

- MSFS caches each package's scenery in `LocalCache\SceneryIndexes`. Delete the index of every package you change.
- A change to the airport file, or to objects that must exist when the airport loads, needs a sim restart.
- If you replace text inside a BGL in place, keep it exactly the same length.
- After a scenery update the installer must run again. Check file hashes, so it never patches a version it doesn't know.
- If the module does nothing, look in both `WASM\MSFS2024\<package>\work` and `WASM\MSFS2020\<package>\work` for its log.

## Choosing doors

- Jetways take doors front to back and never cross.
- A narrow-body gets one jetway.
- A wide-body at a stand with one jetway docks at L2, as at many real gates.
- A door chosen in the app always wins.
