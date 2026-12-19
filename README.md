# Bakaláři for HomeAssistant

[![CI](https://img.shields.io/github/actions/workflow/status/schizza/bakalari-ha/ci.yml?branch=main)](https://github.com/schizza/bakalari-ha/actions) [![Validate](https://img.shields.io/github/actions/workflow/status/schizza/bakalari-ha/validate.yml?label=hassfest%20%26%20HACS&branch=main)](https://github.com/schizza/bakalari-ha/actions) [![HACS Custom](https://img.shields.io/badge/HACS-Custom-blue.svg)](https://hacs.xyz) [![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.2.3%2B-41BDF5)](https://www.home-assistant.io/) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![GitHub Downloads](https://img.shields.io/github/downloads/schizza/bakalari-ha/total?label=downloads%20%28all%20releases%29)
![Latest release downloads](https://img.shields.io/github/downloads/schizza/bakalari-ha/latest/total?label=downloads%20%28latest%29)

Integrace Home Assistantu se školním systémem Bakaláři.
Rozvrh, známky, úkoly, zprávy a absence všech dětí jako senzory, události a seznamy úkolů, nad kterými lze stavět automatizace i dashboardy.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dashboard-rodina-dark.png">
  <img alt="Rodinný dashboard postavený na integraci Bakaláři" src="docs/dashboard-rodina-light.png">
</picture>

Dashboard na obrázku je složený z karet [Bakaláři Cards](https://github.com/schizza/bakalari-ha-frontend), které se instalují zvlášť přes HACS.
Další rozložení a náhledy všech karet jsou v části [Karty pro Lovelace](#karty-pro-lovelace).

## ☕ Podpořte vývoj

[![GitHub Sponsors](https://img.shields.io/badge/GitHub-Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/schizza)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-schizza-ff5e5b?logo=kofi&logoColor=white)](https://ko-fi.com/schizza)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-schizza-ffdd00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/schizza)

Integrace je zdarma a zůstane.
Vzniká ale po večerech, když děti spí a Bakaláři zrovna nevrací chybu 500.
Pokud vám ušetřila aspoň jedno „a kdy je ta písemka?!", pošlete pár šušňů na kafe.
Bakaláři vám to nepřipomenou, já ano. :)

## Co integrace umí

- **Více dětí v jedné integraci**, každé dítě je samostatné zařízení se svými senzory.
- **Rozvrh** na aktuální týden a týden před i po, včetně změn, suplování a odpadlých hodin.
- **Známky** po předmětech s průměry, podepisování známek ze služby i z karty, událost při nové známce.
- **Domácí úkoly** jako senzor i jako seznam úkolů (`todo`), odškrtnutí se propíše zpět do Bakalářů.
- **Zprávy a nástěnka** z Komensu, s podepisováním a událostí při nové zprávě.
- **Absence** s procentem zameškaných hodin proti hranici školy, po předmětech i po dnech.
- **Události a WebSocket API** pro automatizace a vlastní karty.

Komponenta je postavená na knihovně [async-bakalari-api3](https://github.com/schizza/async-bakalari-api3).

## Instalace (HACS)

1. V HACS → **Integrations** → menu (⋮) → **Custom repositories**
2. URL: `https://github.com/schizza/bakalari-ha`, Category: **Integration**
3. Nainstaluj, restartuj HA.
4. **Settings → Devices & Services → Add Integration → "Bakaláři"**, tím se komponenta nainstaluje a stáhne se do cahce seznam škol.
5. V nastavení integrace se pak přidavají jednotlivé děti.

## Jedna položka integrace

Integrace je jeden „hub“, do kterého patří všechny děti i školy.
Přidat ji lze jen jednou, další pokus Home Assistant odmítne.
Pokud máte z dřívějška položek více, zobrazí se v **Nastavení → Opravy** upozornění.
Služby `bakalari.*` totiž pracují jen s první nastavenou položkou, děti z dalších položek pro ně neexistují.
Děti z ostatních položek přidejte přes **Konfigurovat → Přidat nové dítě** do jedné položky a zbylé položky odeberte.

## Senzor

- Zprávy
  - tento senzor stahuje zprávy za poslední měsíc
  - zprávy je možno podepisovat přímo ve Frontendu
  - TODO: všechny zprávy za školní rok - problém je v limitu pro `recorder`\
  v plánu je lokální cache, aby se "nezatěžoval" senzor

- Nástěnka
  - senzor `Nástěnka` stahuje připnuté zprávy na nástěnce
  - data jsou stejná jako klasické zprávy, jen se stahují z jiného endpointu
  - k zobrazení nástěnky v `Lovelace` je možné použít kartu `Zprávy` s\
nastaveným senzorem na `Nástěnka`
 
- Rozvrh
  - tento senzor stahuje rozvrh na aktuální týden +- 7 dní

- Absence
  - senzor `Absence` stahuje absenci dítěte z endpointu `absence/student`
  - stav je celkové procento zameškaných hodin za školní rok, počítá se z rozpisu po předmětech
  - pokud škola rozpis po předmětech neposkytuje (oprávnění `ShowAbsencePercentage`), je stav `unknown` a k dispozici zůstávají počty hodin v atributech
  - při nové nebo změněné absenci se odpálí událost `bakalari_new_absence`

- Známky
  - každý předmět má nyní svůj vlastní senzor
  - lze podepisovat známky - buď jednotlivě u každé známky nebo hromadně v záhlaví Lovelace karty\
  u nepodepsné známky se zobrazí ikona podpisu, která je proklikávací.
  - původní senzor `all_marks` udržuje pouze metadata pro Lovelace kartu
  - ze školního serveru se již stahují všechny známky, zrušen limit 30 posledních
  - známky jsou agregované per-předmět a per-child
  - zobrazení poslední přijaté známky nadále funguje bez rozdílu
  - přidána možnost `fire_event` pro vyvolání události při nové známce, bude sloužit k oznámení např. v mobilní aplikaci
  - přidána možnost Websocketu
  - známky lze nyní podepsat zavoláním `service_call` - `mark_as_seen` nebo `sign_all_marks`

Příklad metadat v senzoru `Všechny známky`

```yaml
friendly_names:
  - Český jazyk a literatura
  - Matematika
  ...
mapping_names:
  "2":
    name: Český jazyk a literatura
    abbr: ČJ
  "10":
    name: Matematika
    abbr: M
sensor_map:
  "2": >-
    sensor.bakalari_...._znamky_cj_jméno_dítěte
  "10": >-
    sensor.bakalari_...._znamky_m_jméno_dítěte
summary:
  wavg: "1.22"
  avg: "1.16"
  subjects: "8"
  total_marks: "105"
  total_point_marks: "0"
  total_non_point_marks: "105"
```

## Anotované známky (is_new) a události

- Každá známka je při zpracování anotovaná příznakem `is_new`. Ten je `true`, pokud kombinace (dítě, id známky) ještě nebyla v interní cache integrace.
- Tento příznak používají senzory pro výpočet počtu nových známek a agregace po předmětech.
- Cache „seen“ je in-memory. Po restartu HA se nově načtené známky dočasně považují za nové, dokud je integrace nevyhodnotí a neodpálí události. Pokud potřebuješ trvalé chování přes restarty, je vhodné použít automatizace (viz níže) a/nebo budoucí perzistenci.

### Událost `bakalari_new_mark`

- Při objevení nové známky integrace vyvolá událost `bakalari_new_mark` na Event Busu.
- Payload obsahuje atributy známky dle Bakalářů (např. `id`, `date`, `subject_id`, `subject_abbr`, `subject_name`, `caption`, `theme`, `mark_text`, `is_points`, …).

### Příklad automatizace (oznámení o nové známce)

```yaml
alias: Bakaláři – nová známka (notifikace)
description: Odeslat push notifikaci při nové známce
mode: parallel
trigger:
  - platform: event
    event_type: bakalari_new_mark
condition: []
action:
  - service: notify.mobile_app_telefon
    data:
      title: "Nová známka – {{ trigger.event.data.subject_abbr or trigger.event.data.subject_name }}"
      message: >-
        {{ (trigger.event.data.date | as_datetime).strftime('%-d. %-m. %Y') if trigger.event.data.date else '' }}
        {{ trigger.event.data.caption or 'Hodnocení' }}:
        {{ trigger.event.data.mark_text }}
      data:
        url: /lovelace/bakalari
```

## Události pro zprávy (Komens)

- Zprávy jsou také anotované příznakem `is_new`. Integrace udržuje in-memory cache již „viděných“ zpráv per dítě.
- Při objevení nové zprávy se odpálí událost `bakalari_new_message`.

Payload:
```yaml
child_key: <kompozitní klíč dítěte>
message: <plný objekt zprávy z Bakalářů>
```

Příklad automatizace (notifikace):
```yaml
alias: Bakaláři – nová zpráva (notifikace)
mode: parallel
trigger:
  - platform: event
    event_type: bakalari_new_message
action:
  - service: notify.mobile_app_telefon
    data:
      title: "Nová zpráva – {{ trigger.event.data.message.subject or trigger.event.data.message.title }}"
      message: >-
        {{ (trigger.event.data.message.date | as_datetime).strftime('%-d. %-m. %Y') if trigger.event.data.message.date else '' }}
        {{ trigger.event.data.message.preview or trigger.event.data.message.title }}
      data:
        url: /lovelace/bakalari
```

## Události pro absenci

- Při každém stažení absence integrace porovná počty hodin po dnech s předchozím stažením.
- Pro každý den, kde se počty změnily nebo který je nový a má nenulovou absenci, se odpálí událost `bakalari_new_absence`.
- První stažení po startu HA jen naplní cache, historie se jako nová nehlásí.

Payload:
```yaml
child_key: <kompozitní klíč dítěte>
day:
  date: "2024-03-07"
  unsolved: 2
  ok: 0
  missed: 0
  late: 0
  soon: 0
  school: 0
  distance_teaching: 0
  absent: 2
previous: null   # nebo předchozí počty téhož dne, pokud se změnily
```

Příklad automatizace (notifikace):
```yaml
alias: Bakaláři – nová absence (notifikace)
mode: parallel
trigger:
  - platform: event
    event_type: bakalari_new_absence
action:
  - service: notify.mobile_app_telefon
    data:
      title: "Absence {{ trigger.event.data.day.date }}"
      message: >-
        Omluvené {{ trigger.event.data.day.ok }}, neomluvené {{ trigger.event.data.day.missed }},
        nerozhodnuté {{ trigger.event.data.day.unsolved }}, pozdní příchody {{ trigger.event.data.day.late }}
```

## Domácí úkoly

- Úkoly se zobrazují jako seznam úkolů `todo.Úkoly - <dítě>`. Stačí standardní karta `todo-list`, vlastní karta není potřeba.
  - Položka: `<předmět>: <zadání>`, termín odevzdání, v popisu učitel a poznámka.
  - Zaškrtnutím se úkol označí jako hotový v Bakalářích, odškrtnutím jako nehotový. Text, termín ani popis úkolu změnit nelze.
- Načítají se úkoly zadané nebo s termínem odevzdání za posledních 7 dní a novější. Počet dní (0 až 365) změníte v nastavení integrace přes **Konfigurovat → Nastavení domácích úkolů → Počet dní zpět**. Nastavení platí pro všechny děti v této položce integrace. Hodnota 0 načítá úkoly od dneška. Starší úkoly ze seznamu zmizí, hotové i nehotové.
- Při objevení nového úkolu se odpálí událost `bakalari_new_homework`. První načtení po startu HA událost neodpálí.

```yaml
type: todo-list
entity: todo.bakalari_ukoly_superdite
```

Payload události:
```yaml
child_key: <kompozitní klíč dítěte>
homework: <úkol, viz atribut `homeworks` senzoru Úkoly>
```

Označení úkolu jako hotového z automatizace:
```yaml
service: todo.update_item
target:
  entity_id: todo.bakalari_ukoly_superdite
data:
  item: "<id úkolu>"
  status: completed
```

## Služby

- `bakalari.mark_as_seen`
  - Parametry: `mark_id` (povinné), `child_key` (volitelné – pokud není, použije se první dítě).
  - Popis: Označí známku jako „viděnou“ a potlačí její opětovné hlášení jako novou.

- `bakalari.refresh`
  - Popis: Okamžitě obnoví data známek (jinak běží podle intervalu).

- `bakalari.mark_message_as_seen`
  - Parametry: `message_id` (povinné), `child_key` (volitelné).
  - Popis: Označí zprávu jako „viděnou“ a potlačí její opětovné hlášení jako novou.

- `bakalari.refresh_messages`
  - Popis: Okamžitě obnoví data zpráv.

- `bakalari.refresh_timetable`
  - Popis: Okamžitě obnoví data rozvrhu.

- `bakalari.refresh_absence`
  - Popis: Okamžitě obnoví data absence.
- `bakalari.refresh_homeworks`
  - Popis: Okamžitě obnoví domácí úkoly.

Příklady volání:
```yaml
service: bakalari.mark_as_seen
data:
  mark_id: "m123"
  child_key: "john.doe@school|12345"
```

```yaml
service: bakalari.mark_message_as_seen
data:
  message_id: "msg-abc"
```

## WebSocket API

Využij v Dev Tools → WebSocket, nebo z vlastních frontend karet.

- `bakalari/get_marks`
  - Payload: `config_entry_id` (string), `child_key` (volitelné), `limit` (volitelné, default 50)
  - Výsledek: `{ "items": [ ... ] }` – plochý seznam známek s `is_new`.

- `bakalari/get_messages`
  - Payload: `config_entry_id` (string), `child_key` (volitelné), `limit` (volitelné, default 50)
  - Výsledek: `{ "items": [ ... ] }` – seznam zpráv s `is_new`.

- `bakalari/get_timetable`
  - Payload: `config_entry_id` (string), `child_key` (volitelné), `limit` (volitelné, default 3)
  - Výsledek: `{ "items": [ ... ] }` – seznam týdnů rozvrhu (aktuální, +1 týden, -1 týden).

- `bakalari/get_absence`
  - Payload: `config_entry_id` (string), `child_key` (volitelné)
  - Výsledek: `{ "absence": { ... } }` – snapshot absence dítěte (viz datový model níže), procenta jako zlomky (0.18 = 18 %).

Příklad požadavku/odpovědi:
```json
{ "id": 1, "type": "bakalari/get_marks", "config_entry_id": "<entry_id>", "limit": 25 }
```
```json
{ "id": 1, "type": "result", "success": true, "result": { "items": [ /* ... */ ] } }
```

## Intervaly dotazování

- Známky: klíč `scan_interval` (sekundy), výchozí 900 s. Probíhá s jitterem ±10 % kvůli omezení špiček.
- Zprávy: klíč `scan_interval_messages` (sekundy), výchozí 3600 s. Také s jitterem ±10 %.
- Rozvrh: klíč `scan_interval_timetable` (sekundy), výchozí 21600 s (6 h). Také s jitterem ±10 %.
- Absence: klíč `scan_interval_absence` (sekundy), výchozí 3600 s. Také s jitterem ±10 %.
- Úkoly: klíč `scan_interval_homeworks` (sekundy), výchozí 3600 s. Také s jitterem ±10 %.

Poznámky:
- Intervaly se aplikují per koordinátor. Pokud nejsou klíče v options přítomné, použijí se výchozí hodnoty.
- Po ručním volání služeb `refresh*` se naplánuje další cyklus opět podle intervalu.

## Karty pro Lovelace

Karty jsou ve vlastním repozitáři [bakalari-ha-frontend](https://github.com/schizza/bakalari-ha-frontend) a instalují se přes HACS.

1. V HACS přidejte repozitář `https://github.com/schizza/bakalari-ha-frontend` jako typ **Ovládací panel**.
2. Nainstalujte poslední verzi **Bakaláři Cards**.
3. Do dashboardu přidejte kartu `bakalari ...` a nastavte ji ve vizuálním editoru.

Balíček obsahuje karty Přehled dítěte, Úkoly, Rozvrh, Známky, Poslední známka, Zprávy a Absence.
Každá karta má vizuální editor a respektuje tmavý i světlý motiv.
Náhledy všech karet, jejich volby a YAML příklady rozložení najdete v [README karet](https://github.com/schizza/bakalari-ha-frontend#readme).

### Přehled dítěte

Jedna karta na dítě odpoví na ranní otázku „co dnes?": úkoly, nepřečtené zprávy, nepodepsané známky, absence, dnešní rozvrh a nejbližší úkoly.

| Tmavý motiv | Světlý motiv |
| --- | --- |
| ![Přehled dítěte, tmavý motiv](docs/prehled-dark.png) | ![Přehled dítěte, světlý motiv](docs/prehled-light.png) |

### Rodina na jedné obrazovce

Přehled každého dítěte, poslední známky, zprávy, rozvrh a úkoly v zobrazení **Sekce**.

| Tmavý motiv | Světlý motiv |
| --- | --- |
| ![Rodinný dashboard, tmavý motiv](docs/dashboard-rodina-dark.png) | ![Rodinný dashboard, světlý motiv](docs/dashboard-rodina-light.png) |

### Dashboard jednoho dítěte

Vlastní záložka pro každé dítě s rozvrhem přes celou šířku a známkami.

| Tmavý motiv | Světlý motiv |
| --- | --- |
| ![Dashboard dítěte, tmavý motiv](docs/dashboard-dite-dark.png) | ![Dashboard dítěte, světlý motiv](docs/dashboard-dite-light.png) |

### Mobil

Kompaktní přehled, nejbližší úkoly a poslední známka.

| Tmavý motiv | Světlý motiv |
| --- | --- |
| <img src="docs/dashboard-mobil-dark.png" alt="Mobilní dashboard, tmavý motiv" width="360"> | <img src="docs/dashboard-mobil-light.png" alt="Mobilní dashboard, světlý motiv" width="360"> |

## Přehled senzorů a atributů

Níže je stručný přehled vytvářených entit a jejich stavů/atributů.

- Nové známky – `sensor.Nové známky - <dítě>`
  - Stav: počet nových známek (počítá se podle příznaku is_new u každé známky)
  - Atributy:
    - `child_key`: identifikátor dítěte
    - `recent`: posledních několik známek (každá položka nese alespoň: `id`, `date`, `subject_id`, `subject_abbr`, `subject_name`, `caption`, `theme`, `mark_text` nebo `points_text`, `is_points`, případně `weight/coef/coefficient`, a hlavně `is_new`)
    - `total_marks_cached`: kolik známek je právě v cache koordinátoru

- Poslední známka – `sensor.Poslední známka - <dítě>`
  - Stav: krátký text „<předmět> <známka>“, např. „M 1“
  - Atributy:
    - `child_key`: identifikátor dítěte
    - `last`: poslední známka (stejná struktura položky jako výše)

- Známky podle předmětu – `sensor.Známky <ABBR> - <dítě>` (dynamicky generované per předmět)
  - Stav: počet známek v daném předmětu
  - Atributy:
    - `child_key`: identifikátor dítěte
    - `subject_key`: interní klíč předmětu (id nebo zkratka či jméno)
    - `subject`: agregované statistiky pro předmět:
      - `count`, `new_count`, `numeric_count`, `non_numeric_count`
      - `avg` (aritmetický průměr), `wavg` (vážený průměr)
      - `last_text`, `last_date` (poslední známka a datum)
    - `recent`: poslední známky pro daný předmět (položky se stejnou strukturou jako výše)

- Pomocný index – `sensor.Všechny známky - <dítě>`
  - Stav: počet předmětů pro dané dítě (celkem)
  - Atributy:
    - `friendly_names`: seznam názvů předmětů
    - `mapping_names`: mapování ID → `{ name, abbr }`
    - `sensor_map`: mapování `subject_key` → `entity_id` příslušné senzorové entity
    - `summary`: souhrnné statistiky ze zdroje (např. `wavg`, `avg`, `subjects`, `total_marks`, `total_point_marks`, `total_non_point_marks`)

- Zprávy – `sensor.Zprávy - <dítě>`
  - Stav: počet zpráv v cache
  - Atributy:
    - `child_key`: identifikátor dítěte
    - `messages`: seznam zpráv (každá zpráva je anotovaná `is_new`)
    - `total_messages_cached`: počet zpráv v cache

- Rozvrh – `sensor.Rozvrh - <dítě>`
  - Stav: počet dostupných týdnů rozvrhu v cache
  - Atributy: obsahuje zestručněné informace o rozvrhu dle dostupných dat koordinátoru rozvrhu

- Rozvrh – kalendářová entita `calendar.Rozvrh - <dítě>`
  - Zobrazuje jednotlivé hodiny v daném období (aktuální týden, +1 a -1 týden)
  - Vlastnosti událostí: `start`, `end`, `summary` (předmět), `description` (učitel, skupiny, téma, změny), `location` (učebna)

- Absence – `sensor.Absence - <dítě>`
  - Stav: celkové procento zameškaných hodin (`%`, součet `Base` / součet `LessonsCount` přes předměty). `unknown`, pokud škola rozpis po předmětech neposkytuje.
  - Atributy:
    - `child_key`: identifikátor dítěte
    - `excused` (`Ok`), `unexcused` (`Missed`), `unsolved` (`Unsolved`), `late` (`Late`), `soon` (`Soon`), `school` (`School`), `distance_teaching` (`DistanceTeaching`): počty hodin sečtené přes všechny dny
    - `absent_total`: `excused` + `unexcused` + `unsolved`
    - `lessons_total`: celkový počet odučených hodin (součet `LessonsCount`), `null` bez rozpisu po předmětech
    - `absences_total`: celkový počet zameškaných hodin (součet `Base`), `null` bez rozpisu po předmětech
    - `percentage_threshold`: hranice ze serveru v procentech (`PercentageThreshold`), `over_threshold`: zda ji stav dosáhl
    - `has_subjects`: zda škola rozpis po předmětech poskytuje
    - `per_subject`: seznam `{ name, lessons_count, base, late, soon, school, distance_teaching, percentage }` (procenta)
    - `per_day`: dny s nenulovou absencí `{ date, unsolved, ok, missed, late, soon, school, distance_teaching, absent }`
    - `days_with_absence`: počet položek v `per_day`
    - `last_sync_ok`: zda poslední stažení proběhlo u všech dětí
- Úkoly – `sensor.Úkoly - <dítě>`
  - Stav: počet aktuálních nehotových úkolů podle serveru (`count-actual`)
  - Atributy:
    - `child_key`: identifikátor dítěte
    - `homeworks`: seznam úkolů (`id`, `date_start`, `date_end`, `content`, `notice`, `finished`, `done`, `closed`, `electronic`, `hour`, `school_class`, `group`, `subject`, `teacher`, `attachments`, `is_new`)
    - `total_homeworks_cached`: počet úkolů v cache

- Úkoly – seznam úkolů `todo.Úkoly - <dítě>`
  - Stav: počet nehotových úkolů v seznamu
  - Položky viz sekce Domácí úkoly

Poznámky:
- Každá známka i zpráva je anotovaná příznakem `is_new` (in-memory per dítě). Po restartu HA se nové položky mohou dočasně chovat jako „nové“, dokud proběhne první diff.
- Pro potlačení „novosti“ lze použít služby `bakalari.mark_as_seen` a `bakalari.mark_message_as_seen` (viz výše).

## Datové modely v koordinátorech

Tyto struktury najdeš v `coordinator.data`. Klíče jsou stabilní API pro senzory, frontend karty a automatizace.

- Koordinátor známek
  - `subjects_by_child`: mapování `child_key` → `{ <subject_id>: { id, name, abbr }, ... }`
  - `marks_by_child`: mapování `child_key` → `list[mark]` – už anotované položky s `is_new`
  - `marks_flat_by_child`: mapování `child_key` → `list[mark]` – „surové“ položky (bez `is_new`), používá se pro diff a eventy
  - `summary`: mapování `child_key` → souhrnné statistiky (např. `wavg`, `avg`, `subjects`, `total_marks`, `total_point_marks`, `total_non_point_marks`)
  - `school_year`: `{ start: ISO date, end_exclusive: ISO date }`
  - `last_sync_ok`: boolean
  - Položka `mark` typicky obsahuje: `id`, `date`, `subject_id`, `subject_abbr`, `subject_name`, `caption`, `theme`, `mark_text` nebo `points_text`, `is_points`, případně `weight/coef/coefficient`, a v anotované větvi navíc `is_new`.

- Koordinátor zpráv (Komens)
  - `messages_by_child`: mapování `child_key` → `list[message]` – každá zpráva má `is_new`
  - `last_sync_ok`: boolean
  - Položka `message` je slovník dle API (např. `id`/`message_id`, `title`/`subject`, `date`/`created`, `preview`, `from`, `to`, …) + `is_new`.

- Koordinátor rozvrhu
  - `timetable_by_child`: mapování `child_key` → `list[week]` – aktuální týden, +1 týden, -1 týden
  - `permanent_timetable_by_child`: mapování `child_key` → „permanentní“ rozvrh (pokud škola poskytuje)
  - `timetable_window_dates`: mapování `child_key` → `list[ISO date]` – jaké dny byly načteny
  - `last_sync_ok`: boolean

- Koordinátor absence
  - `absence_by_child`: mapování `child_key` → snapshot `AbsenceReport.as_dict()` z knihovny:
    - `percentage_threshold`, `percentage`: zlomky (0.18 = 18 %), `percentage` je `null` bez rozpisu po předmětech
    - `over_threshold`, `has_subjects`, `lessons_total`, `absences_total`
    - `totals`: `{ unsolved, ok, missed, late, soon, school, distance_teaching, absent }`
    - `days`: všechny dny `{ date (ISO), unsolved, ok, missed, late, soon, school, distance_teaching, absent }`, nejstarší první
    - `subjects`: `{ name, lessons_count, base, late, soon, school, distance_teaching, percentage }`
  - `last_sync_ok`: boolean
  - Při selhání stažení zůstává poslední dobrý snapshot dítěte, aby senzor nepřepadával do `unknown`.
- Koordinátor úkolů
  - `homeworks_by_child`: mapování `child_key` → `list[homework]` – seřazeno podle `date_end`, každý úkol má `is_new`
  - `active_count_by_child`: mapování `child_key` → počet aktuálních nehotových úkolů podle serveru
  - `last_sync_ok`: boolean
  - `finished` je příznak „hotovo“ od žáka. `done` a `closed` nastavuje učitel.

Doporučení:
- Pro zobrazování použij `marks_by_child` (již obsahuje `is_new`), pro odvozování novinek v automatizacích se spolehni na události `bakalari_new_mark`, `bakalari_new_message` a `bakalari_new_absence`.
- Per-předmět agregace a další statistiky pro senzory poskytuje helper `aggregate_marks_for_child` a jsou k dispozici v atributech senzorů dle výše uvedeného přehledu.

## Požadavky

- Home Assistant `2026.2.3+`
- PyPI: `async-bakalari-api==0.12.1`

## Licence

MIT
