# Retrieval test results

45 questions. The LLM reads the top 5, so hit@5 is the number that matters most. hit@1 = correct passage ranked first. hit@5 = correct passage in the top 5. MRR = average of 1/rank (1.0 is perfect).

| Setup | Questions | n | hit@1 | hit@5 | MRR |
|---|---|---|---|---|---|
| keyword only | all | 45 | 62% | 89% | 0.73 |
| keyword only | exact | 6 | 50% | 67% | 0.56 |
| keyword only | words | 16 | 75% | 100% | 0.86 |
| keyword only | paraphrase | 17 | 59% | 94% | 0.73 |
| keyword only | table | 6 | 50% | 67% | 0.58 |
| meaning only | all | 45 | 82% | 96% | 0.89 |
| meaning only | exact | 6 | 50% | 67% | 0.58 |
| meaning only | words | 16 | 81% | 100% | 0.91 |
| meaning only | paraphrase | 17 | 88% | 100% | 0.93 |
| meaning only | table | 6 | 100% | 100% | 1.00 |
| keyword + meaning | all | 45 | 80% | 93% | 0.86 |
| keyword + meaning | exact | 6 | 67% | 67% | 0.67 |
| keyword + meaning | words | 16 | 88% | 100% | 0.94 |
| keyword + meaning | paraphrase | 17 | 82% | 100% | 0.90 |
| keyword + meaning | table | 6 | 67% | 83% | 0.71 |
| exact + keyword + meaning | all | 45 | 82% | 98% | 0.89 |
| exact + keyword + meaning | exact | 6 | 83% | 100% | 0.92 |
| exact + keyword + meaning | words | 16 | 88% | 100% | 0.94 |
| exact + keyword + meaning | paraphrase | 17 | 82% | 100% | 0.90 |
| exact + keyword + meaning | table | 6 | 67% | 83% | 0.71 |
| final (+ seat rule) | all | 45 | 82% | 100% | 0.89 |
| final (+ seat rule) | exact | 6 | 83% | 100% | 0.92 |
| final (+ seat rule) | words | 16 | 88% | 100% | 0.94 |
| final (+ seat rule) | paraphrase | 17 | 82% | 100% | 0.90 |
| final (+ seat rule) | table | 6 | 67% | 100% | 0.74 |

## Rank of the correct passage per question (- = not in top 10)

| Question | keyword only | meaning only | keyword + meaning | exact + keyword + meaning | final (+ seat rule) |
|---|---|---|---|---|---|
| What percentage of the earth's water is in the oceans? | 2 | 1 | 1 | 1 | 1 |
| At what scale is the setting out plan of the foundations prepared? | 1 | 1 | 1 | 1 | 1 |
| How is the modulus of subgrade reaction found from a plate load test? | 1 | 2 | 1 | 1 | 1 |
| How long must concrete or masonry be in place before backfill is put against an abutment? | 1 | 1 | 1 | 1 | 1 |
| What is centering in arch construction? | 4 | 1 | 2 | 2 | 2 |
| Rule of thumb for how many kg of reinforcement steel per cubic metre of RCC | 2 | 1 | 1 | 1 | 1 |
| What size of iron grating should be fixed at a roof rainwater pipe outlet? | 1 | 1 | 1 | 1 | 1 |
| What are the steps for casting an RCC roof slab? | 2 | 1 | 1 | 1 | 1 |
| What are the stringers of a wooden staircase? | 1 | 1 | 1 | 1 | 1 |
| For how many days should concrete be cured to limit shrinkage cracking? | 1 | 2 | 1 | 1 | 1 |
| How many angle valves does a typical bathroom need for the basin mixer and geyser? | 1 | 1 | 1 | 1 | 1 |
| What sizes do flush valves come in? | 1 | 1 | 1 | 1 | 1 |
| Which timber sections are used for door and window frames in houses? | 2 | 1 | 1 | 1 | 1 |
| What types of door and window handles are covered by IS 208? | 1 | 2 | 1 | 2 | 2 |
| Are blooms and billets finished or semi-finished steel products? | 1 | 1 | 1 | 1 | 1 |
| Which metals can be used for the clamps that hold stone cladding slabs in place? | 3 | 1 | 1 | 1 | 1 |
| What is a honed finish on stone? | 1 | 1 | 1 | 1 | 1 |
| How long does Snowcem cement paint last on an exterior wall and what does it cost? | 1 | 1 | 1 | 1 | 1 |
| How many pascals is one newton per square millimetre? | 1 | 1 | 1 | 1 | 1 |
| What does Table 1.10 specify? | - | - | - | 1 | 1 |
| Explain clause 3.9.7 | - | - | - | 1 | 1 |
| Which provisions refer to IS 1893? | 1 | 1 | 1 | 1 | 1 |
| Minimum thickness of insulation for roofs in a hot dry climate | 1 | 1 | 1 | 1 | 1 |
| Bearing capacity factors for different angles of shearing resistance | - | 1 | 4 | 4 | 4 |
| How many pounds are there in one kilogram? | - | 1 | - | - | 5 |
| What must a quality policy include under ISO 9001 QMS requirements? | 2 | 1 | 1 | 1 | 1 |
| Why does a construction project need more coordination between parties than a factory assembly line? | 1 | 1 | 1 | 1 | 1 |
| Which type of polyester is most important for building purposes? | 1 | 2 | 1 | 1 | 1 |
| What are translucent FRP roofing sheets made of? | 3 | 1 | 2 | 2 | 2 |
| Which flat glass has replaced sheet glass and plate glass? | 1 | 1 | 1 | 1 | 1 |
| Why does tinted window glass crack when the sun falls on it? | 1 | 1 | 1 | 1 | 1 |
| What is the 3-S partial precast building system? | 1 | 1 | 1 | 1 | 1 |
| How is a precast hollow column joined to its footing? | 1 | 1 | 1 | 1 | 1 |
| How does the Windsor probe test estimate concrete strength? | 2 | 2 | 2 | 2 | 2 |
| How much polymer is added to the slurry bond coat before patch plastering? | 1 | 1 | 1 | 1 | 1 |
| How do you choose the diameter of a tube well? | 1 | 1 | 1 | 1 | 1 |
| How many years can a well keep producing water if it is maintained properly? | - | 1 | 4 | 4 | 4 |
| What are feeders in a building's electrical supply? | 1 | 1 | 1 | 1 | 1 |
| How does an LED produce light? | 2 | 1 | 1 | 1 | 1 |
| What are the main types of battery cells? | 1 | 1 | 1 | 1 | 1 |
| What does an EPABX do? | 3 | 1 | 1 | 1 | 1 |
| How can I connect two phones to a single wall socket? | 1 | 3 | 1 | 1 | 1 |
| What are the in-home video sources for a home theater? | 1 | 1 | 1 | 1 | 1 |
| When did white light from LEDs become possible? | 4 | 1 | 2 | 2 | 2 |
| What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section? | 1 | 1 | 1 | 1 | 1 |