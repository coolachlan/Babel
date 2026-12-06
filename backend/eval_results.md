# Babel retrieval eval

29 vague queries against a 32-item sample library.

| Embedder | Top-1 | Top-5 | MRR | Text top-1 | Image-only top-1 | Avg query | Ingest |
|---|---|---|---|---|---|---|---|
| fake-hash@768 | 41% | 72% | 0.56 | 58% | 10% | 1 ms | 0.9 s |
| google/embeddinggemma-2@768 | 100% | 100% | 1.00 | 100% | 100% | 65 ms | 4.1 s |

Rank of the expected item per query (— = not found in top 50):

| Query | Kind | fake-hash@768 | google/embeddinggemma-2@768 |
|---|---|---|---|
| reel where someone stitches a fish onto a purple t-shirt | brief example | 1 | 1 |
| sewing tutorial, purple shirt, a song in the background, saved a week ago on instagram | brief example, follow-up detail | 1 | 1 |
| job internships for the US small business administration in washington dc | brief example | 1 | 1 |
| government internship in the capital for students | paraphrase | 2 | 1 |
| edit of a 2000s pop star in court, grungy electronic music | brief example | 2 | 1 |
| japanese flavored fish dinner idea | paraphrase | 1 | 1 |
| mossy temple painting for my game world | paraphrase | 2 | 1 |
| warm cozy room inspiration with string lights | paraphrase | 1 | 1 |
| why are my bicycle brakes making noise | question form | 1 | 1 |
| that gothic building with sanders theatre | paraphrase | 1 | 1 |
| marcus aurelius quote about controlling your mind | paraphrase | 1 | 1 |
| tips for a swiss cheese plant | synonym (monstera) | 18 | 1 |
| making noodles by hand | paraphrase | 3 | 1 |
| chill music for studying | paraphrase | 4 | 1 |
| present for nina's mother | paraphrase | 4 | 1 |
| it's for point 5, by annenberg or memorial hall | brief example | 1 | 1 |
| how to start jogging as a beginner | paraphrase | 1 | 1 |
| do students have to pay income tax | paraphrase | 1 | 1 |
| knitting a winter hat | paraphrase | 8 | 1 |
| photo of the starry night sky | image only | 5 | 1 |
| the sun setting over the ocean | image only | 2 | 1 |
| pine trees in a forest | image only | 28 | 1 |
| city buildings at night with lit windows | image only | 31 | 1 |
| a red apple | image only | 15 | 1 |
| snowy mountain peaks | image only | 1 | 1 |
| screenshot of a bar chart | image only | 2 | 1 |
| pastel color palette swatches | image only | 20 | 1 |
| screenshot of a note about the dentist appointment | image only (text in image) | 16 | 1 |
| a yellow smiley face | image only | 7 | 1 |
