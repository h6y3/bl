# Work classes

The class lives inside the `rice` field and says what kind of ticket this is, so the ranking can be filtered by it.

| class | meaning | in `bl ls --rank`? |
|-------|---------|--------------------|
| `WORK` | lane work: someone can start it now (the default) | yes |
| `VERIFY` | the fix landed; only a live check remains | no |
| `HELD` | waits on a named gate (a decision, a date, an owner) | no |
| `DUPLICATE` | another ticket or pull request carries it | no |
| `STALE` | no longer relevant; close it | no |

## Using them

- `bl class ID VERIFY` changes only the class and logs a dated update. `bl rice ID R I C E --class HELD` sets both.
- `bl ls --rank --all-classes` shows every class with a class column; `bl ls --class HELD` lists one class.
- A HELD ticket names its gate in the update text and, when the gate is a date, puts the absolute date there. The groom checks held tickets for gates that have passed.
- VERIFY items are ranked separately and verified on a schedule, not mixed into lane fill. When the live check passes, close the ticket with the proof in the note. When the check waits on an event too rare to wait for, apply [rare-event-close.md](rare-event-close.md).
- DUPLICATE and STALE are not a parking place: close them with a note saying where the work lives or why it no longer matters.
<!-- lesson 2026-12-16: tickets whose fix had landed were ranking above startable work and consuming lane slots -->
