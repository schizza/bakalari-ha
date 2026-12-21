## v1.10.0 - 2026-12-21

### Co je nového

### ✨ Nové funkce

Integrace přebírá nové moduly knihovny async-bakalari-api 0.13.0. Entity vznikají jen pro moduly, které má škola v Bakalářích zapnuté, takže škola bez třídního fondu žádný třídní fond nedostane. Které moduly škola má, ukazuje atribut `modules` nového senzoru `Žák`. (#142) @schizza

- **Senzor `Žák - <dítě>`**: profil dítěte, třída, ročník, typ uživatele a seznam modulů školy. Integrace ho načítá jako první a podle něj se rozhoduje, co dalšího dotazovat. Pokud profil při startu nedorazí (výpadek serveru), integrace se po jeho načtení sama znovu načte a entity doplní.
- **Senzor `Suplování - <dítě>`**: změny v rozvrhu v plovoucím okně 14 dní (2 dny zpět, 11 dní dopředu). Stav je počet změn dnes a zítra, v atributech `changes` (hodina, čas, předmět, typ změny, popis, učebna, skupina) a `days`. Nová změna odpálí událost `bakalari_new_substitution`.
- **Senzor `Akce - <dítě>` a kalendář `Akce - <dítě>`**: nadcházející akce školy a třídy (výlety, exkurze, prázdniny, kurzy) se stejnými daty jako senzor i jako entita `calendar.*` pro standardní kartu kalendáře. Nová akce odpálí událost `bakalari_new_event`.
- **Senzor `Výchovná opatření - <dítě>`**: pochvaly a kázeňská opatření za celé studium, počty po školních rocích, událost `bakalari_new_measure`.
- **Senzor `Vysvědčení - <dítě>`**: známky na vysvědčení po pololetích, stav je průměr posledního uzavřeného pololetí, v atributech historie průměrů, absence a prospěch.
- **Senzor `Předměty - <dítě>`**: předměty s vyučujícími a jejich kontakty (e-mail, telefony, web), i obráceně učitelé s předměty.
- **Senzor `Třídní fond - <dítě>`** (jen školy s modulem Platby): zůstatek v Kč, příjmy a výdaje, pohyby po měsících a údaje pro platbu. Nový pohyb odpálí událost `bakalari_new_payment`.
- **Binární senzor `Ve škole - <dítě>`** (jen školy s přístupovým systémem a právem rodiče): zda je dítě právě ve škole, obnova každých 10 minut.
- **Předvídač průměru**: služba `bakalari.predict_average` (služba s odpovědí) se zeptá serveru školy, co udělá další známka s průměrem předmětu, stejně jako Předvídač v aplikaci Bakaláři. Totéž přes WebSocket `bakalari/what_if`. Karta k tomu je v bakalari-ha-frontend 0.10.0.
- Služby `bakalari.refresh_user`, `refresh_substitutions`, `refresh_events`, `refresh_subjects`, `refresh_measures`, `refresh_final_marks`, `refresh_payments` a `refresh_presence`; WebSocket `bakalari/get_<modul>` pro každý nový modul.
- Položka známky nese i váhu `weight`.
- Intervaly dotazování pro každý modul (`scan_interval_user`, `scan_interval_substitutions`, `scan_interval_events`, `scan_interval_subjects`, `scan_interval_measures`, `scan_interval_final_marks`, `scan_interval_payments`, `scan_interval_presence`), výchozí hodnoty jsou v README.

### 🐛 Opravy chyb

- Předvídač u některých předmětů hlásil `Neznámý předmět`. Bakaláři posílají u části předmětů id s mezerou na začátku (u češtiny `" 1"`), senzory ho publikují ořezané a koordinátor ho pak nenašel. (#143) @schizza

### 📝 Dokumentace

- README s galerií karet a návrhy dashboardů, nové sekce pro všechny moduly, služby, WebSocket API, intervaly a datové modely. (#141, #142) @schizza

### ⚠️ Po aktualizaci

Home Assistant si při prvním startu po aktualizaci doinstaluje knihovnu 0.13.0 sám. Pokud se integrace nenačte a v logu je `cannot import name ... from 'async_bakalari_api'`, restartujte Home Assistant ještě jednou. V Dockeru případně v kontejneru spusťte `pip install async-bakalari-api==0.13.0` a restartujte.

Nové entity se objeví po prvním načtení. Pokud některý senzor chybí, škola daný modul v Bakalářích nemá, viz atribut `modules` senzoru `Žák`.

### ☕ Líbí se vám to?

Vývoj běží po večerech a za kafe. Pokud vám integrace ušetřila aspoň jedno „a kdy je ta písemka?!", pošlete pár šušňů: [GitHub Sponsors](https://github.com/sponsors/schizza) · [Ko-fi](https://ko-fi.com/schizza) · [Buy Me a Coffee](https://buymeacoffee.com/schizza). Děkuji!


---

### 📦 Technické

- Verze integrace: `v1.10.0`
- Minimální verze Home Assistant: `2026.2.3+`
- Knihovna: `async-bakalari-api==0.13.0`
- Karty: `bakalari-ha-frontend 0.10.0`
- Předchozí tag: `v1.9.1`
- Autoři přispěli: @schizza

## v1.9.1 - 2026-12-19

### Co je nového

### 🐛 Opravy chyb

- Přílohy zpráv v atributu `messages` senzoru `Zprávy - <dítě>` jsou objekty `{"id": ..., "name": ...}` místo textu. Dosud přišly jako textová reprezentace z Pythonu, se kterou se nedalo pracovat, takže karta zpráv z bakalari-ha-frontend přílohy nikdy nezobrazila. Opraveno v knihovně async-bakalari-api 0.12.1, integrace jen přechází na novou verzi. (#132) @schizza

### 🧹 Refaktoring / Údržba

- Knihovna async-bakalari-api 0.12.1. (#132) @schizza
- Automaticky generované poznámky k vydání obsahují jen názvy sloučených PR bez jejich těl, totéž platí pro CHANGELOG. (#131, #135) @schizza

### ⚠️ Po aktualizaci

Home Assistant si při prvním startu po aktualizaci doinstaluje knihovnu 0.12.1 sám. Pokud se integrace nenačte s chybou importu z `async_bakalari_api`, restartujte Home Assistant ještě jednou. V Dockeru případně v kontejneru spusťte `pip install async-bakalari-api==0.12.1` a restartujte.


---

### 📦 Technické

- Verze integrace: `v1.9.1`
- Minimální verze Home Assistant: `2026.2.3+`
- Knihovna: `async-bakalari-api==0.12.1`
- Předchozí tag: `v1.9.0`
- Autoři přispěli: @schizza

## v1.9.0 - 2026-12-03

### Co je nového

### ✨ Nové funkce

- Domácí úkoly jako seznam úkolů `todo.Úkoly - <dítě>` pro každé dítě. Stačí standardní karta `todo-list`, vlastní karta není potřeba, ale pro komfort bude dodělána.
- Položka má tvar `<předmět>: <zadání>`, termín odevzdání a v popisu učitele a poznámku. Zaškrtnutím se úkol označí v Bakalářích jako hotový, odškrtnutím jako nehotový; text ani termín měnit nelze. (#124, řeší #107) @sairon
- Senzor `Úkoly - <dítě>`. Stav je počet úkolů k udělání podle serveru Bakalářů, v atributu `homeworks` je celý seznam (zadání, termíny, předmět, učitel, přílohy, příznaky `finished`, `done`, `closed`, `is_new`). Pozor: stav senzoru může být nižší než počet nezaškrtnutých položek v seznamu, server nepočítá úkoly, které už učitel označil jako hotové. (#124) @sairon
- Nastavení **Konfigurovat → Nastavení domácích úkolů → Počet dní zpět** (0 až 365, výchozí 7) určuje, jak staré úkoly se načítají. Událost `bakalari_new_homework` pro nově zadané úkoly (první načtení po startu HA událost neodpálí), služba `bakalari.refresh_homeworks` a volitelný interval `scan_interval_homeworks` (výchozí 1 hodina). (#124) @sairon

### 🐛 Opravy chyb

- Dialog nastavení integrace se od verze 1.7.0 buď zasekl na „Načítání seznamu škol", nebo se hned zavřel s hláškou „Nastavení uloženo", takže nešlo přidat dítě. Načítání seznamu škol běží ve vlastním kroku, při načtení z cache se žádné kolečko neukazuje a menu se otevře rovnou. (#126) @schizza
- Integraci lze přidat jen jednou. Všechny děti i školy patří do jedné položky, druhá položka rozbíjela služby `bakalari.*`. Kdo má z dřívějška položek víc, uvidí upozornění v **Nastavení → Opravy** s návodem na sloučení. Služby si navíc hledají položku až při volání, takže po odebrání položky už nepadají až do restartu. (#125) @schizza

### 🧹 Refaktoring / Údržba

- Knihovna async-bakalari-api 0.12.0 s novým modulem `Homeworks`. (#124) @sairon
- Menu nastavení se jmenuje „Nastavení integrace Bakaláři" místo „Správa dětí", protože už obsahuje i nastavení úkolů. (#124) @sairon

### ⚠️ Po aktualizaci

Home Assistant si při prvním startu po aktualizaci doinstaluje knihovnu 0.12.0 sám. Pokud se integrace nenačte a v logu je `cannot import name 'Homeworks' from 'async_bakalari_api'`, restartujte Home Assistant ještě jednou. V Dockeru případně v kontejneru spusťte `pip install async-bakalari-api==0.12.0` a restartujte. Chyba se objevila 1x při lokální kontrole na vývojářské verzi HA.


---

### 📦 Technické

- Verze integrace: `v1.9.0`
- Minimální verze Home Assistant: `2026.2.3+`
- Knihovna: `async-bakalari-api==0.12.0`
- Předchozí tag: `v1.8.0`
- Autoři přispěli: @sairon, @schizza

## v1.8.0 - 2026-12-01

### Co je nového

### ✨ Nové funkce

- Nový senzor `Absence - <dítě>`. Stav je celkové procento zameškaných hodin za školní rok, počítané z rozpisu po předmětech (součet zameškaných / součet odučených hodin). V atributech jsou počty hodin: omluvené (`excused`), neomluvené (`unexcused`), nerozhodnuté (`unsolved`), pozdní příchody (`late`), brzké odchody (`soon`), školní akce (`school`) a distanční výuka (`distance_teaching`), dále rozpis po předmětech (`per_subject`), dny s absencí (`per_day`) a hranice školy (`percentage_threshold`, `over_threshold`), aby šlo v kartě zvýraznit její překročení. Pokud škola rozpis po předmětech neposkytuje (oprávnění `ShowAbsencePercentage`), je stav `unknown` a počty hodin v atributech zůstávají. (#121, řeší #110) @schizza
- Událost `bakalari_new_absence` se odpálí pro každý den, kde přibyla nebo se změnila absence, s předchozími počty v `previous`. První stažení po startu HA jen naplní cache, historie se jako nová nehlásí. V README je příklad automatizace pro notifikaci. (#121) @schizza
- Služba `bakalari.refresh_absence`, WebSocket `bakalari/get_absence` a volitelný interval `scan_interval_absence` (výchozí 1 hodina). Při výpadku serveru zůstává poslední dobrý snapshot, senzor nepřepadává do `unknown`. (#121) @schizza

### 🧹 Refaktoring / Údržba

- Knihovna async-bakalari-api 0.11.0 s novým modulem `Absence` pro endpoint `absence/student`. (#121) @schizza
- `services.yaml` popisuje všechny služby integrace, takže se v Nástroje pro vývojáře zobrazí i `mark_message_as_seen`, `refresh_messages`, `refresh_timetable` a `sign_all_marks`. (#121) @schizza

### ℹ️ Poznámka

Dokumentace API význam jednotlivých počítadel absence nepopisuje. Mapování vychází z webu Bakalářů; pokud vám některé číslo nesedí s webem, založte prosím issue s oběma hodnotami.


---

### 📦 Technické

- Verze integrace: `v1.8.0`
- Minimální verze Home Assistant: `2026.2.3+`
- Knihovna: `async-bakalari-api==0.11.0`
- Předchozí tag: `v1.7.0`
- Autoři přispěli: @schizza

## v1.7.0 - 2026-12-01

### Co je nového

Verze 1.7.0 vychází krátce po 1.6.4, která přišla po půl roce bez vydání. Kdo přeskočí rovnou na 1.7.0, dostane obě sady změn, proto je tu i rekapitulace 1.6.4.

### ✨ Nové funkce

- Seznam škol se obnovuje. Dřív se stáhl jednou při prvním nastavení a pak se používal navždy, takže škola, která se přestěhovala na nový server, zůstala ve výběru se starou adresou a nově přidané dítě tiše nevracelo žádná data. Teď se seznam při vstupu do nastavení obnoví, pokud je starší než 30 dní, a v menu nastavení je nová akce "Obnovit seznam škol ze serveru". Když server neodpoví, použije se dosavadní seznam; uloží se jen kompletní odpověď, takže výpadek jednoho města nepřepíše funkční cache. Existující instalace si seznam obnoví při prvním otevření nastavení. (#113, opravuje #104, nahrazuje #105 od @jankryh) @schizza

### 🐛 Opravy chyb

- Změna školy u dítěte si vyžádá nové přihlášení. Dřív se po změně školy uložila nová adresa serveru, ale zůstaly tokeny ze starého serveru, takže dítě nevracelo žádná data. Teď flow po výběru nové školy pokračuje přihlášením na novém serveru a nic se neuloží, dokud přihlášení neprojde. Přidání dítěte a změna školy sdílejí jeden přihlašovací krok. (#114, nahrazuje #102 od @jankryh) @schizza

### 🧹 Refaktoring / Údržba

- Knihovna async-bakalari-api 0.10.6: `schools_list` hlásí města, u kterých se seznam škol nepodařilo stáhnout, takže integrace pozná neúplný seznam. (#113) @schizza
- Workflow Update Changelog smí otevřít pull request, takže CHANGELOG.md dostane záznam o vydání automaticky. (#116) @schizza
- Bump verze na 1.7.0. (#118) @schizza

### ⏪ Rekapitulace 1.6.4 (vydáno 30. 11. 2026)

- Entity už nejsou každou hodinu chvíli nedostupné. Obnova tokenu dřív znamenala kompletní reload integrace; teď se tokeny ukládají do dat konfigurace a integrace se restartuje jen při skutečné změně nastavení. Uložené přihlašovací údaje se při aktualizaci automaticky zmigrují. (#109, opravuje #45 a #108) @sairon
- Integrace jde znovu nainstalovat na Home Assistant 2026.2.3 až 2026.5.x. Knihovna async-bakalari-api 0.10.5 vrátila minimální verze závislostí `aiohttp` a `orjson` tak, aby vyhovovaly pinům HA; 0.10.3 a 0.10.4 tam nešly nainstalovat. Běžná obnova tokenu se už neloguje jako WARNING. (#111) @schizza
- CI instaluje knihovnu stejně jako Home Assistant, pod jeho `package_constraints.txt`. (#111) @schizza

Celé poznámky: https://github.com/schizza/bakalari-ha/releases/tag/v1.6.4


---

### 📦 Technické

- Verze integrace: `v1.7.0`
- Minimální verze Home Assistant: `2026.2.3+`
- Knihovna: `async-bakalari-api==0.10.6`
- Předchozí tag: `v1.6.4`
- Autoři přispěli: @schizza (1.6.4 také @sairon)

## v1.6.4 - 2026-11-30

### Co je nového

### 🐛 Opravy chyb

- Entity už nejsou každou hodinu chvíli nedostupné. Obnova tokenu dřív znamenala kompletní reload integrace; teď se tokeny ukládají do dat konfigurace a integrace se restartuje jen při skutečné změně nastavení (přidání, úprava nebo smazání dítěte). Uložené přihlašovací údaje se při aktualizaci automaticky zmigrují. (#109, opravuje #45 a #108) @sairon
- Integrace jde znovu nainstalovat na Home Assistant 2026.2.3 až 2026.5.x. Knihovna async-bakalari-api 0.10.5 vrací minimální verze závislostí `aiohttp` a `orjson` tak, aby vyhovovaly pinům HA; 0.10.3 a 0.10.4 tam nešly nainstalovat. (#111) @schizza

### 🧹 Refaktoring / Údržba

- Knihovna async-bakalari-api 0.10.5 navíc přestala logovat běžnou obnovu tokenu na úrovni WARNING. (#111) @schizza
- CI instaluje knihovnu stejně jako Home Assistant, tedy pod jeho `package_constraints.txt`, takže nekompatibilní požadavek shodí CI místo tichého povýšení balíčků. Opinované verze ruff a basedpyright. (#111) @schizza
- Bump verze na 1.6.4, oprava konfigurace bump-my-version a patičky release notes. (#112) @schizza


---

### 📦 Technické

- Verze integrace: `v1.6.4`
- Minimální verze Home Assistant: `2026.2.3+`
- Knihovna: `async-bakalari-api==0.10.5`
- Předchozí tag: `v1.6.3`
- Autoři přispěli: @sairon, @schizza

## Changelog

## 1.6.2

## 🐛 Opravy chyb

**Fix school year bounds (#97) @schizza**

- Opravena chyba získávání počátečního data školního roku pro `Nástěnku` a `Zprávy`

**Fixed issue when cached schools will hang initialization. (#98) @schizza**

- Opravena chyba, kdy při inicializaci komponenty mohlo dojít k zasekuní na načítací obrazovce

## 1.6.1

## 🐛 Opravy chyb

**Fixed fetching date in noticeboard funct. (#93) @schizza**

- opravena chyba datumu při stahování dat pro `Nástěnku`

## 1.6.0

## ✨ Nové funkce

**Add noticeboard support to Bakalari integration (#91) @schizza**

- přidána funkce `Nástěnka`
- `Noticeboard` ze serverů stahuje stejná data jako `Komens`, lze tedy využít kartu `Zprávy` ve frontendu k zobrazení dat

## v1.5.0

## ✨ Nové funkce

**Mark messages as read, improve logging (#88) @schizza**

- přidán API point k podepsání známek `message_mark_as_read`
- přidána možnost podepsat známku / známky
- automaticky je známka podepsána na serveru školy, pokud se zavolá `service_call makr_seen`

## 🐛 Opravy chyb

- opravena chyba duplicit v loggeru
- `log format` nyní ukazuje i volající funkci

## 🧹 Refaktoring / Údržba

**Refactors Bakalari client handling (#89) @schizza**

- centralizace `BakalariClient` na úroveň `async_setup_entry`
- vytvoření jedné sdílené instance `BakalariClient`, aby nedocházelo k duplicitnímu vytváření instance u každého dítěte.
- `BakalariClient` je sdílený pro všechny koordinatory

## v1.4.1

## 🐛 Opravy chyb

**Refactor mark signing to refresh coordinator on success** (#87) @schizza

- opravena chyba, kdy při neúspěšném `service_call` volání z API byl koordinator floodován refresh requesty

## v1.4.0

## ✨ Nové funkce

- **Introduce `confirmed` filed to marks** (#83) @schizza
  - zavádí novou funkci pro podpis známek
  - nový atribut u známky - `confirmed`, který označuje, zda je zpráva přečtená
  

## 🧹 Refaktoring / Údržba

- **Bump API version to 0.9.0** (#84) @schizza
  
  - zvednuta verze pro API endpoint na 0.9.0
  
- **Refactor Bakalari integration to separate coordinators** (#82) (#80) @schizza
  
  - Rozdělení společného koordinátoru na vlasní koordinatory pro každý modul
  - seznam dětí je nyní společný pro všechny entity přes `ChildrenIndex`
  - Proveden update `async_setup_entry` pro každý koordinator zvlášť
  - `Kalendář` nyní používá vlastní koordinator a kešuje data z koordinatoru
  - Odstraněno přímé volání API z kalendáře, data se nyní využívají z koordinatoru
  - Každý koordinator má nyní vlastní interval aktualizace
  - Předělány entity, senzory, websocket a services na nové koordinatory
  


---

## 📦 Technické

- Verze integrace: `v1.4.0`
- Vyžaduje API verzi `0.9.0+`
- Minimální verze Home Assistant: `2025.9+`
- Předchozí tag: `v1.3.1`
- Autoři přispěli: @schizza

## v1.3.1

## ✨ Nové funkce

- Přidány senzory pro jednotlivé předměty
  
  - Původní senzor `all-marks` nyní drří pouze metadata k senzorům známek pro využití v Lovelace
  - každý senzor pro `Předmět` nyní má svá metadata a drží všechny známky z daného předmětu
  - senzor pro `Předmět` uvádí jako `native_value` celkový počet známek
  - zrušen limit pro 30 posledních známek v předmětu
  
- Nový `snapshot` API pro známky
  
  - agregace známek: celkové statistiky (počty, průměr, vážený průměr) a detailní rozpad dle předmětů.
  - Pomocné atributy pro jednodušší využití agregovaných dat.
  - Dynamická tvorba senzorů pro jednotlivé předměty na základě dostupných dat z `Bakalářů`
  
- Zjednodušené volání API odstraněním generické funkce `_api_call` a zavedením přímých volání knihovny `async_bakalari_api.`
  

## 🐛 Opravy chyb

- ošetřeno generování `unique_id`
- opravena chyba, kdy se senzory generovaly pouze pro poslední díte v seznamu
- aktualizace agregační funkce, aby užívala již získaná data a zabránilo se opětovnému volání `get_items_for_child`

## 🧹 Refaktoring / Údržba

- Nahrazení několika asynchronních volání jediným voláním pro načtení známek (rychlejší a spolehlivější)
  
- Interní zpracování známek přepracováno tak, aby lépe podporovalo agregace a odvozené informace
  
- Sledování aktualizací koordinátoru: při objevení nových předmětů se senzory automaticky doplní bez potřeby plného reloadu
  
- Odstraněn zastaralý kód související s původním způsobem inicializace senzorů
  
- přidán `basedpyright` do CI kontroly i lokální `make all` kontroly
  
- přepracováno zpracování agregace známek u podřízených entit, přejmenování a přesunutí agregační funkce, aby byla struktura kódu přehlednější a lépe udržovatelná.
  
- vylepšeno zpracování událostí kalendáře díky konzistentnímu nakládání s časovými zónami
  
- ošetření okrajových případů, kdy chyběl koncový čas události. Jako výchozí hodnota je použit čas začátku
  
- přidány `unity_testy` k ověření `api_calls`
  
  - správné chování, při chybějící knihovně
  - chyby autentizace
  - obecné chyby
  - serializace `lock`
  
- logovací zprávy nyní mají název modulu a třídy, což zpřehlední výstup a usnadňuje dohledání původu zprávy
  


---

## 📦 Technické

- Verze integrace: `v1.3.0`
- Minimální verze Home Assistant: `2025.9+`
- Předchozí tag: `v1.2.0`
- Autoři přispěli: @schizza

## v1.2.0

## ✨ Nové funkce

- Enhances marks data and adds sensors (#71) @schizza
  - Přidán senzor všech námek pro dítě, přidána pre-subject agregace
  

## 🧹 Refaktoring / Údržba

- bump verze verze API na 0.6.0


---

## 📦 Technické

- Verze integrace: `v1.2.0`
- Vyžaduje API verzi `0.6.0+`
- Minimální verze Home Assistant: `2025.9+`
- Předchozí tag: `v1.1.0`
- Autoři přispěli: @schizza

## v1.1.0

## ✨ Nové funkce

- Migrace všech senzorů pod `coordinator` (#67)
  Refaktoring senzorů, tak aby se pro správu dat používal jen koordinátor.

Tato změna zlepšuje konzistenci dat a snižuje nadbytečné volání API tím, že centralizuje načítání a ukládání dat do mezipaměti.
Do koordinátoru přibyla podpora pro `Zprávy` a `Rozvrh`
Podpora migrace jedinečného ID do nového formátu založeného na ID konfigurační položky a klíči dítěte.

## 🐛 Opravy chyb

**Sensor name** (#68) @schizza

- Aktualizuje názvy senzorů tak, aby obsahovaly zkrácené jméno dítěte.
  Tato změna zlepšuje přehlednost a umožňuje uživatelům snadno rozlišit senzory jednotlivých dětí, pokud je nakonfigurováno více dětí.

**Fixes translations** (#66) @schizza

- Opravuje překlady v češtině

**Fixes usage of deprecated time function** (#65) @schizza

- Funkce `time.time` byla označena jako zastaralá a nahrazena voláním `time()` bez prefixu názvu modulu.

**Improves authentication and logging** (#64) @schizza

- Zlepšuje zpracování autentizace, aby se zabránilo vícenásobným požadavkům na reautorizaci, a vylepšuje logování pro snazší ladění.
  - Přidává zámek, který brání souběžným požadavkům na reautorizaci pro stejné dítě.
  - Zavádí správu stavu pro žádosti o reautorizaci, sleduje, kdy bylo znovupřihlášení vyžádáno.
  - Aktualizuje úrovně logování na „debug“ pro méně ukecaný výstup za běžných okolností a zpřehledňuje logovací zprávy.
  

**Improves authentication and sensor naming** (#63) @schizza

- Přidává proces reautorizace pro případy, kdy vyprší přihlašovací údaje.
- Vylepšuje názvy senzorů přidáním informací o dítěti pro větší přehlednost.
- Aktualizuje konfiguraci senzorů pro větší konzistenci.

## 🧹 Refaktoring / Údržba

**Improves Bakalari API handling and reauthentication** (#62) @schizza

- Refaktorizace integraci Bakalářů pro zlepšení práce s API, správu tokenů.
  - Implementace centrálního wrapperu pro API volání, která zajišťuje správné zpracování autentizace a chyb.
    - Zavádí proces reautorizace a mechanismus pro resetování tokenu v případě problémů s autentizací.
    - Migrace API endpointů na nový wrapper pro jednotné zpracování chyb a autentizace
    
  


---

## 📦 Technické

- Verze integrace: `v1.1.0`
- Vyžaduje API verzi `0.5.0+`
- Minimální verze Home Assistant: `2025.9+`
- Předchozí tag: `v1.0.0`
- Autoři přispěli: @schizza

## 1.0.0

## ✨ Nové funkce

**Implementace `DeviceRegistry`** (#60) @schizza

- Přidána podpora `Device Registry` pro komponentu Bakaláři – vytváří zařízení pro každý dětský účet a zpřístupňuje verze knihoven.
  
- zavádí nové služby pro notifikace - nově přijaté známky, vyvolání obnovení dat, atd.
  
- Přidán WebSocket API pro získávání známek a aktualizuje zpracování verzí.
  
- Opravuje https://github.com/schizza/bakalari-ha/issues/46
  
- Přidány senzory známek využívající data z koordinátoru (prozatím pouze poslední přijatá známka)
  
- Implementuje nové senzory pro zobrazení nových a posledních známek každého dítěte
  
- Staré senzory zůstávají kvůli zpětné kompatibilitě a budou odstraněny v budoucí aktualizaci po dokončení migrace.
  

## 🧹 Refaktoring / Údržba

**Rozdělení senzorů do samostatných souborů:**

- Zlepšuje organizaci a udržovatelnost kódu.
- Zachovává zpětnou kompatibilitu ponecháním starých entit.


---

## 📦 Technické

- Verze integrace: `v1.0.0`
- Vyžaduje API verze: `0.5.0`
- Minimální verze Home Assistant: `2025.9+`
- Předchozí tag: `v0.1.1`
- Autoři přispěli: @schizza

## 0.1.1

## ✨ Nové funkce

Podpora Rozvrhu `Timetable module`

- V API přidána možnost stažení aktuálního a permanentního rozvrhu.

## Breaking changes

Karty Lovelace přesunuty do vlastního repozitáře  (schizza/bakalari-ha-frontend)

- smazan www/bakalari-cards.js
- karty pro Lovelace se nyní instalují přes HACS ve vlastním repozitáři

## 🐛 Opravy chyb

- funkce pro `timetable_actual` stahuje v módu dnes +- 7 dní (reálně tedy 3 týdny rozvrhu)

## 🧹 Refaktoring / Údržba

- Fix: Struktura ZIP souboru pro release
  
- Chore/download counts (#34) (#35) @schizza
  
  - Enable zip_release for Bakaláři HA
  - Add GitHub Actions workflow for ZIP asset release
  

Added download badges for total and latest releases.

- Add commitish and filter-by-commitish options
- Update release drafter configuration for versioning
- Add commitish and filter-by-commitish to workflow
- Add initial changelog file
- Add workflow to update CHANGELOG on release


---

## 📦 Technické

- Verze integrace: `v0.1.1`
- Minimální verze Home Assistant: `2025.9+`
- Předchozí tag: `v0.1.0`
- Autoři přispěli: @schizza
