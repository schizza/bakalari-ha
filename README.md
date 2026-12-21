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
- **Suplování**: změny v rozvrhu na nejbližší dny s událostí při nové změně.
- **Akce školy** jako senzor i kalendář (`calendar`), s událostí při nové akci.
- **Vysvědčení**, **výchovná opatření** (pochvaly a důtky) a **předměty s kontakty na učitele**.
- **Třídní fond** a senzor **Ve škole** na školách, které tyto moduly mají.
- **Předvídač průměru**: služba `bakalari.predict_average` se zeptá serveru, co udělá další známka s průměrem.
- **Moduly podle školy**: entity vznikají jen pro moduly, které škola v Bakalářích zapnula.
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

## Moduly podle školy

Integrace vytváří entity jen pro moduly, které má škola v Bakalářích zapnuté.
Seznam modulů hlásí školní server v `/api/3/user` (pole `EnabledModules`) a integrace ho načítá při startu a potom jednou denně.
Suplování, akce, předměty, výchovná opatření a vysvědčení vznikají, pokud škola modul neuvádí jako vypnutý.
Třídní fond vzniká jen tehdy, když škola hlásí modul `Payments`.
Senzor `Ve škole` vzniká jen tehdy, když škola hlásí modul `AccessSystem` s právem `CanShowStudentPresentAtSchool` (školy s přístupovým systémem, čipy u vchodu).
Pokud se profil nepodaří načíst, běžné moduly se dotazují jako dřív a třídní fond i `Ve škole` se nevytvoří.
Jakmile profil dorazí (nebo škola moduly změní), integrace se sama znovu načte a entity vytvoří podle aktuálního seznamu modulů.
Které moduly škola má, vidíte v atributu `modules` senzoru `Žák`.

## Senzor `Žák`

Entita `sensor.bakalari_<dítě>_zak_<jméno>` (např. `sensor.bakalari_matyas_svoboda_school_zak_matyas`) nese profil dítěte.
Stav je zkratka třídy (např. `6.B`), před prvním načtením `unknown`.

| Atribut | Význam |
| --- | --- |
| `child_key` | klíč dítěte `<server>|<user_id>` pro služby a WebSocket |
| `full_name` | jméno tak, jak ho hlásí škola (např. `Svoboda Matyáš, 6.B`) |
| `user_type` | typ účtu (`parents`, `student`) |
| `user_type_text` | typ účtu slovy (`rodič`) |
| `class_abbrev` | zkratka třídy |
| `class_name` | název třídy (často prázdný) |
| `study_year` | ročník (číslo) |
| `school` | název školy |
| `school_type` | typ školy (`BasicSchool`, `HighSchool`) |
| `modules` | slovník `{modul: [práva]}`, např. `{"Marks": ["ShowMarks"], "AccessSystem": ["CanShowStudentPresentAtSchool"]}` |
| `last_sync_ok` | `true`, když poslední obnova profilu prošla u všech dětí |

## Binární senzor `Ve škole`

Entita `binary_sensor.bakalari_<dítě>_ve_skole_<jméno>` má `device_class: presence`.
Stav je `on`, když přístupový systém školy hlásí dítě ve škole, jinak `off`.
Dotazuje se každých 10 minut (volba `scan_interval_presence`).
Atributy jsou `child_key` a `last_sync_ok`.
Když se přístupový systém nepodaří zavolat, stav zůstane na poslední známé hodnotě a `last_sync_ok` je `false`.

## Senzor `Třídní fond`

Entita `sensor.bakalari_<dítě>_tridni_fond_<jméno>` má stav rovný zůstatku fondu v Kč (`unit_of_measurement: Kč`, `state_class: total`).
Dotazuje se každých 6 hodin (volba `scan_interval_payments`).

| Atribut | Význam |
| --- | --- |
| `child_key` | klíč dítěte |
| `student` | jméno a třída, jak je vede pokladna (např. `Novák Jan (1.A)`) |
| `balance` | zůstatek v Kč (stejné jako stav) |
| `spent` | celkem utraceno, jak hlásí server (záporné číslo) |
| `total_income` | součet všech příjmů ve výpisu |
| `total_expense` | součet všech výdajů ve výpisu (záporné číslo nebo 0) |
| `items` | nejnovějších 60 položek, od nejnovější, každá `{date, description, amount, is_income}` |
| `months` | měsíce od nejnovějšího, každý `{label, date, monthly_balance, income, expense, count}` |
| `payment_info` | údaje pro vklad `{bank_account, variable_symbol, specific_symbol, amount, message, instructions}`, nebo `null`, když je škola neposkytuje |
| `last_item` | nejnovější položka (stejný tvar jako v `items`), nebo `null` |
| `last_sync_ok` | `true`, když poslední obnova prošla u všech dětí |

Položka vypadá takto:

```json
{"date": "2024-09-04", "description": "Kino 1.A", "amount": -40.0, "is_income": false}
```

Měsíc vypadá takto (`label` je `YYYY-MM`, `date` první den měsíce, `income` součet kladných a `expense` součet záporných částek, `count` počet položek):

```json
{"label": "2024-09", "date": "2024-09-01", "monthly_balance": 160.0, "income": 200.0, "expense": -40.0, "count": 2}
```

Symboly v `payment_info` jsou řetězce, aby se nezatratily úvodní nuly.
Atributy `items` a `months` se neukládají do historie (recorder).

### Událost `bakalari_new_payment`

Při každé nové položce ve výpisu integrace vyvolá událost `bakalari_new_payment` s daty `{"child_key": "...", "item": {...}}`, kde `item` má stejný tvar jako položka v `items`.
První načtení po startu Home Assistanta žádné události nevyvolá, historie se nepřehrává.
Položky nemají od serveru id, za novou se považuje kombinace data, popisu a částky.

```yaml
automation:
  - alias: Výdaj z třídního fondu
    triggers:
      - trigger: event
        event_type: bakalari_new_payment
    conditions:
      - condition: template
        value_template: "{{ not trigger.event.data.item.is_income }}"
    actions:
      - action: notify.mobile_app
        data:
          message: >
            Třídní fond: {{ trigger.event.data.item.description }}
            {{ trigger.event.data.item.amount }} Kč
```

## Suplování

Senzor `Suplování - <dítě>` (ikona `mdi:swap-horizontal`) vzniká pro každé dítě, jehož škola má zapnutý modul `Substitutions`.
Data pocházejí z `GET /api/3/substitutions` s plovoucím oknem 14 dní od předvčerejška, tedy 2 dny zpět a 11 dní dopředu bez ohledu na den v týdnu.
Výchozí interval aktualizace je 1 hodina (volba `scan_interval_substitutions`).

### Stav

Stav je celé číslo: počet změn v rozvrhu dnes a zítra dohromady.
"Dnes" je místní kalendářní den Home Assistanta, "zítra" následující kalendářní den (o víkendu tedy sobota a neděle).
Před prvním úspěšným načtením je stav `unknown`.

### Atributy

| Atribut | Typ | Význam |
| --- | --- | --- |
| `child_key` | string | Klíč dítěte ve tvaru `<server>\|<user_id>`, stejný jako u ostatních entit. |
| `date_from` | string (`YYYY-MM-DD`) nebo `null` | První den okna, které server vrátil. |
| `date_to` | string (`YYYY-MM-DD`) nebo `null` | Poslední den okna. |
| `today` | int | Počet změn dnes. |
| `tomorrow` | int | Počet změn zítra. |
| `total` | int | Počet všech změn v okně. |
| `cancelled` | int | Počet změn, kdy hodina odpadá (`is_cancelled`). |
| `changes` | list | Kompaktní seznam změn v okně, viz níže, seřazený podle dne a času začátku, nejvýše 80 položek (nejvzdálenější dny se zahazují jako první). |
| `days` | list | Jeden záznam na den, který má aspoň jednu změnu: `{"date": "YYYY-MM-DD", "count": int, "cancelled": int}`, seřazeno podle data. |
| `last_sync_ok` | bool | `true`, když poslední aktualizace proběhla u všech dětí. |

Atributy `changes` a `days` se neukládají do recorderu (historie), ostatní ano.

Každá položka `changes` má přesně tyto klíče:

| Klíč | Typ | Význam |
| --- | --- | --- |
| `day` | string (`YYYY-MM-DD`) | Den změny. |
| `hours` | string nebo `null` | Vyučovací hodina tak, jak ji píše škola, např. `"2. hod"` nebo `"3. - 4. hod"`. |
| `begin_time` | string (`H:MM`) nebo `null` | Začátek hodiny, např. `"8:55"`; když server pole nepošle, odvodí se z textu `Time`. |
| `end_time` | string (`H:MM`) nebo `null` | Konec hodiny, např. `"9:40"`. |
| `subject` | string nebo `null` | Zkratka předmětu (`ChangeSubject`, případně `SubjectAbbrev`). |
| `change_type` | string nebo `null` | Typ změny ze serveru beze změny: `Substitution`, `RoomChanged`, `Absence`, `Removed`, `Added`, `Canceled`. |
| `display_type` | string nebo `null` | `ChangeDisplayType` ze serveru (obvykle shodný s `change_type`). |
| `description` | string nebo `null` | Popis změny, např. `"Suplování: Nováková (M)"`, zkrácený na 200 znaků. |
| `room` | string nebo `null` | Zkratka učebny. |
| `group` | string nebo `null` | Zkratka skupiny. |
| `is_cancelled` | bool | `true` u typů `Canceled` a `Removed`, tedy hodina odpadá. |

Příklad atributů:

```yaml
child_key: "https://skola.bakalari.cz|ABCDE"
date_from: "2026-03-09"
date_to: "2026-03-23"
today: 2
tomorrow: 1
total: 4
cancelled: 2
changes:
  - day: "2026-03-10"
    hours: "1. hod"
    begin_time: "8:00"
    end_time: "8:45"
    subject: null
    change_type: "Removed"
    display_type: "Removed"
    description: "Vyjmuto z rozvrhu"
    room: null
    group: null
    is_cancelled: true
  - day: "2026-03-10"
    hours: "2. hod"
    begin_time: "8:55"
    end_time: "9:40"
    subject: "M"
    change_type: "Substitution"
    display_type: "Substitution"
    description: "Suplování: Nováková (M)"
    room: "U12"
    group: null
    is_cancelled: false
days:
  - date: "2026-03-10"
    count: 2
    cancelled: 1
  - date: "2026-03-11"
    count: 1
    cancelled: 0
last_sync_ok: true
```

### Událost `bakalari_new_substitution`

Integrace ji vyvolá pro každou změnu, kterou vidí poprvé.
První načtení po startu Home Assistanta jen naplní paměť a nic nevyvolá, takže restart nepřehraje celé okno jako nové změny.
Změna je identifikovaná kombinací `day`, `hours`, `change_type`, `subject` a `description`.

Data události:

| Klíč | Typ | Význam |
| --- | --- | --- |
| `child_key` | string | Klíč dítěte. |
| `change` | dict | Změna tak, jak ji vrací knihovna (`Substitution.as_dict()`): `day`, `change_subject`, `hours`, `change_type`, `description`, `time`, `type_abbrev`, `type_name`, `display_type`, `begin_time`, `end_time`, `subject_abbrev`, `class_abbrev`, `group_abbrev`, `room_abbrev`, `subject`, `is_cancelled`. |

### WebSocket

Příkaz `bakalari/get_substitutions` s parametry `config_entry_id` a volitelným `child_key` vrací `{"substitutions": <snapshot>}`.
Snapshot je surová odpověď knihovny: `{"date_from", "date_to", "changes": [<změna jako v události>]}`.

### Příklad automatizace

Oznámení, jakmile se objeví nová změna v rozvrhu na zítřek:

```yaml
alias: Bakaláři - nové suplování na zítra
trigger:
  - platform: event
    event_type: bakalari_new_substitution
condition:
  - condition: template
    value_template: >-
      {{ trigger.event.data.change.day == (now() + timedelta(days=1)).date() | string }}
action:
  - service: notify.mobile_app_telefon
    data:
      title: "Zítra změna v rozvrhu"
      message: >-
        {{ trigger.event.data.change.hours }}
        {{ trigger.event.data.change.subject or '' }}:
        {{ trigger.event.data.change.description }}
        {% if trigger.event.data.change.is_cancelled %}(odpadá){% endif %}
```

## Akce

Senzor `Akce - <dítě>` (ikona `mdi:calendar-star`) a kalendář `Akce - <dítě>` vznikají pro každé dítě, jehož škola má zapnutý modul `Events`.
Data pocházejí z `GET /api/3/events/my`, tedy akce, kterých se dítě účastní, za celý školní rok.
Výchozí interval aktualizace je 6 hodin (volba `scan_interval_events`).
Akce může mít více termínů (`times`); senzor i kalendář pracují s každým termínem zvlášť, takže jedna akce se může objevit vícekrát se stejným `id`.

### Senzor

Stav je celé číslo: počet nadcházejících termínů akcí.
Termín je nadcházející, dokud neskončil; celodenní termín se počítá až do konce svého posledního dne.
Před prvním úspěšným načtením je stav `unknown`.
Počet se přepočítává při každé aktualizaci dat, ne každou minutu.

| Atribut | Typ | Význam |
| --- | --- | --- |
| `child_key` | string | Klíč dítěte. |
| `upcoming_count` | int | Počet nadcházejících termínů (shodný se stavem). |
| `next` | dict nebo `null` | Nejbližší nadcházející termín ve stejném tvaru jako položky `events`. |
| `events` | list | Nadcházející termíny seřazené podle začátku, nejvýše 50 položek. |
| `last_sync_ok` | bool | `true`, když poslední aktualizace proběhla u všech dětí. |

Atribut `events` se neukládá do recorderu, ostatní ano.

Každá položka `events` (a `next`) má přesně tyto klíče:

| Klíč | Typ | Význam |
| --- | --- | --- |
| `id` | string | Id akce ze serveru. |
| `title` | string | Název akce. |
| `description` | string | Popis zkrácený na 300 znaků, prázdný řetězec když chybí. |
| `note` | string | Poznámka, prázdný řetězec když chybí. |
| `type` | string | Název typu akce (např. `"školní akce"`), případně jeho zkratka, prázdný řetězec když chybí. |
| `start` | string (ISO 8601 s posunem) | Začátek termínu v místním čase, např. `"2026-03-12T08:00:00+01:00"`; u celodenní akce půlnoc daného dne. |
| `end` | string (ISO 8601 s posunem) | Konec termínu v místním čase; u celodenní akce obvykle `23:59` posledního dne. |
| `whole_day` | bool | `true` u celodenního termínu. |
| `classes` | list[string] | Zkratky tříd (včetně skupin tříd). |
| `teachers` | list[string] | Jména učitelů (včetně skupin učitelů). |
| `rooms` | list[string] | Zkratky místností (včetně skupin místností). |

Příklad atributů:

```yaml
child_key: "https://skola.bakalari.cz|ABCDE"
upcoming_count: 2
next:
  id: "TBVQN"
  title: "Projektový den"
  description: "Celodenní projekt o vodě."
  note: "Svačinu s sebou"
  type: "školní akce"
  start: "2026-03-10T00:00:00+01:00"
  end: "2026-03-10T23:59:00+01:00"
  whole_day: true
  classes: ["6.B"]
  teachers: ["Hanák Petr"]
  rooms: []
events:
  - id: "TBVQN"
    title: "Projektový den"
    description: "Celodenní projekt o vodě."
    note: "Svačinu s sebou"
    type: "školní akce"
    start: "2026-03-10T00:00:00+01:00"
    end: "2026-03-10T23:59:00+01:00"
    whole_day: true
    classes: ["6.B"]
    teachers: ["Hanák Petr"]
    rooms: []
  - id: "PLAV1"
    title: "Plavání"
    description: ""
    note: ""
    type: "školní akce"
    start: "2026-03-12T08:00:00+01:00"
    end: "2026-03-12T10:45:00+01:00"
    whole_day: false
    classes: ["6.B"]
    teachers: ["Hanák Petr"]
    rooms: ["bazén"]
last_sync_ok: true
```

### Kalendář

Kalendář `Akce - <dítě>` obsahuje všechny termíny akcí ze školního roku, tedy i ty minulé.
Celodenní termín je celodenní událost kalendáře (datum od, datum do bez posledního dne, jak kalendáře v Home Assistantu očekávají).
Termín s časem je událost s místním časem začátku a konce.
Název události je název akce, popis je popis, poznámka a typ akce oddělené novým řádkem, místo je seznam místností oddělený čárkou.
Stav kalendáře je `on`, když právě probíhá nějaký termín, a atributy `message`, `start_time`, `end_time`, `all_day`, `description` a `location` popisují nejbližší termín.
Služba `calendar.get_events` nad touto entitou funguje jako u kteréhokoli jiného kalendáře.

### Událost `bakalari_new_event`

Integrace ji vyvolá pro každou akci s dosud neviděným `id`.
První načtení po startu Home Assistanta jen naplní paměť a nic nevyvolá.
Úprava už známé akce (jiný termín, jiný název) událost nevyvolá.

Data události:

| Klíč | Typ | Význam |
| --- | --- | --- |
| `child_key` | string | Klíč dítěte. |
| `event` | dict | Akce tak, jak ji vrací knihovna (`Event.as_dict()`): `id`, `title`, `description`, `note`, `times` (seznam `{"start", "end", "whole_day"}`), `event_type`, `classes`, `class_sets`, `teachers`, `teacher_sets`, `rooms`, `room_sets`, `students` (vše seznamy `{"id", "abbrev", "name"}`), `date_changed`, `start`, `end`, `whole_day`. |

### WebSocket

Příkaz `bakalari/get_events` s parametry `config_entry_id` a volitelným `child_key` vrací `{"events": [<akce jako v události>]}`.

### Příklad automatizace

Oznámení o nové školní akci:

```yaml
alias: Bakaláři - nová akce
trigger:
  - platform: event
    event_type: bakalari_new_event
action:
  - service: notify.mobile_app_telefon
    data:
      title: "Nová školní akce"
      message: >-
        {{ trigger.event.data.event.title }}
        ({{ trigger.event.data.event.start[:10] }})
```

## Výchovná opatření, vysvědčení a předměty

Tři moduly sdílejí stejný model: jeden senzor na dítě, stav je jedno číslo a detail je v atributech.
Všechny tři senzory mají atribut `child_key` (string, klíč dítěte ve tvaru `<server>|<user_id>`) a `last_sync_ok` (bool, `true` když se poslední stažení povedlo pro všechny děti).
Každý senzor se stahuje jednou denně, interval lze změnit v možnostech integrace (`scan_interval_measures`, `scan_interval_final_marks`, `scan_interval_subjects`, hodnota v sekundách).
Ruční obnovení zajistí služby `bakalari.refresh_measures`, `bakalari.refresh_final_marks` a `bakalari.refresh_subjects`.
Moduly se vytvoří jen pro školy, které je mají povolené (`Marks` pro opatření a vysvědčení, `Subjects` pro předměty).

### Výchovná opatření

Entita: `sensor.vychovna_opatreni_<jmeno>` s názvem `Výchovná opatření - <jméno>`.
Stav: celkový počet výchovných opatření (pochval i kázeňských opatření) za celou dobu studia, `int`.
Před prvním úspěšným stažením je stav `unknown`.

Atributy:

- `child_key` (string): klíč dítěte.
- `praises` (int): počet pochval.
- `reprimands` (int): počet kázeňských opatření (napomenutí, důtky, snížené známky z chování).
- `latest` (object | null): nejnovější opatření ve stejném tvaru jako položka `measures`, `null` bez opatření.
- `measures` (list): opatření od nejnovějšího po nejstarší, nejvýše 100 položek, text zkrácený na 500 znaků.
- `by_school_year` (object): souhrn po školních rocích, klíč je školní rok (`"2018/19"`), hodnota `{"praises": int, "reprimands": int}`, roky od nejnovějšího.
- `last_sync_ok` (bool): stav posledního stažení.

Položka `measures` (i `latest`) má tvar:

- `school_year` (string): školní rok, například `"2018/19"`.
- `semester` (string): pololetí, `"1"` nebo `"2"`.
- `date` (string | null): datum udělení ve formátu `YYYY-MM-DD`.
- `type_id` (string): kód opatření podle školy, například `pTU` (pochvala třídního učitele) nebo `dTU` (důtka třídního učitele).
- `type_label` (string): popis typu opatření.
- `text` (string): odůvodnění.
- `is_praise` (bool): `true` pro pochvalu, `false` pro kázeňské opatření.

Atribut `measures` se neukládá do historie (recorder), ostatní atributy ano.

Událost `bakalari_new_measure` se vyvolá pro každé opatření, které integrace ještě neviděla, v pořadí od nejstaršího.
Po startu Home Assistanta se nejdřív zapamatuje aktuální stav, takže se historie nepřehraje jako nová.
Data události: `{"child_key": string, "measure": object}`, kde `measure` je úplný záznam z knihovny (`school_year`, `semester`, `type_label`, `date`, `type_id`, `text`, `is_praise`) bez zkrácení textu.

WebSocket: `bakalari/get_measures` s parametry `config_entry_id` (povinný) a `child_key` (volitelný, bez něj první dítě) vrátí `{"measures": [...]}` se surovým seznamem opatření z knihovny, od nejnovějšího.

### Vysvědčení

Entita: `sensor.vysvedceni_<jmeno>` s názvem `Vysvědčení - <jméno>`.
Stav: průměr známek z posledního uzavřeného pololetí (`float`, dvě desetinná místa, `state_class: measurement`), `unknown` bez uzavřeného pololetí nebo když škola průměr neposílá.
Aktuální pololetí posílá server jako neuzavřený záznam bez známek a bez průměru, proto senzor rozlišuje `latest` (poslední uzavřené) a `current` (otevřené).

Atributy:

- `child_key` (string): klíč dítěte.
- `terms_count` (int): počet všech pololetí (uzavřených i otevřeného).
- `school_years` (list of string): školní roky v pořadí od nejstaršího, každý jednou.
- `latest` (object | null): poslední uzavřené pololetí s úplným seznamem známek, `null` bez uzavřeného pololetí.
- `current` (object | null): nejnovější neuzavřené pololetí ve stejném tvaru jako `latest`, `null` když žádné otevřené není.
- `history` (list): všechna pololetí od nejstaršího bez známek, pro vývoj průměru a absence.
- `terms` (list): všechna pololetí od nejstaršího se známkami jako mapou zkratka -> známka, pro přepínání pololetí v kartě.
- `last_sync_ok` (bool): stav posledního stažení.

Tvar `latest` a `current`:

- `school_year` (string): školní rok.
- `semester` (string): pololetí, `"1"` nebo `"2"`.
- `semester_name` (string): název pololetí ze serveru, například `"1."`.
- `label` (string): popisek `"<školní rok>, <pololetí> pololetí"`, například `"2018/19, 1. pololetí"`.
- `grade` (int | null): ročník.
- `grade_name` (string): slovní název ročníku, například `"šestý"`.
- `year_in_school` (int | null): rok studia na škole.
- `closed` (bool): `true` pro uzavřené pololetí.
- `repeated` (bool): `true` při opakování ročníku.
- `achievement_text` (string): celkový prospěch, například `"prospěl s vyznamenáním"`, prázdný u otevřeného pololetí.
- `marks_average` (float | null): průměr známek na dvě desetinná místa, `null` u otevřeného pololetí.
- `absent_hours` (int | null): zameškané hodiny.
- `not_excused_hours` (int | null): neomluvené hodiny.
- `certificate_date` (string | null): datum vydání vysvědčení jako ISO 8601 řetězec ze serveru, například `"2019-01-31T00:00:00+01:00"`.
- `marks` (list): známky v pořadí ze serveru, položka `{"subject_id": string, "abbrev": string, "name": string, "mark": string}`.

V `marks` je `subject_id` id předmětu bez okrajových mezer (některé servery posílají `" 1"`), `abbrev` a `name` jsou z číselníku předmětů daného pololetí a jsou prázdné, když předmět v číselníku chybí, `mark` je text známky (`"1"`, `"2"`, `"N"`, `"U"`, slovní hodnocení).

Položka `history`:

- `school_year` (string), `semester` (string), `label` (string), `closed` (bool): stejně jako výše.
- `marks_average` (float | null): průměr známek.
- `absent_hours` (int | null): zameškané hodiny.
- `not_excused_hours` (int | null): neomluvené hodiny.
- `achievement_text` (string): celkový prospěch.

Položka `terms`:

- `label` (string), `school_year` (string), `semester` (string), `closed` (bool): stejně jako výše.
- `marks_average` (float | null): průměr známek.
- `marks` (object): mapa zkratka předmětu -> text známky, například `{"ČJL": "2", "M": "1"}`, prázdný objekt u otevřeného pololetí.

Klíčem v `terms[].marks` je zkratka předmětu, bez zkratky název předmětu, bez obojího id předmětu.
Atributy `terms` a `history` se neukládají do historie (recorder), zbytek atributů zůstává malý kvůli limitu 16 kB na atributy.

Modul nevyvolává žádnou událost.

WebSocket: `bakalari/get_final_marks` s parametry `config_entry_id` (povinný) a `child_key` (volitelný) vrátí `{"final_marks": [...]}` se surovým seznamem pololetí z knihovny od nejstaršího, včetně úplných `final_marks` a `subjects` každého pololetí.

### Předměty

Entita: `sensor.predmety_<jmeno>` s názvem `Předměty - <jméno>`.
Stav: počet předmětů, které dítě má, `int`.
Před prvním úspěšným stažením je stav `unknown`.

Atributy:

- `child_key` (string): klíč dítěte.
- `subjects` (list): předměty seřazené podle názvu bez ohledu na velikost písmen a diakritiku (`Český jazyk` je pod C, ne za Z).
- `teachers` (list): učitelé bez duplicit, seřazení podle jména stejným způsobem.
- `last_sync_ok` (bool): stav posledního stažení.

Položka `subjects`:

- `id` (string): id předmětu bez okrajových mezer.
- `abbrev` (string): zkratka předmětu.
- `name` (string): název předmětu.
- `teacher` (object | null): vyučující, `null` když ho škola k předmětu neposílá.

Tvar `subjects[].teacher`:

- `id` (string): id učitele.
- `name` (string): jméno učitele.
- `abbrev` (string): zkratka učitele.
- `email` (string): e-mail, prázdný řetězec když ho škola nezveřejňuje.
- `web` (string): web, prázdný řetězec když chybí.
- `phones` (list of string): neprázdná telefonní čísla v pořadí školní, mobilní, domácí.

Položka `teachers`:

- `id` (string), `name` (string), `abbrev` (string), `email` (string), `web` (string), `phones` (list of string): stejně jako `subjects[].teacher`.
- `subjects` (list of string): zkratky předmětů, které učitel u dítěte učí, v pořadí seřazených předmětů (bez zkratky název předmětu, bez obojího id).

Atributy `subjects` a `teachers` se neukládají do historie (recorder).

Modul nevyvolává žádnou událost.

WebSocket: `bakalari/get_subjects` s parametry `config_entry_id` (povinný) a `child_key` (volitelný) vrátí `{"subjects": [...]}` se surovým seznamem předmětů z knihovny v pořadí ze serveru, kde `teacher` obsahuje i jednotlivá pole `school_phone`, `home_phone` a `mobile_phone`.

### Společné chování WebSocket příkazů

Všechny tři příkazy vrací poslední stažený snímek z koordinátoru bez nového volání serveru.
Pro dítě bez snímku (modul se ještě nestáhl nebo škola modul nemá) vrací prázdný seznam.
Pokud modul v integraci není vůbec dostupný, vrátí příkaz chybu `module_unavailable`.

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
- `bakalari.refresh_user`, `bakalari.refresh_substitutions`, `bakalari.refresh_events`, `bakalari.refresh_subjects`, `bakalari.refresh_measures`, `bakalari.refresh_final_marks`
  - Popis: Okamžitě obnoví profil a moduly školy, suplování, akce, předměty, výchovná opatření nebo vysvědčení.
- `bakalari.refresh_payments`, `bakalari.refresh_presence`
  - Popis: Okamžitě obnoví třídní fond nebo senzor Ve škole. Selže, pokud modul žádná škola nemá.
- `bakalari.predict_average`
  - Parametry: `subject_id` (povinné), `marks` (povinné, seznam známek), `child_key` (volitelné).
  - Popis: Předvídač průměru, vrací odpověď. Podrobnosti níže.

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

### `bakalari.predict_average`

Zeptá se školního serveru, jaký by byl průměr předmětu, kdyby přibyly zadané známky (Předvídač v Bakalářích).
Pole `subject_id` je id předmětu, jak ho uvádějí senzory známek v atributu `subject_id`.
Pole `marks` je seznam známek, každá buď objekt `{"mark": "1", "weight": 5}`, nebo řetězec `"1:5"` (známka a váha oddělené dvojtečkou, bez váhy se použije 1).
Pole `child_key` je volitelné, bez něj se použije první dítě.
Služba vrací odpověď, proto ji volejte s `response_variable`.

```yaml
script:
  predvidac_cestina:
    sequence:
      - action: bakalari.predict_average
        data:
          child_key: "https://skola.bakalari.cz|123456"
          subject_id: "28"
          marks:
            - mark: "1"
              weight: 3
            - "2:1"
        response_variable: prediction
      - action: notify.mobile_app
        data:
          message: >
            {{ prediction.subject_name }}: průměr {{ prediction.average_text | trim }}
```

Odpověď má tento tvar (`marks` obsahuje stávající známky předmětu a za nimi předvídané s `id: null` a `is_predicted: true`):

```json
{
  "subject_id": "28",
  "subject_abbr": "ČJL",
  "subject_name": "Český jazyk a literatura",
  "average_text": "2,59 ",
  "average": 2.59,
  "marks": [
    {
      "id": "BNMPSLI70(",
      "mark_text": "3",
      "weight": 5,
      "caption": "Májovci + R + L",
      "date": "2020-01-28T00:00:00+01:00",
      "is_points": false,
      "points_text": "",
      "max_points": 0,
      "is_predicted": false
    },
    {
      "id": null,
      "mark_text": "1",
      "weight": 3,
      "caption": null,
      "date": "2020-02-21T15:34:12+01:00",
      "is_points": false,
      "points_text": "",
      "max_points": 0,
      "is_predicted": true
    }
  ],
  "points_only": false,
  "prediction_enabled": true,
  "temporary_mark": "",
  "subject_note": "",
  "temporary_mark_note": ""
}
```

Služba selže s českou chybou, když je dítě nebo předmět neznámý, když je pole `marks` prázdné či chybně zapsané, nebo když server předvídač odmítne (škola ho může mít pro předmět vypnutý).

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

- `bakalari/get_user`, `bakalari/get_substitutions`, `bakalari/get_events`, `bakalari/get_subjects`, `bakalari/get_measures`, `bakalari/get_final_marks`, `bakalari/get_payments`
  - Payload: `config_entry_id` (string), `child_key` (volitelné)
  - Výsledek: `{ "<modul>": ... }` – poslední snapshot koordinátoru daného dítěte (surová data knihovny), bez nového volání serveru. Modul, který žádná škola nemá, vrátí chybu `module_unavailable`.

- `bakalari/what_if`
  - Payload: `config_entry_id` (string), `subject_id` (string), `marks` (seznam známek jako u služby `predict_average`), `child_key` (volitelné)
  - Výsledek: `{ "result": { ... } }` – odpověď předvídače ve stejném tvaru jako služba. Chyby přicházejí s kódem `what_if_failed`.

Příklad požadavku/odpovědi:
```json
{ "id": 1, "type": "bakalari/get_marks", "config_entry_id": "<entry_id>", "limit": 25 }
```
```json
{ "id": 1, "type": "result", "success": true, "result": { "items": [ /* ... */ ] } }
```

### `bakalari/get_user`

```json
{"id": 1, "type": "bakalari/get_user", "config_entry_id": "abc123", "child_key": "https://skola.bakalari.cz|123456"}
```

```json
{
  "id": 1,
  "type": "result",
  "success": true,
  "result": {
    "user": {
      "user_uid": "1/123456",
      "campaign_category_code": "",
      "full_name": "Svoboda Matyáš, 6.B",
      "user_type": "parents",
      "user_type_text": "rodič",
      "school_class": {"id": "1W", "abbrev": "6.B", "name": ""},
      "school_organization_name": "Testovací škola",
      "school_type": "BasicSchool",
      "study_year": 6,
      "enabled_modules": [{"module": "Marks", "rights": ["ShowMarks"]}],
      "modules": {"Marks": ["ShowMarks"]}
    }
  }
}
```

Pro neznámý `child_key` je `user` prázdný objekt `{}`.

### `bakalari/get_payments`

```json
{"id": 2, "type": "bakalari/get_payments", "config_entry_id": "abc123"}
```

```json
{
  "id": 2,
  "type": "result",
  "success": true,
  "result": {
    "payments": {
      "summary": {"student_name_with_class": "Novák Jan (1.A)", "balance": 1000.0, "spent": -5052.97},
      "fund": {
        "total_income": 550.0,
        "total_expense": -440.0,
        "months": [
          {
            "date": "2024-09-01",
            "label": "2024-09",
            "monthly_balance": 160.0,
            "items": [
              {"description": "Kino 1.A", "amount": -40.0, "date": "2024-09-04", "is_income": false, "is_expense": true},
              {"description": "Příjem z banky (Jana Nováková)", "amount": 200.0, "date": "2024-09-02", "is_income": true, "is_expense": false}
            ]
          }
        ]
      },
      "payment_info": {
        "instructions": "Pro platbu do třídního fondu použijte níže uvedený bankovní účet.",
        "bank_account": "76327632/0300",
        "variable_symbol": "123456789",
        "specific_symbol": "1111",
        "amount": 0.0,
        "message": "1.A  Novák Jan třídní fond"
      }
    }
  }
}
```

Na rozdíl od senzoru vrací WebSocket celý výpis bez omezení na 60 položek a měsíce i s položkami.
Pole `payment_info` je `null`, když škola údaje pro vklad neposkytuje.
Škola bez modulu dostane:

```json
{"id": 2, "type": "result", "success": false, "error": {"code": "module_unavailable", "message": "Modul 'payments' není dostupný."}}
```

### `bakalari/what_if`

```json
{
  "id": 3,
  "type": "bakalari/what_if",
  "config_entry_id": "abc123",
  "child_key": "https://skola.bakalari.cz|123456",
  "subject_id": "28",
  "marks": [{"mark": "1", "weight": 3}, "2:1"]
}
```

Pole `marks` přijímá stejné tvary jako služba `predict_average`.
Odpověď nese výsledek pod klíčem `result` ve stejném tvaru, jaký vrací služba:

```json
{"id": 3, "type": "result", "success": true, "result": {"result": {"subject_id": "28", "subject_abbr": "ČJL", "average": 2.59, "average_text": "2,59 ", "marks": []}}}
```

Chyby (neznámé dítě či předmět, chybné známky, server odmítl) přijdou s kódem `what_if_failed` a českou zprávou:

```json
{"id": 3, "type": "result", "success": false, "error": {"code": "what_if_failed", "message": "Neznámý předmět '99' pro dítě https://skola.bakalari.cz|123456"}}
```

## Intervaly dotazování

- Známky: klíč `scan_interval` (sekundy), výchozí 900 s. Probíhá s jitterem ±10 % kvůli omezení špiček.
- Zprávy: klíč `scan_interval_messages` (sekundy), výchozí 3600 s. Také s jitterem ±10 %.
- Rozvrh: klíč `scan_interval_timetable` (sekundy), výchozí 21600 s (6 h). Také s jitterem ±10 %.
- Absence: klíč `scan_interval_absence` (sekundy), výchozí 3600 s. Také s jitterem ±10 %.
- Úkoly: klíč `scan_interval_homeworks` (sekundy), výchozí 3600 s. Také s jitterem ±10 %.
- Profil a moduly školy: klíč `scan_interval_user`, výchozí 86400 s (24 h).
- Suplování: klíč `scan_interval_substitutions`, výchozí 3600 s.
- Akce: klíč `scan_interval_events`, výchozí 21600 s (6 h).
- Předměty, výchovná opatření, vysvědčení: klíče `scan_interval_subjects`, `scan_interval_measures`, `scan_interval_final_marks`, výchozí 86400 s (24 h).
- Třídní fond: klíč `scan_interval_payments`, výchozí 21600 s (6 h).
- Ve škole: klíč `scan_interval_presence`, výchozí 600 s (10 min).
- Všechny nové intervaly běží s jitterem ±10 %.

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
    - `recent`: posledních několik známek (každá položka nese alespoň: `id`, `date`, `subject_id`, `subject_abbr`, `subject_name`, `caption`, `theme`, `mark_text` nebo `points_text`, `is_points`, `weight` (váha známky, od 1.10.0), a hlavně `is_new`)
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

- Žák, Ve škole, Suplování, Akce (senzor i kalendář), Předměty, Výchovná opatření, Vysvědčení a Třídní fond: stavy a atributy jsou popsané v sekcích jednotlivých modulů výše.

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
  - Položka `mark` typicky obsahuje: `id`, `date`, `subject_id`, `subject_abbr`, `subject_name`, `caption`, `theme`, `mark_text` nebo `points_text`, `is_points`, `weight` (váha známky, od 1.10.0), a v anotované větvi navíc `is_new`.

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
- Koordinátor profilu (`user`)
  - `user_by_child`: mapování `child_key` → `UserInfo.as_dict()` z knihovny (`full_name`, `user_type`, `school_class`, `study_year`, `enabled_modules`, `modules`)
  - `last_sync_ok`: boolean
  - Ostatní koordinátory se ho ptají metodou `has_module(child_key, modul)`, zda školu pro daný modul vůbec dotazovat.
- Koordinátory suplování, akcí, předmětů, výchovných opatření, vysvědčení, třídního fondu a přítomnosti (`substitutions`, `events`, `subjects`, `measures`, `final_marks`, `payments`, `presence`)
  - Sdílejí základ `BakalariChildSnapshotCoordinator`: `<modul>_by_child` mapuje `child_key` → snapshot z knihovny (`SubstitutionReport.as_dict()`, `EventList.json()`, `SubjectList.json()`, `MeasureList.json()`, `CertificateTerms.json()`, `{summary, fund, payment_info}`, `bool`), plus `last_sync_ok`.
  - Dotazují se jen děti, jejichž škola modul má. Při selhání zůstává poslední dobrý snapshot dítěte.
  - `payments` a `presence` existují v `hass.data` jen tehdy, když modul má aspoň jedno dítě.
- Koordinátor úkolů
  - `homeworks_by_child`: mapování `child_key` → `list[homework]` – seřazeno podle `date_end`, každý úkol má `is_new`
  - `active_count_by_child`: mapování `child_key` → počet aktuálních nehotových úkolů podle serveru
  - `last_sync_ok`: boolean
  - `finished` je příznak „hotovo“ od žáka. `done` a `closed` nastavuje učitel.

Doporučení:
- Pro zobrazování použij `marks_by_child` (již obsahuje `is_new`), pro odvozování novinek v automatizacích se spolehni na události `bakalari_new_mark`, `bakalari_new_message`, `bakalari_new_absence`, `bakalari_new_homework`, `bakalari_new_substitution`, `bakalari_new_event`, `bakalari_new_measure` a `bakalari_new_payment`.
- Per-předmět agregace a další statistiky pro senzory poskytuje helper `aggregate_marks_for_child` a jsou k dispozici v atributech senzorů dle výše uvedeného přehledu.

## Požadavky

- Home Assistant `2026.2.3+`
- PyPI: `async-bakalari-api==0.13.0`

## Licence

MIT
