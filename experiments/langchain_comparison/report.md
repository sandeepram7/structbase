# LangChain and a vector database, next to our own search

Same OCR text, same embedding model, same questions. A result counts when it comes from the right page and holds the key phrase of the answer. The LLM reads the top 5.

| Search | Questions | First result right | In the top 5 | In the top 10 | Characters in the top 5 |
|---|---|---|---|---|---|
| LangChain, 1,000 character chunks, Chroma | 45 test questions | 30 of 45 | 38 of 45 | 42 of 45 | 3,706 |
| LangChain, 1,000 character chunks, Chroma | 30 rewrites | 22 of 30 | 26 of 30 | 28 of 30 | 3,665 |
| LangChain, 1,000 character chunks, Chroma + BM25 | 45 test questions | 29 of 45 | 40 of 45 | 41 of 45 | 3,810 |
| LangChain, 1,000 character chunks, Chroma + BM25 | 30 rewrites | 15 of 30 | 24 of 30 | 25 of 30 | 3,849 |
| LangChain, 2,000 character chunks, Chroma | 45 test questions | 26 of 45 | 34 of 45 | 39 of 45 | 7,463 |
| LangChain, 2,000 character chunks, Chroma | 30 rewrites | 17 of 30 | 25 of 30 | 26 of 30 | 7,206 |
| LangChain, 2,000 character chunks, Chroma + BM25 | 45 test questions | 23 of 45 | 35 of 45 | 39 of 45 | 7,852 |
| LangChain, 2,000 character chunks, Chroma + BM25 | 30 rewrites | 13 of 30 | 25 of 30 | 26 of 30 | 7,876 |
| LangChain, 1,000 character chunks with headings, Chroma | 45 test questions | 23 of 45 | 39 of 45 | 40 of 45 | 4,526 |
| LangChain, 1,000 character chunks with headings, Chroma | 30 rewrites | 21 of 30 | 27 of 30 | 29 of 30 | 4,600 |
| LangChain, 1,000 character chunks with headings, Chroma + BM25 | 45 test questions | 30 of 45 | 39 of 45 | 41 of 45 | 4,570 |
| LangChain, 1,000 character chunks with headings, Chroma + BM25 | 30 rewrites | 16 of 30 | 25 of 30 | 29 of 30 | 4,697 |
| LangChain, 1,000 character chunks with headings, Chroma + BM25 + reranker | 45 test questions | 28 of 45 | 38 of 45 | 41 of 45 | 4,624 |
| LangChain, 1,000 character chunks with headings, Chroma + BM25 + reranker | 30 rewrites | 15 of 30 | 27 of 30 | 27 of 30 | 4,552 |
| LangChain, finds 1,000 character chunks, reads whole pages | 45 test questions | 35 of 45 | 42 of 45 | 43 of 45 | 16,992 |
| LangChain, finds 1,000 character chunks, reads whole pages | 30 rewrites | 25 of 30 | 30 of 30 | 30 of 30 | 17,148 |
| Our pieces, in Chroma | 45 test questions | 37 of 45 | 43 of 45 | 43 of 45 | 4,160 |
| Our pieces, in Chroma | 30 rewrites | 25 of 30 | 30 of 30 | 30 of 30 | 4,998 |
| Our pieces, in numpy (vectors only) | 45 test questions | 37 of 45 | 43 of 45 | 43 of 45 | 4,160 |
| Our pieces, in numpy (vectors only) | 30 rewrites | 25 of 30 | 30 of 30 | 30 of 30 | 4,998 |
| StructBase search, as it runs | 45 test questions | 36 of 45 | 45 of 45 | gives 5 | 4,795 |
| StructBase search, as it runs | 30 rewrites | 19 of 30 | 29 of 30 | gives 5 | 5,032 |

## Can the chunks answer at all?

- 1,000 character chunks: 11,206 chunks. Key phrase cut apart or missing: none
- 2,000 character chunks: 5,645 chunks. Key phrase cut apart or missing: none
- 1,000 character chunks with headings: 11,514 chunks. Key phrase cut apart or missing: none

## Numpy or Chroma, same vectors

- numpy, compares with every vector: 1.9 ms per question
- Chroma, default settings: 2.0 ms per question; 100.0% of its top 5 are the true top 5

## Not in the top 5

**LangChain, 1,000 character chunks, Chroma, 45 test questions**

- For how many days should concrete be cured to limit shrinkage cracking? (rank 6)
- What types of door and window handles are covered by IS 208? (rank 6)
- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)
- What must a quality policy include under ISO 9001 QMS requirements? (rank 7)
- How can I connect two phones to a single wall socket? (rank 6)
- What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section? (not in the top 10)

**LangChain, 1,000 character chunks, Chroma, 30 rewrites**

- How much of the world's water is held in the seas? (rank 6)
- share of global water stored in oceans (rank 9)
- Mass per metre of SHS 72x72x4.8? (not in the top 10)
- 72 x 72 x 4.8 square hollow section weight kg/m (not in the top 10)

**LangChain, 1,000 character chunks, Chroma + BM25, 45 test questions**

- For how many days should concrete be cured to limit shrinkage cracking? (not in the top 10)
- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)
- How many pounds are there in one kilogram? (not in the top 10)
- What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section? (rank 9)

**LangChain, 1,000 character chunks, Chroma + BM25, 30 rewrites**

- How much of the world's water is held in the seas? (not in the top 10)
- What drawing scale is used for the foundation layout plan? (rank 6)
- What is the service life and price of Snowcem paint? (not in the top 10)
- kilogram to pound conversion factor (not in the top 10)
- Mass per metre of SHS 72x72x4.8? (not in the top 10)
- 72 x 72 x 4.8 square hollow section weight kg/m (not in the top 10)

**LangChain, 2,000 character chunks, Chroma, 45 test questions**

- What percentage of the earth's water is in the oceans? (rank 6)
- How is the modulus of subgrade reaction found from a plate load test? (rank 10)
- What are the stringers of a wooden staircase? (rank 6)
- For how many days should concrete be cured to limit shrinkage cracking? (not in the top 10)
- How many angle valves does a typical bathroom need for the basin mixer and geyser? (not in the top 10)
- Which timber sections are used for door and window frames in houses? (rank 6)
- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)
- Which flat glass has replaced sheet glass and plate glass? (not in the top 10)
- How many years can a well keep producing water if it is maintained properly? (rank 6)
- What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section? (not in the top 10)

**LangChain, 2,000 character chunks, Chroma, 30 rewrites**

- Dimensions of the grating at the outlet of a rainwater down pipe on a roof? (rank 10)
- What kind of flat glass is used today instead of sheet and plate glass? (not in the top 10)
- modern replacement for sheet glass (not in the top 10)
- Mass per metre of SHS 72x72x4.8? (not in the top 10)
- 72 x 72 x 4.8 square hollow section weight kg/m (not in the top 10)

**LangChain, 2,000 character chunks, Chroma + BM25, 45 test questions**

- How is the modulus of subgrade reaction found from a plate load test? (rank 6)
- For how many days should concrete be cured to limit shrinkage cracking? (rank 7)
- How many angle valves does a typical bathroom need for the basin mixer and geyser? (rank 6)
- What types of door and window handles are covered by IS 208? (not in the top 10)
- Which metals can be used for the clamps that hold stone cladding slabs in place? (not in the top 10)
- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)
- How many pounds are there in one kilogram? (not in the top 10)
- When did white light from LEDs become possible? (rank 6)
- What is the weight per metre of a 72 x 72 x 4.8 mm square hollow steel section? (not in the top 10)

**LangChain, 2,000 character chunks, Chroma + BM25, 30 rewrites**

- How much of the world's water is held in the seas? (not in the top 10)
- Convert 1 N/mm² into pascals (rank 6)
- modern replacement for sheet glass (not in the top 10)
- Mass per metre of SHS 72x72x4.8? (not in the top 10)
- 72 x 72 x 4.8 square hollow section weight kg/m (not in the top 10)

**LangChain, 1,000 character chunks with headings, Chroma, 45 test questions**

- How is the modulus of subgrade reaction found from a plate load test? (not in the top 10)
- What are the stringers of a wooden staircase? (rank 10)
- For how many days should concrete be cured to limit shrinkage cracking? (not in the top 10)
- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)
- How many pounds are there in one kilogram? (not in the top 10)

**LangChain, 1,000 character chunks with headings, Chroma, 30 rewrites**

- share of global water stored in oceans (rank 6)
- Dimensions of the grating at the outlet of a rainwater down pipe on a roof? (not in the top 10)
- kilogram to pound conversion factor (rank 9)

**LangChain, 1,000 character chunks with headings, Chroma + BM25, 45 test questions**

- How is the modulus of subgrade reaction found from a plate load test? (rank 6)
- For how many days should concrete be cured to limit shrinkage cracking? (not in the top 10)
- Which metals can be used for the clamps that hold stone cladding slabs in place? (rank 7)
- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)
- How many pounds are there in one kilogram? (not in the top 10)

**LangChain, 1,000 character chunks with headings, Chroma + BM25, 30 rewrites**

- How much of the world's water is held in the seas? (rank 6)
- What is the service life and price of Snowcem paint? (rank 7)
- kilogram to pound conversion factor (not in the top 10)
- modern replacement for sheet glass (rank 7)
- Mass per metre of SHS 72x72x4.8? (rank 6)

**LangChain, 1,000 character chunks with headings, Chroma + BM25 + reranker, 45 test questions**

- How is the modulus of subgrade reaction found from a plate load test? (rank 8)
- What are the stringers of a wooden staircase? (rank 7)
- For how many days should concrete be cured to limit shrinkage cracking? (not in the top 10)
- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)
- How many pounds are there in one kilogram? (not in the top 10)
- What are translucent FRP roofing sheets made of? (rank 7)

**LangChain, 1,000 character chunks with headings, Chroma + BM25 + reranker, 30 rewrites**

- What is 1 kg in lb? (not in the top 10)
- kilogram to pound conversion factor (not in the top 10)
- Mass per metre of SHS 72x72x4.8? (not in the top 10)

**LangChain, finds 1,000 character chunks, reads whole pages, 45 test questions**

- For how many days should concrete be cured to limit shrinkage cracking? (rank 6)
- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)

**LangChain, finds 1,000 character chunks, reads whole pages, 30 rewrites**

- none

**Our pieces, in Chroma, 45 test questions**

- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)

**Our pieces, in Chroma, 30 rewrites**

- none

**Our pieces, in numpy (vectors only), 45 test questions**

- What does Table 1.10 specify? (not in the top 10)
- Explain clause 3.9.7 (not in the top 10)

**Our pieces, in numpy (vectors only), 30 rewrites**

- none

**StructBase search, as it runs, 45 test questions**

- none

**StructBase search, as it runs, 30 rewrites**

- How much of the world's water is held in the seas? (not in the top 10)

