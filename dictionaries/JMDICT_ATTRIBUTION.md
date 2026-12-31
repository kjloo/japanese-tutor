# JMdict English dictionary

The bundled `jmdict_english.zip` incorporates JMdict, copyright James
William Breen and the Electronic Dictionary Research and Development Group
(EDRDG). The adapted dictionary is distributed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
See the [JMdict project documentation](https://www.edrdg.org/jmdict/j_jmdict.html),
[EDRDG's attribution and license terms](https://www.edrdg.org/edrdg/licence.html),
and the bundled copies of the EDRDG terms and CC BY-SA license. Neither EDRDG
nor Yomitan endorses this adaptation.

The English data is from the Yomitan JMdict
[2026-12-31 legacy English release](https://github.com/yomidevs/jmdict-yomitan/releases/tag/2026-12-31).
The Yomitan project's MIT license notice is included; it does not replace
the JMdict data license.

## Rebuild

Use Python 3.13. Download the pinned legacy release and retrieve the former
app dictionary from Git LFS to retain the app's existing familiarity scores
and preferred reading order. This former archive contributes scores, not
glosses. The converter checks both inputs against their pinned SHA-256
hashes.

```sh
curl -fL -o JMdict_english_legacy.zip \
  https://github.com/yomidevs/jmdict-yomitan/releases/download/2026-12-31/JMdict_english_legacy.zip
git lfs fetch origin 3fb4cb1a1187e4e2c5948440835959fc280041c1
git show 3fb4cb1a1187e4e2c5948440835959fc280041c1:dictionaries/jmdict_english.zip \
  | git lfs smudge > previous_jmdict.zip
python3.13 scripts/refresh_jmdict.py JMdict_english_legacy.zip previous_jmdict.zip
```

The converter retains English string glosses in upstream sense order within
each spelling and reading. Structured-only records (e.g. Yomitan cross-reference
cards) are omitted. Matching spellings and readings keep the former app
archive's highest score for the same JMdict entry; new ones default to zero.
The upstream revision and attribution are retained, and Yomitan's automatic
update flag and URLs are removed. ZIP member timestamps are fixed and output
is byte-reproducible with the same Python/zlib toolchain.

Users normally get the refreshed archive with `git lfs pull` after updating
their checkout. Restart the app after replacing the archive; it is loaded at
startup.
