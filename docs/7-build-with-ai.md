# 7. Build it with AI

The add-ons in this repository were built with an AI coding assistant (Claude Code), and that is the way I recommend.
With this repository as the example, **expect around 2 to 3 hours to a working mod** for an airport that looks like one
of the examples. Doing it all by hand is almost impossible for one person.

That time is an estimate from my own airports, not a promise. A scenery that is built differently, or a jetway with
unusual bones, takes longer. So do the test rounds in the sim and the finishing touches before a release.

## Why by hand is so hard

- The airport files are binary. You have to find the jetway records and change them without breaking the file.
- Every jetway needs new animations in its glTF, with the right axes, ranges and bone names, in every LOD.
- The module has to calculate, for every aircraft door, how far to turn, tilt and extend.
- An airport can have 100 jetways. Every position has to be right.

An AI assistant can write the scripts for this, run them, and check the numbers. You decide what is right.

## What you need

Use an assistant that can **read files and run commands on your PC**, such as Claude Code or ChatGPT's Codex. A chat
window alone isn't enough: it can't open the scenery or run the build. I have only used Claude Code for this.

Give it access to this repository and to a **copy** of the scenery package.

## A prompt to start with

Fill in the parts between `< >`:

```
I want to add moving jetways to <ICAO>, scenery <developer and name>, in MSFS 2024.

Read README.md and all files in docs/ first. Then look at example-yssy/, example-cyyz/, example-eddm/ and example-eddf/.
Use the script installer from example-eddm or example-eddf, not an exe.
A copy of the scenery is in <folder>. Never change the scenery in my Community folder without asking me.

Start with steps 1 and 2 of docs/2-add-an-airport.md. Tell me:
- which kind of airport record it has and which jetway models it uses
- which stands have two or three jetways, and how the extra ones are made
- which example fits best

Don't build anything yet. Don't guess: measure from the files, and say so when you are not sure.
```

Then go on in small steps:

1. **One stand first.** Have it build one stand with two jetways, and try that in the sim.
2. **Report what you see.** Send a screenshot and the module's log, and say which stand, aircraft and door it was.
3. **Then all stands**, the [EFB app](3-efb-app.md), and the [installer](5-release.md).

## What you still do yourself

- **Test in the sim.** The AI can't see whether a canopy goes through the fuselage. Most faults in these airports were
  found by looking.
- **Close MSFS** before anything is installed.
- **Keep a backup** of the scenery, and check that uninstalling puts every file back.
- **Check what you share.** Run `tools/check_repo.py`, and look inside the zip: no files from the scenery developer.
- **Don't believe "it works" without proof.** Ask what was tested and what wasn't. AI makes mistakes and can sound sure
  about them.

You don't have to be a programmer, but it helps if you can follow what it is doing. You are responsible for what you
release.
