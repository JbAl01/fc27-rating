# Kroppsprofil (body type i IGR): status og neste steg

Notat for å fortsette arbeidet senere (19.10.2026).

## Mål (eierens ønske)
Verktøyet skal måle **ingame-følelse**. Kroppstypen betyr mye for hvordan et kort føles: animasjoner, hvor smooth det er, og hvordan samme attributt slår ut (90 Agility på Mbappé-kroppen er ikke det samme som 90 Agility på et vanlig 83-kort). Kroppstypen skal veie mye, litt under attributtene, og særlig hjelpe å finne skjulte perler blant promokort og bronse-, sølv- og gull-evokort. Eierens erfaring går foran det EA sier. Rapid er fortsatt «WOW» selv om EA sier den er svekket. Lean Tall med Technical+ føltes «WOW» i FC 26.

## Ferdig og pushet
- **Data:** `fcrating/sources/futgg.py` `parse_body()` leser `bodytypeCode` og teksten «Body Type» og vekten fra FUT.GG-kortsiden. Kodene 1–9 er standardkroppene. Kode 10 og høyere er unike modeller, og der viser FUT.GG spillerens navn.
  - Kodene: 1 Lean Medium, 2 Average Medium, 3 Stocky Medium, 4 Lean Tall, 5 Average Tall, 6 Stocky Tall, 7 Lean Short, 8 Average Short, 9 Stocky Short.
  - Bekreftet med en probe 19.10: Mbappé, Haaland og Messi har 10 (Unik), Yamal 1, Bonmatí 8 og Ekitiké 4.
- **Henting:** basekort uten `bt` hentes på nytt i den vanlige kjøringen (900 per kjøring). Den nye kommandoen `python -m fcrating hent-kropp --minutter 60` går i bakgrunnen under dypsøket (jobb 2 i `oppdater.yml`), med 2,5 s pause mellom sidene (`config/sources.json` `body_delay_seconds`).
  - Én side per spiller, fordi promo- og evokort arver kroppen via `cli._fill_body`.
  - Cachen lagres trygt via en midlertidig fil og `os.replace`.
  - Omtrent 19 800 spillere. Rundt 2–3 døgn før alle er hentet.
- **Scoring:** `fcrating/body.py` (`BodyCard`), med config i `config/weights.json` → `body_profile`. Formelen er poeng = grunnpoeng(bygning × størrelse × posisjon) + forsterkning × smidighet + kombinasjon med PlayStyles, avgrenset per posisjon.
  - **Smidighet:** vektet snitt av Agility .4, Balance .3, Dribbling .15 og Ball Control .15, regnet som (snitt − 72) / 18, med tak 1,4.
  - **Forsterkning:** Lean Medium 1,0 … Stocky Tall 0, ganget med en skala per posisjon (W 3,0, ST 2,6, CAM 2,8, CM/FB 1,8, CDM 1,0, CB 0,6).
  - **Unike modeller:** størrelse fra høyden og bygning fra BMI, forsterkning +0,45 (maks 1,15), pluss et fast tillegg per posisjon.
  - **Kombinasjoner:** Technical, Rapid, Quick Step og Trickster på Lean- og unike kropper, First Touch på høye kropper, og Bruiser og Jockey for forsvarere. Taket er 1,5.
  - **Uten kroppstype:** finnes høyde og vekt, anslås kroppen fra dem med halv vekt. Ellers gir den 0 og en advarsel.
  - **Spenn:** test med samme attributter ga Lean Medium W 85,5 mot Stocky Tall W 78,0, altså ca. 7,5 poeng.
- **Gammel kroppstypejustering:** `feel.body_type` (±0,5) er satt til 0, så kroppen ikke telles to ganger.
- **Brukes overalt:** `model.rate_group` (feltene `body` og `body_detail`), `evolab.FastRater` (inkludert øvre grense med alle kombinasjoner), JS-rateren i `evolab_page.html` (`c.bd` og `R.bd`), Players-siden (raden «Kroppstype» og bonusene i utregningen), Evo Lab-detaljen (raden «Kroppstype»), `explain.py` (linjen «Kropp:») og fingeravtrykket i evolab-cachen (nå også med vekt).

## Endret 19.10 kveld (gjennomgang)
- **Forsterkning målt mot vanlig kropp:** forsterkningen måles nå mot en vanlig kropp (Average Medium = 0). Agility og Balance telles allerede i følelsen og off-balance, så kroppspoengene måler bare det kroppen legger til eller trekker fra.
  - Lean Medium +0,5, Lean Short +0,35, Lean Tall +0,3, Average Short +0,2, Average Tall −0,15, Stocky −0,1 til −0,3, unike modeller +0,4 (maks 0,7).
- **Mindre høydestraff for Lean:** Lean-kropper får bare halve høydestraffen i følelsen (`feel.height.lean_penalty_factor` 0,5).
- **Icons og Heroes:** de har ikke basekort, så kroppstypen hentes fra det beste spesialkortet deres (`fetch_bodies`), og kortene deles per spiller via `futgg.player_key`.
- **Evo Lab:** raden «Kroppstype» i Evo Lab regnes nå i nettleseren og viser tall før og etter evo.
- **Meta:** startnivået lagrer nå startkortene (`data/meta_start.json` → `cards`, fra 16.10) og regnes på nytt med dagens formel. Endringer i formelen ser dermed ikke lenger ut som at metaen beveger seg. Før var ST-nivået blåst opp med ca. 2,9.
- **Ny keeper-PlayStyle:** 1v1 Close Down (FC 27, erstatter Rush Out) er lagt inn. Før ga den 0.

## Lagt til 19.10 kveld (sammenheng)
- **Posisjonsjustering** (`weights.json` → `position_calibration`): IGR flyttes per posisjon, så medianen av IGR minus OVR blir 0 overalt. Rekkefølgen innen hver posisjon endres ikke. Justeringen er kalibrert 19.10 med kroppstype kjent for bare 2 676 kort, så den må kalibreres på nytt når alle er hentet: `python -m fcrating kalibrer-posisjon data/ea_players.json data/spesialkort.json --lagre`. Den brukes i model, FastRater og JS, på siden («posisjonsjustering» i utregningen) og i explain.
- **Skjult perle** (`fcrating/gems.py`, `weights.json` → `hidden_gem`): IGR mot snittet av kort med samme OVR (±1) i posisjonen. Et kort er perle når det er blant topp 2 % og minst +4 over snittet. Siden viser hva som løfter kortet. Filteret «skjulte perler» bruker både dette og løps-perlene.
- **Meta i spillet** (`fcrating/sources/futgg_usage.py`): FUT.GG «Most Used Players», med proffene (ca. 195 lag) og FUT.GG-lagene (ca. 335 000). Siden hentes én gang per kjøring i FUT.GG-delen av `fetch-specials` og lagres i `data/cache/futgg/bruk.json`. Den vises på kortene med eget filter. Den er ikke med i IGR, fordi bruk også styres av pris og hvor mange kort som finnes, men hver kjøring skriver en «Modellsjekk».
  - **Modellsjekk 19.10:** 85 kort proffene bruker hadde median topp 0,9 % i posisjonen hos oss, og ingen lå utenfor topp 10 %. 78 kort FUT.GG-lagene bruker hadde median topp 1,0 %.
  - **Kort vi ikke fant:** 86 av de brukte kortene fantes ikke hos oss, trolig nye promokort eller annen ID. Bør undersøkes.
- Om-siden har fått en egen del, «Slik regnes IGR».

## Lagt til 19.10 sent (selvkalibrering)
- **Kilde:** FUT.GG «pros» er 195 vanlige FUT-lag (Rare Gold, OTW, TOTW og Heroes), ikke lag fra turneringer med kortregler. FUT.GG-lagene er 335 000 vanlige FUT-lag. Begge teller like mye.
- **Kroppspoeng** (`fcrating/selfcal.py`): hver kjøring tilpasser en logistisk modell (sjanse for å bli spilt gitt IGR, per posisjon og kilde) med ett tillegg per kroppstype, felles og per familie (angrep / midtbane og back / midtstopper).
  - Modellen bruker én rad per spiller og posisjon, med IGR uten tidligere lærte poeng, og bare kroppstyper som er hentet (ikke anslåtte).
  - Tilleggene krymper mot 0 når få kort støtter dem (krever minst 4 spilte spillere med kroppen), og de sentreres. Halvparten brukes (50/50 hypotese/data), med tak ±1,0.
  - Tallene glattes over kjøringene og endres bare ved utslag på minst 0,2.
  - De lagres i `data/cache/kalibrering.json` og brukes fra neste kjøring via `load_config`, i `body_profile.learned`, `BodyCard.const` og `learn` i detaljene. Siden viser «(+x av det fra hva folk spiller)».
- **Posisjonsnivå:** regnes også automatisk hver kjøring (median IGR − OVR = 0, endres ved utslag på minst 0,3) og overstyrer `weights.json`. `kalibrer-posisjon` trengs ikke lenger.
- **Testliste:** `output/testliste.txt` (på siden som `/testliste.txt`, ikke lenket) har to deler: kort som spilles mye men ligger utenfor topp 5 % hos oss, og vanlige gullkort i topp 1 % som ingen spiller. Eieren tester bare disse.
- **Første måling 19.10:** 94 spilte spillere med kroppstype. Data sier at høye kropper (Average og Lean Tall) spilles mer enn IGR tilsier, særlig på midtbane og back (+0,6 etter halvering), og at unike kropper i angrep er litt overvurdert (−0,3).
- **Evo Lab:** de lange kildenotatene og «Sjekk selv» under evoene er fjernet fra siden. Notatene står fortsatt i `auto_evoer.json`.

## Lagt til 20.10 (filtre)
- **Players:** to nye filtergrupper som kan kombineres med alle de andre filtrene.
  - **Kropp:** bygning (Lean, Average, Stocky eller unik modell), størrelse og laveste kroppspoeng.
  - **PlayStyles:** knapper for hver PlayStyle. Ett klikk betyr at kortet har den, to klikk betyr PS+ og tre klikk slår den av. Alle valgte må finnes.
  - Kolonnen og sorteringen «Kropp» er lagt til, og «Kroppspoeng» kan brukes i «Ranger etter snittet av».
- **Evo Lab:** bygning og størrelse, og PlayStyle-knapper som regnes etter evoene (planen nå eller anslaget). Kolonnen og sorteringen «Kroppspoeng etter evo» er lagt til.
- **Likhet:** «Ligner på» og «Lignende» tar nå med bygningen (Lean 100, Average 50, Stocky 0) og om kortet har en unik modell (`run_ai.similar.features` kropp 1,2 og unik 0,6). «Lignende» på Players viser prosent.
- **Data:** `rate()` gir feltet `frame` (`body.frame_code`: bygning, størrelse, unik, anslått). Det ligger som r[43] i Players-dataene og som c[16] i Evo Lab-dataene.

## Rettet 20.10 (Evo Lab-omregning og likhet)
- **Omregning:** med «Ligner på» startet omregningen på nytt fra 0 % hvert 0,4 sekund, og ble aldri ferdig på mobil. Nå regnes bare det tabellen trenger.
  - En brukt evo kan aldri gjøre planen bedre, så verdien med alle evoer er et tak. Kortene regnes ovenfra og ned, og siden stopper når de 100 øverste er sikre. Resten regnes når de trengs, for eksempel ved «Vis 100 til» eller et nytt filter.
  - Ved sortering på «Likhet» får IGR-planen en rask reparasjon: planen uten de brukte evoene.
  - Målt med 6 brukte evoer (blant dem Technical, som berører 11 329 kort), på mobil-hastighet: «Plass etter evo» ca. 67 s og «Ligner på» Dembélé ca. 36 s, mot aldri ferdig før.
- **Likhet:** «Ligner på» og «Lignende» sammenligner nå hele kortet.
  - Bevegelse, følelse, høyde (den hadde falt ut via `run_ai.dropped`), vekt, bygning, unik modell, AcceleRATE, posisjonstall og hvor mange PlayStyles som er felles.
  - Mangler kortet høyde, vekt eller kroppstype, regnes det som et gjennomsnittskort på det punktet.
  - Kroppen har faste skalaer, og hvert tall kan bidra med høyst 3 standardavvik.

## Kroppsmodell 2 (20.10, eierens ønske)
- **Kroppen forsterker:**
  - Positive grunnpoeng gis med 35 % fast. Resten ganges med smidigheten fra 65 til 90 (`body_profile.flex`). En god kropp er altså verdt litt også på et lavt kort, og Evo Lab gir resten når evoene øker Agility og Balance.
  - Negative grunnpoeng gis alltid fullt.
- **Rykte** (`body_profile.reputation`, eierens liste): poeng uansett tall, ganget med posisjonsfaktoren. Nå står Mbappé +2,0, Dembélé +1,5, Kim Little +1,5 og Kanu (FUT Heroes) −1,5. Nye navn legges inn når eieren sier fra.
- **Unik modell:** ingen fast bonus.
  - Den forsterker smidigheten litt mer enn en vanlig kropp med samme bygning (`unique.amp_bonus` 0,25). Et smidig kort med unik modell får derfor ca. +0,6 til +0,8 på kant eller spiss, mens et tregt eller tungt kort får 0.
  - Kjente kropper får i tillegg rykte.
- **Rykte smitter** (`reputation.spread`): en kjent god eller dårlig *vanlig* kroppstype gir del av ryktet til andre kort med samme kroppstype, samme kjønn og nær høyde og vekt.
  - Delen er 50 % ved lik høyde og vekt, og 0 ved 4 cm eller 6 kg fra.
  - Pluss ganges med smidigheten (som flex), mens minus gis fullt.
  - Unike modeller deles ikke.
  - `cli._rep_frames` henter de kjente kroppene med høyde og vekt når kortene lastes.
- **Press Proven** (EA: «close control … at jog speed»):
  - Relevansen er hevet til A/S, og synergien er Ball Control, Dribbling og Agility, så gode driblere får mest.
  - Den har fått en egen kombinasjon med kroppen, 0,3/0,8.
- **Følelse med ball:** «Følelse» i tabellene, sorteringen og filtrene (Players og Evo Lab) er følelse + kroppspoeng. I IGR er de fortsatt to deler, så ingenting telles dobbelt.
- **Eierens tester** (`data/eier_tester.csv`, semikolon): tester med ball kan sammenligne kort fra ulike posisjoner. Hver kjøring skriver «Eierens tester: … enig». Første test: Little > Kanu.

## Eierens dokument 20.10 (ChatGPT: «Bodytype Community Tier System»)
- **Hva dokumentet er:** et forskningsopplegg med kandidater å teste, ikke en fasit. Det sier selv at belegget for spillerne er svakt (nivå C, Reddit-anekdoter).
- **Tatt inn:**
  - Unik betyr ikke best (var allerede gjort).
  - Kroppen vurderes per rolle (allerede `frame_points` per posisjon).
  - Korte, lette kropper er litt opp for W, ST og CAM.
  - Første prioritet fra communityen står i `reputation.community` med +0,5 (Messi, Neymar, R9, Ronaldinho, Maradona). Eierens egne vurderinger går foran.
- **Ikke tatt inn:** de sju animasjonskomponentene (left-stick, vending, stride og så videre). De kan ikke måles fra kortdata, bare testes i spillet. Testplanen i dokumentet er det samme som eierens tester (`data/eier_tester.csv`).

## Én modell, ingen dobbel telling (20.10)
Revisjonen fant 7 steder der samme effekt ble telt flere ganger. Alle er rettet, og `tests/test_ingen_dobbel.py` passer på at det ikke skjer igjen.

| Hva | Før | Nå (telles ett sted) |
|---|---|---|
| Høyde | i følelsen (EA: animasjonsfart) og i kroppstypens størrelse | bare i følelsen. Størrelsen gir forskjell bare for CB (rekkevidde) |
| Smidighet × kropp | forsterkning og fleks-regel | én forsterkning (Lean 0,8, Average 0, Stocky −0,2). Lean har 35 % fast grunn |
| Press Proven | PlayStyle-verdi, kroppskombinasjon og «vanskelig å stoppe» | bare PlayStyle-verdien |
| Rapid, Enforcer, Bruiser, Quick Step | PlayStyle-verdi og «vanskelig å stoppe» | bare PlayStyle-verdien. Stopp-tallet på siden viser dem fortsatt |
| Acceleration og AcceleRATE | i følelsen og i farten | bare i farten. Følelsen er kontroll med ball |
| Unik modell med rykte | generell unik-bonus og ryktet | bare ryktet. Community-rykte 0,8, omtrent som den generelle bonusen |
| Selvkalibrering | tall lært på en gammel modell ble brukt videre | forkastes når modellen endres (`model_signature`) |

Effektiv vekt per attributt i IGR (målt):
```
IGR-økning per attributtpoeng (80 -> 90, Lean Medium 178 cm, uten PlayStyles), i % av summen per posisjon
                      ST     W   CAM    CM   CDM    FB    CB
Agility             13.7  15.1  14.9  10.6   6.8   8.6   5.6
Acceleration         9.7  11.1   6.6   6.2   6.8  13.8  11.1
Balance             11.3  11.9  11.6   8.0   5.1   6.0   2.8
Reactions            8.9   7.9   9.1   8.8   8.5   6.0   7.4
Ball Control         8.1   9.5  10.7  10.6   5.9   6.0   2.8
Standing Tackle      0.0   0.0   0.0   7.1  16.1  12.9  17.6
Sprint Speed         7.3   7.9   5.0   3.5   5.1  11.2  11.1
Dribbling            8.1  11.1  10.7   5.3   2.5   5.2   0.9
Short Passing        1.6   3.2   6.6   9.7   6.8   4.3   2.8
Composure            4.8   4.0   5.8   7.1   4.2   3.4   3.7
Interceptions        0.0   0.0   0.0   4.4   9.3   5.2   7.4
Def. Awareness       0.0   0.0   0.0   1.8   7.6   6.0  10.2
Att. Position        8.1   4.8   4.1   0.0   0.0   0.0   0.0
Strength             3.2   1.6   0.8   0.0   4.2   1.7   5.6
Vision               0.0   1.6   5.8   6.2   2.5   0.0   0.0
Stamina              0.8   0.8   0.0   4.4   4.2   4.3   0.0
Finishing            6.5   3.2   3.3   0.0   0.0   0.0   0.0
Long Passing         0.0   0.0   0.8   5.3   3.4   0.0   0.0
Long Shots           1.6   2.4   3.3   0.9   0.0   0.0   0.0
Crossing             0.0   1.6   0.0   0.0   0.0   3.4   0.0
Heading Accuracy     1.6   0.0   0.0   0.0   0.0   0.0   3.7
Sliding Tackle       0.0   0.0   0.0   0.0   0.0   1.7   2.8
Shot Power           3.2   0.0   0.0   0.0   0.0   0.0   0.0
Curve                0.0   2.4   0.8   0.0   0.0   0.0   0.0
Jumping              0.0   0.0   0.0   0.0   0.0   0.0   2.8
Aggression           0.0   0.0   0.0   0.0   0.8   0.0   1.9
Volleys              1.6   0.0   0.0   0.0   0.0   0.0   0.0
Penalties            0.0   0.0   0.0   0.0   0.0   0.0   0.0
FK Accuracy          0.0   0.0   0.0   0.0   0.0   0.0   0.0
```

## Rettet 20.10 ettermiddag (CM-sjekk, Pedri)
- **Pedri nr. 1 på CM** er riktig ut fra dataene: rolle++ fra FUT.GG, mest verdifulle PS+ på CM (Pinged Pass+), Lean Medium med 92 smidighet og 92 balanse. Proffene bruker ham mye (12,8 %). Zidane taper på CM fordi han ikke har noen rolle der (bare som CAM).
- **Fartsvekt sjekket mot bruk**: å doble farten på CM flytter de brukte kortene fra snitt topp 0,81 % til 0,74 %. For lite til å endre modellen.
- **Roller som ikke er hentet ennå** (ca. 8 600 kort, mest under 75, pluss de 29 som manglet i FIFA Rosters-listen) ga 0 rollepoeng. Kjente kort har median + (65–84) og ++ (85+). Nå anslås de fra kort med samme posisjon og OVR (`impute_roles`), likt for Players og Evo Lab. Ekte roller fra FUT.GG overstyrer når siden er hentet.
- **Spesialkort** (ikoner, helter, promo) brukte bare EAs regel «++ i hovedposisjonen», så Zidane hadde 0 i rolle på CM og Beckenbauer 0 på CDM. Nå brukes FUT.GG sine ekte roller for alle kort som er hentet (500+ spesialkort), og regelen gjelder alle posisjonene for de andre.
- **Skjulte perler**: et kort er ikke skjult når OVR-en alene setter det i topp 2 % av posisjonen (Dembélé 90, Pedri 90, Formiga), eller når proffene eller FUT.GG-lagene bruker det. Gjelder både IGR-perler og løpsperler.
- **Kropp lest fra høyde og vekt** (unike modeller og kort uten kroppstype) er målt mot kortene der EA har satt kroppstypen. Kvinner fikk mennenes BMI-grenser og ble nesten alle lest som Lean (36 % treff, EA har 62 % som Average). Nå har de egne grenser (63 % treff). Caicedo og Debinha gikk fra +4,8/+4,6 til ca. +1,9/+1,8, og Dembélé er nr. 1 på kropp. Høydegrensene ble 171/184 (98 % treff for begge kjønn).
- **Midtstopper som henger på deg** (eier 20.10): fart 0,24 → 0,36 av IGR og Aggression 4 → 8 i ferdighetene. Testet mot proffenes og FUT.GG-lagenes midtstoppere: snitt topp 1,30 % → 1,10 %. Mer Strength eller «rask og sterk» ga ikke bedre treff. Backer uendret.
- **Løp uten ball** vises nå for alle utespillere unntatt midtstoppere. Det teller fortsatt bare i IGR for spiss, kant og CAM.
- **Sortering**: like verdier (Plass 0,1 % for nr. 4–9) sorteres etter IGR.

## Rettet 22.10 (torsdagssjekk)
- **De lærte kroppstilleggene ble aldri brukt.** Ratingen skriver `run_ai.dropped` inn i innstillingene, så signaturen som ble lagret med kalibreringen aldri stemte med neste kjøring, og tilleggene ble forkastet hver gang (posisjonsnivået ble brukt). Rettet i `model_signature`, med vakttest. Første kjøring etter rettelsen lærer på nytt, kjøringen etter bruker tilleggene.

## Lagt til 22.10 kveld (Matchup og kjemistil)
- **Matchup** (egen fane, `fcrating/matchup.py`): angriper mot forsvarer i fem dueller (fart, komme fri, nærkamp, 1 mot 1, luft), også kort etter beste evo-plan nå. Påvirker ikke IGR.
- **Kjemistil for fart**: AcceleRATE per kjemistil fra FUT.GG-kortsiden (`acct`) og fart per stil (entydig fra FUT.GG sine PAC-tall). Tallene per attributt for de andre hovedtallene finnes ikke uten nettleser (FUT.GG laster dem i nettleseren, API-et er stengt i robots.txt), så følelse og IGR per kjemistil venter på dem (`config/chem_styles.json` `boosts`).

- **Rykte 22.10:** Álvaro Carreras +1,5 (eier: mye bedre i spillet enn tallene, proffene bruker ham mot ikoner). Gir +1,05 som back og +0,45 som midtstopper i IGR (kroppen teller mindre der), og +1,5 i forsvarerens 1 mot 1 i Matchup.

## Endret 23.10 (følelse med ball, eier: Tsitaishvili mot Antony)
- Følelse: Dribbling 0,18 (var 0,06), Reactions 0,08 (0,18), Ball Control 0,10 (0,15), Composure 0,03 (0,06). Treffet mot proffenes kort endres knapt (snitt topp 1,57 -> 1,55 %).
- «Følelse med ball» (visning, eiertester, Matchup) = følelse + kropp + Rapid/Technical/Press Proven + svakfot (weights.json `feel_ball`). IGR har PlayStyles og svakfot i egne ledd, så ingenting telles to ganger.
- Eiertestene: begge enige på følelse med ball (Tsitaishvili 88,2 mot Antony 88,0; Little 95,6 mot Kanu 82,9).

## Lagt til 13.12 (Clubs, eier: «beste build per posisjon, ALT rated»)
- **Ny fane Clubs** (`fcrating/clubs.py`, data i `config/clubs.json`): beste arketype, høyde, vekt, attributter, PlayStyles og spesialisering per posisjon, med IGR. Ingen ny poenglogikk: samme modell, med det en menneskestyrt Pro ikke bruker tatt ut (løps-AI, Att. Position, roller).
- **Kropp i Clubs**: høyde og vekt flytter seks attributter i trinn (4 cm / 8 kg fra arketypens standardkropp), bekreftet mot eierens Maestro-skjermbilde. Kroppstypen (Lean/Average/Stocky, Short/Medium/Tall) regnes fra høyde og BMI og teller halvt (`estimated_factor`), fordi ingen vet om spillet sorterer en laget Pro i EAs kroppstyper. Uten halveringen valgte søket Lean-kropp nesten uansett, med 1–3 poeng.
- **Hva søket velger** (nivå 70, med de lærte kroppstilleggene): lav og lett for angripere og midtbane (Spark/Magician 5'5", Maestro 5'7", Finisher 5'10"), Progressor 6'1" som midtstopper, keepere 6'6". Vekten blir nesten alltid den letteste som gir to trinn lettere, som topp 100-klubbene (pro11: «most built» er minstevekten for alle arketypene).
- **Uenig med proffene** (topp 100, pro11 8.10): spiss: modellen har Spark og Magician over Finisher (1,2 IGR), proffene bruker Finisher (56 % av angriperne). Midtstopper: modellen har Progressor over Boss (1,5) og 6'1", proffene bruker Boss (49 % av forsvarerne) på 6'5". Mulige grunner: signatur-perks er ikke med (ingen tall), og høyde over «Tall» gir ikke mer rekkevidde i IGR (bare i Matchup). Ikke justert uten eierens dom.
- **Stamina** er beholdt som i modellen: i Clubs gjelder kortsiktig utmattelse, men ikke langsiktig (fifauteam), så verken mer eller mindre er begrunnet.
- **Spillestiler (13.12 kveld, eier: «klikk hvordan du spiller, få beste build»)**: 26 stiler over de 8 posisjonene. Ingen nye deler: stilen ganger vekter som finnes (blend, ferdighetsvekter, PlayStyle-kategorier, ball/løp i stopp), og IGR deler på summen, så skalaen står. Eneste tillegg er luftduellen fra Matchup for stilene som spiller i lufta (ST Target, CB Fysisk, CDM Fysisk anker), fordi IGR ikke har noe for faktisk høyde der. Første forsøk med bare opp-skruing endret nesten ingenting (Spark vant «Target» på 5'5"); med ned-skruing av det stilen ikke bruker og luftduellen gir Target-stilen Finisher 6'3" Lengthy (Target nr. 2) og CB Fysisk Progressor/Boss 6'5", som proffene.
- **Det stilene viser om modellen**: Spark vinner fortsatt mange angrepsstiler, også «Avslutter» (0,6 foran Finisher). På nivå 70 når alle arketypene 90+ i det meste, så forskjellen blir tak (Finisher 99 mot Spark 96 i Finishing) og signaturene, og der vinner Sparks fart, smidighet og lette kropp. Proffene velger Finisher likevel; perks er fortsatt det modellen mangler.

## Neste steg
1. Etter 1–2 kjøringer: sjekk i loggen at «Kroppstype kjent for X av Y kort» stiger, og at `hent-kropp` i dypsøket ikke feiler (`kropp.log`).
2. Sjekk kjente kort på siden: Mbappé og Messi (unik), Yamal (Lean Medium), Ekitiké og Barcola (Lean Tall), Haaland (unik og tung), en Stocky Tall-kant og et par bronse- eller sølv-evokort med Lean-kropp.
3. Juster tallene i `body_profile` etter eierens følelse. Eieren vil at kroppen skal veie mye.
4. Vurder egen sortering eller filter på kroppstype og et «skjult perle»-merke: god kropp, høy smidighet og lav OVR.
5. Valgfritt: et test-oppsett i Practice Arena (frame-telling) for å måle forskjeller mellom kroppstyper.

Research (to rapporter i samtalen 19.10) er grunnlaget: FUT.GG «What the Pros Use», EA Pitch Notes FC 26/27 (høyde styrer animasjonsfart og AcceleRATE) og ProClubsHQ (høyde og vekt endrer skjulte attributter). Det finnes ingen datamining av kroppstype-animasjoner, så tallene er en hypotese og kan justeres.
