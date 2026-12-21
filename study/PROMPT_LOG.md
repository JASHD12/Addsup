# Prompt log

Each arm gets at most five prompt revisions, on development companies only (rule 5).
One line per revision: date, prompt file, revision number, SHA-256 of the file, the
development run (record path) that led to it, and why. The prompts live in
`src/addsup/analyst/prompts/`; `addsup.analyst.arms.base.prompt_hashes()` prints the hashes.

Revision 0 is the first version, written before any run on any model.

| Date | Prompt | Revision | SHA-256 | Development record | Why |
|---|---|---|---|---|---|
| 2026-12-21 | aggregator.md | 0 | a17dc86f5a4e17d31ebbd8222925ed29e9f3f34361f98116504c809d38e4418d | none | first version |
| 2026-12-21 | analyst.md | 0 | f03272017d8dd876f4a3ef171784b1db72719a593b4885b24f3f8f104ddb4c9b | none | first version |
| 2026-12-21 | debater.md | 0 | b4cd4d85406d86e347b16cc95732ad9bd8553952c95e4b00f417d4377675436c | none | first version |
| 2026-12-21 | referencer.md | 0 | b52fa986c5fa79d17a700d41fbdbf3c622037c193d669cfe1acdec47b464c2af | none | first version |
| 2026-12-21 | reviewer.md | 0 | c508f79bbc2ab11829e6bede0ac8522bdd38b819ebaa17c8623f647fa596ec1e | none | first version |
| 2026-12-21 | reviser.md | 0 | 1c48621592216f7ae98a6882dcd4e9d1c79af3cc2ac134c3e2983294fb96d333 | none | first version |
| 2026-12-21 | specialist.md | 0 | 939e478cc59a910926934b346d37e05061bc53377d07efb49e44aacb1409086d | none | first version |
| 2026-12-21 | v6_write.md | 0 | ec05f3e36035571ca8ce0c3831fbc8ecce91a92cab5757808104794cee654151 | none | first version |
